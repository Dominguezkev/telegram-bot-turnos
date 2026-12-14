"""Bot de Telegram para una peluquería — Días 1 a 10 del proyecto.

Hoy hace estas cosas:
- /start muestra un menú con botones.
- Responde horarios, precios y ubicación (también como comandos).
- Manda el mapa del local con reply_location.
- /reservar guía al cliente paso a paso: nombre → servicio → día/hora,
  validando los datos y guardando el turno en SQLite.
- /misturnos lista los turnos del cliente y permite cancelarlos.
- /turnos muestra la agenda completa, solo para el dueño.
- Le avisa al dueño por Telegram cuando entra o se cancela un turno.
- La base de datos impide dos turnos en el mismo horario (restricción UNIQUE).
- Registra los eventos importantes en consola y en bot.log, sin el token.

Ejecutar desde la carpeta del proyecto:
    python bot.py
"""
import logging
import sys
import warnings
from datetime import datetime
from functools import wraps
from pathlib import Path

# Permite importar config.py y textos.py aunque se ejecute desde otra carpeta.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from telegram import (
    BotCommandScopeChat,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
    Update,
)
from telegram.warnings import PTBUserWarning
from telegram.error import TelegramError
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

import textos
from config import obtener_owner_id, obtener_token
from database import (
    DATA_DIR,
    cancelar_turno,
    guardar_turno,
    horarios_ocupados,
    init_db,
    turno_de,
    turnos_de,
    turnos_proximos,
)
from logger_config import configurar_logging
from validaciones import validar_fecha, validar_nombre

logger = logging.getLogger(__name__)

# ID de Telegram del dueño. Puede ser None: en ese caso no se mandan avisos.
OWNER_ID = obtener_owner_id()

# Estados de la conversación de reserva.
NOMBRE, SERVICIO, HORA = range(3)

# Solo texto: los comandos (/cancelar, /start) van por los fallbacks.
TEXTO = filters.TEXT & ~filters.COMMAND

# Botones del menú que pueden llegar en medio de una reserva.
BOTONES_MENU = r"^(menu|horarios|precios|ubicacion)$"


# --- Teclados -------------------------------------------------------------

def teclado_menu() -> InlineKeyboardMarkup:
    """Botones que acompañan al saludo de /start."""
    filas = [
        [InlineKeyboardButton("📅 Reservar turno", callback_data="reservar")],
        [
            InlineKeyboardButton("🕒 Horarios", callback_data="horarios"),
            InlineKeyboardButton("💲 Precios", callback_data="precios"),
        ],
        [InlineKeyboardButton("📍 Ubicación", callback_data="ubicacion")],
    ]
    return InlineKeyboardMarkup(filas)


def teclado_volver() -> InlineKeyboardMarkup:
    """Botón para que el usuario vuelva al menú después de una consulta."""
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton("⬅️ Volver al menú", callback_data="menu")]]
    )


def teclado_servicios() -> ReplyKeyboardMarkup:
    """Botones con los servicios, de a dos por fila."""
    filas = [
        textos.SERVICIOS[i:i + 2]
        for i in range(0, len(textos.SERVICIOS), 2)
    ]
    return ReplyKeyboardMarkup(
        filas, one_time_keyboard=True, resize_keyboard=True
    )


# --- Consultas ------------------------------------------------------------

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Saluda y muestra el menú de consultas."""
    await update.effective_message.reply_text(
        textos.SALUDO, reply_markup=teclado_menu()
    )


async def horarios(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.effective_message.reply_text(
        textos.HORARIOS, reply_markup=teclado_volver()
    )


async def precios(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.effective_message.reply_text(
        textos.PRECIOS, reply_markup=teclado_volver()
    )


async def ubicacion(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Manda la dirección en texto y después el mapa como ubicación."""
    mensaje = update.effective_message
    await mensaje.reply_text(textos.UBICACION_TEXTO, reply_markup=teclado_volver())
    await mensaje.reply_location(
        latitude=textos.LATITUD,
        longitude=textos.LONGITUD,
    )


async def ayuda(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.effective_message.reply_text(
        textos.AYUDA, reply_markup=teclado_menu()
    )


# --- Reserva de turnos ----------------------------------------------------

async def reservar(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Paso 0: arranca la reserva y pregunta el nombre."""
    # Si había una reserva abandonada, no mezclamos datos viejos.
    context.user_data.clear()
    await update.effective_message.reply_text(
        textos.PREGUNTA_NOMBRE, reply_markup=ReplyKeyboardRemove()
    )
    return NOMBRE


async def reservar_boton(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """El botón del menú entra al mismo flujo que /reservar."""
    query = update.callback_query
    await query.answer()
    # Sacamos los botones del menú para que no queden a mano.
    await query.edit_message_text(textos.RESERVA_INTRO)
    return await reservar(update, context)


async def pedir_servicio(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Paso 1: valida el nombre y ofrece los servicios con botones."""
    nombre, error = validar_nombre(update.message.text)
    if error:
        await update.message.reply_text(
            f"❌ {error}\n\nProbá de nuevo (o mandá /cancelar)."
        )
        return NOMBRE  # mismo estado: vuelve a preguntar el nombre

    context.user_data["nombre"] = nombre
    await update.message.reply_text(
        textos.PREGUNTA_SERVICIO, reply_markup=teclado_servicios()
    )
    return SERVICIO


async def pedir_hora(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Paso 2: guarda el servicio y pide día y hora."""
    context.user_data["servicio"] = update.message.text.strip()
    await update.message.reply_text(
        textos.PREGUNTA_HORA,
        reply_markup=ReplyKeyboardRemove(),  # saca los botones de servicios
    )
    return HORA


def nombre_cliente(usuario) -> str:
    """Arma 'Ana Pérez (@ana)' para los avisos al dueño."""
    if usuario is None:
        return "desconocido"
    nombre = usuario.full_name
    if usuario.username:
        nombre = f"{nombre} (@{usuario.username})"
    return nombre


async def avisar_dueno(context: ContextTypes.DEFAULT_TYPE, texto: str) -> None:
    """Le manda al dueño un texto ya armado. Si falla, lo registra y sigue.

    Recibe el texto armado para poder reutilizarla con avisos distintos
    (turno nuevo, turno cancelado) sin duplicar el manejo de errores.

    Ejemplo de falla: el dueño nunca le mandó /start al bot, así que Telegram
    no permite escribirle.
    """
    if OWNER_ID is None:
        logger.warning("OWNER_ID no configurado: no se avisa al dueño.")
        return

    try:
        await context.bot.send_message(chat_id=OWNER_ID, text=texto)
    except TelegramError as e:
        logger.error("No pude avisar al dueño: %s", e)
    except Exception:  # el aviso es secundario: nunca frena la operación
        logger.exception("Error inesperado avisando al dueño")


async def confirmar(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Paso 3: valida la fecha, muestra el resumen y cierra la conversación."""
    fecha, error = validar_fecha(update.message.text)

    if error:
        # Devolvemos el MISMO estado para que el ConversationHandler vuelva a
        # esperar la fecha, sin perder el nombre ni el servicio ya elegidos.
        await update.message.reply_text(
            f"❌ {error}\n\nProbá de nuevo (o mandá /cancelar).",
            reply_markup=ReplyKeyboardRemove(),
        )
        return HORA

    datos = context.user_data
    guardado = guardar_turno(
        update.effective_chat.id,
        datos["nombre"],
        datos["servicio"],
        fecha,
    )

    if not guardado:
        # La base rechazó el turno por el UNIQUE: mostramos qué horas quedan
        # tomadas ese día y volvemos al mismo estado para elegir otra.
        horas = ", ".join(horarios_ocupados(fecha))
        await update.message.reply_text(
            textos.TURNO_OCUPADO.format(
                dia=fecha.strftime("%d/%m"), horas=horas
            ),
            reply_markup=ReplyKeyboardRemove(),
        )
        return HORA

    # Sin nombre ni usuario: con el chat_id alcanza y cuidamos datos personales.
    logger.info(
        "Turno guardado: chat_id=%s fecha=%s",
        update.effective_chat.id,
        fecha.strftime("%Y-%m-%d %H:%M"),
    )

    await update.message.reply_text(
        textos.CONFIRMACION.format(
            nombre=datos["nombre"],
            servicio=datos["servicio"],
            cuando=fecha.strftime("%d/%m/%Y %H:%M"),
        ),
        reply_markup=ReplyKeyboardRemove(),
    )

    # Primero el cliente recibe su confirmación; después avisamos al dueño.
    # Si el aviso falla, avisar_dueno lo registra y la reserva sigue en pie.
    aviso = textos.AVISO_DUENO.format(
        nombre=datos["nombre"],
        cliente=nombre_cliente(update.effective_user),
        servicio=datos["servicio"],
        cuando=fecha.strftime("%d/%m/%Y %H:%M"),
    )
    await avisar_dueno(context, aviso)

    datos.clear()
    return ConversationHandler.END


async def cancelar(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Sale de la reserva en cualquier paso."""
    context.user_data.clear()
    await update.effective_message.reply_text(
        textos.RESERVA_CANCELADA, reply_markup=ReplyKeyboardRemove()
    )
    return ConversationHandler.END


async def cancelar_fuera(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """/cancelar cuando no hay ninguna reserva activa."""
    await update.effective_message.reply_text(
        textos.SIN_RESERVA, reply_markup=ReplyKeyboardRemove()
    )


async def salir_a_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Si mandan /start en medio de la reserva, la cortan y vuelven al menú."""
    context.user_data.clear()
    await update.effective_message.reply_text(
        f"{textos.RESERVA_INTERRUMPIDA}\n\n{textos.SALUDO}",
        reply_markup=teclado_menu(),
    )
    return ConversationHandler.END


# --- Turnos guardados y agenda del dueño ----------------------------------

def mostrar(fecha_texto: str) -> str:
    """'2026-11-25 15:00' → '25/11 15:00' (como se guarda en SQLite)."""
    return datetime.strptime(fecha_texto, "%Y-%m-%d %H:%M").strftime("%d/%m %H:%M")


def solo_dueno(func):
    """Decorador: deja pasar el comando solo si lo manda el dueño.

    Se escribe una vez y se reutiliza en cualquier comando de administración.
    """

    @wraps(func)
    async def envoltura(update: Update, context: ContextTypes.DEFAULT_TYPE):
        usuario = update.effective_user
        if OWNER_ID is None or usuario is None or usuario.id != OWNER_ID:
            logger.warning(
                "Intento no autorizado de %s: user_id=%s",
                func.__name__,
                getattr(usuario, "id", None),
            )
            if update.effective_message:
                await update.effective_message.reply_text(textos.SOLO_DUENO)
            return None
        return await func(update, context)

    return envoltura


@solo_dueno
async def ver_turnos(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Agenda completa de turnos futuros (solo el dueño)."""
    turnos = turnos_proximos()
    if not turnos:
        await update.effective_message.reply_text(textos.SIN_TURNOS_DUENO)
        return

    lineas = [
        textos.TURNO_DUENO_LINEA.format(
            cuando=mostrar(fecha),
            nombre=nombre,
            servicio=servicio,
        )
        for _, nombre, servicio, fecha in turnos
    ]
    await update.effective_message.reply_text(
        textos.TURNOS_DUENO.format(lista="\n".join(lineas))
    )


async def mis_turnos(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Lista los turnos del cliente, cada uno con su botón para cancelar."""
    turnos = turnos_de(update.effective_chat.id)
    if not turnos:
        await update.effective_message.reply_text(textos.SIN_TURNOS_CLIENTE)
        return

    for turno_id, servicio, fecha in turnos:
        teclado = InlineKeyboardMarkup(
            [[
                InlineKeyboardButton(
                    textos.BOTON_CANCELAR,
                    callback_data=f"cancelar_{turno_id}",
                )
            ]]
        )
        await update.effective_message.reply_text(
            textos.TURNO_CLIENTE.format(
                servicio=servicio, cuando=mostrar(fecha)
            ),
            reply_markup=teclado,
        )


async def cancelar_guardado(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Cancela el turno del botón, solo si es del cliente que lo toca."""
    query = update.callback_query
    await query.answer()

    try:
        turno_id = int(query.data.removeprefix("cancelar_"))
    except (AttributeError, ValueError):
        await query.edit_message_text(textos.TURNO_YA_NO_EXISTE)
        return

    chat_id = update.effective_chat.id
    turno = turno_de(turno_id, chat_id)

    # El DELETE también exige chat_id: aunque alguien adivine el número de
    # turno de otra persona, no puede borrarlo.
    if turno is None or not cancelar_turno(turno_id, chat_id):
        await query.edit_message_text(textos.TURNO_YA_NO_EXISTE)
        return

    logger.info("Turno cancelado: id=%s chat_id=%s", turno_id, chat_id)
    await query.edit_message_text(textos.TURNO_CANCELADO)

    nombre, servicio, fecha = turno
    aviso = textos.AVISO_CANCELACION.format(
        nombre=nombre,
        cliente=nombre_cliente(update.effective_user),
        servicio=servicio,
        cuando=datetime.strptime(fecha, "%Y-%m-%d %H:%M").strftime(
            "%d/%m/%Y %H:%M"
        ),
    )
    await avisar_dueno(context, aviso)


# --- Botones de las consultas ---------------------------------------------

async def boton(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Responde según el botón que tocó el usuario."""
    query = update.callback_query

    # Obligatorio: le avisa a Telegram que recibimos el toque; si no, el
    # cliente ve la ruedita girando para siempre.
    await query.answer()

    if query.data == "menu":
        await query.edit_message_text(textos.SALUDO, reply_markup=teclado_menu())
        return

    if query.data == "ubicacion":
        await query.edit_message_text(
            textos.UBICACION_TEXTO, reply_markup=teclado_volver()
        )
        # La ubicación va en un mensaje aparte: Telegram no la muestra dentro
        # de un mensaje de texto común.
        await query.message.reply_location(
            latitude=textos.LATITUD,
            longitude=textos.LONGITUD,
        )
        return

    respuesta = textos.CONSULTAS.get(query.data)
    if respuesta is None:
        logger.info(
            "Opción inválida: callback=%s chat_id=%s",
            query.data,
            getattr(getattr(update, "effective_chat", None), "id", None),
        )
        await query.edit_message_text(
            textos.OPCION_INVALIDA, reply_markup=teclado_menu()
        )
        return

    await query.edit_message_text(respuesta, reply_markup=teclado_volver())


async def boton_en_reserva(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    """Toca otro botón del menú en medio de una reserva: la corta y responde.

    Si no, la conversación seguiría esperando el nombre o la fecha y el
    siguiente mensaje se tomaría como respuesta de la reserva.
    """
    context.user_data.clear()
    await boton(update, context)
    return ConversationHandler.END


# --- Conversación ---------------------------------------------------------

# El botón del menú entra con CallbackQueryHandler, pero los pasos son texto.
# PTB avisa que los callbacks no se rastrean "por mensaje" (per_message=False);
# es lo esperado acá porque dentro de la conversación no hay más callbacks.
with warnings.catch_warnings():
    warnings.filterwarnings(
        "ignore",
        message="If 'per_message=False'",
        category=PTBUserWarning,
    )
    reserva = ConversationHandler(
        entry_points=[
            CommandHandler("reservar", reservar),
            # El ejercicio: el botón del menú inicia la misma conversación.
            CallbackQueryHandler(reservar_boton, pattern="^reservar$"),
        ],
        states={
            NOMBRE: [
                CallbackQueryHandler(boton_en_reserva, pattern=BOTONES_MENU),
                MessageHandler(TEXTO, pedir_servicio),
            ],
            SERVICIO: [
                CallbackQueryHandler(boton_en_reserva, pattern=BOTONES_MENU),
                MessageHandler(TEXTO, pedir_hora),
            ],
            HORA: [
                CallbackQueryHandler(boton_en_reserva, pattern=BOTONES_MENU),
                MessageHandler(TEXTO, confirmar),
            ],
        },
        fallbacks=[
            CommandHandler("cancelar", cancelar),
            CommandHandler("start", salir_a_menu),
        ],
        # Si el cliente dejó una reserva a medias y toca "Reservar turno" de
        # nuevo, el botón tiene que reiniciarla en vez de caer en "opción
        # inválida" (los entry_points no se miran con la conversación activa).
        allow_reentry=True,
        name="reserva",
    )


# --- Arranque -------------------------------------------------------------

COMANDOS_PUBLICOS = [
    ("start", "Empezar / ver el menú"),
    ("reservar", "Sacar un turno paso a paso"),
    ("misturnos", "Ver o cancelar tus turnos"),
    ("cancelar", "Cancelar una reserva a medias"),
    ("horarios", "Días y horas de atención"),
    ("precios", "Lista de precios"),
    ("ubicacion", "Dirección y mapa"),
    ("ayuda", "Qué puede hacer el bot"),
]

COMANDOS_DUENO = COMANDOS_PUBLICOS + [
    ("turnos", "Agenda completa (solo dueño)"),
]


async def registrar_comandos(app: Application) -> None:
    """Carga el menú de comandos que Telegram muestra al escribir '/'."""
    await app.bot.set_my_commands(COMANDOS_PUBLICOS)

    # /turnos solo aparece en el menú del dueño. Si Telegram todavía no lo
    # conoce (nunca le escribió al bot), no es un error fatal.
    if OWNER_ID is not None:
        try:
            await app.bot.set_my_commands(
                COMANDOS_DUENO,
                scope=BotCommandScopeChat(chat_id=OWNER_ID),
            )
        except TelegramError as e:
            logger.warning("No pude cargar los comandos del dueño: %s", e)


async def manejar_error(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Registra el error y avisa al usuario sin exponer detalles internos."""
    logger.error("Error no manejado: %s", update, exc_info=context.error)

    mensaje = getattr(update, "effective_message", None)
    if mensaje:
        try:
            await mensaje.reply_text(textos.MENSAJE_ERROR)
        except Exception:  # pragma: no cover - si ni siquiera podemos avisar
            logger.exception("Tampoco se pudo avisar del error al usuario")


def crear_app(token: str) -> Application:
    """Arma la aplicación y registra todos los handlers."""
    app = (
        Application.builder()
        .token(token)
        .post_init(registrar_comandos)
        .build()
    )

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("horarios", horarios))
    app.add_handler(CommandHandler("precios", precios))
    app.add_handler(CommandHandler("ubicacion", ubicacion))
    app.add_handler(CommandHandler("ayuda", ayuda))
    app.add_handler(CommandHandler("turnos", ver_turnos))
    app.add_handler(CommandHandler("misturnos", mis_turnos))

    # La conversación va ANTES del CallbackQueryHandler genérico: si no, el
    # botón "reservar" lo atendería `boton` y la reserva nunca arrancaría.
    app.add_handler(reserva)
    # Fuera de una reserva, /cancelar no rompe: explica que no hay nada activo.
    app.add_handler(CommandHandler("cancelar", cancelar_fuera))

    # Este handler solo atrapa los botones de cancelar turno; va antes del
    # genérico para que no se los coma `boton`.
    app.add_handler(
        CallbackQueryHandler(cancelar_guardado, pattern=r"^cancelar_\d+$")
    )
    app.add_handler(CallbackQueryHandler(boton))
    app.add_error_handler(manejar_error)
    return app


def main() -> None:
    configurar_logging()

    # En los logs queda a la vista dónde se está guardando: sirve para
    # confirmar que el volumen está montado y que los turnos van a persistir.
    logger.info("Datos en %s (turnos.db y bot.log)", DATA_DIR)

    init_db()  # crea turnos.db la primera vez
    if OWNER_ID is None:
        logger.warning(
            "OWNER_ID no configurado: los turnos no se avisarán al dueño."
        )
    app = crear_app(obtener_token())

    logger.info("Bot iniciado. Abrí Telegram y mandá /start. (Ctrl+C para frenar)")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
