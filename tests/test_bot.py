# tests/test_bot.py
"""Tests offline: textos, botones, mapa y flujo de reserva.

No necesitan token ni conexión: los mensajes de Telegram se simulan.

Correrlos desde la carpeta del proyecto:
    python tests/test_bot.py
"""
import asyncio
import sys
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

# Permite importar bot.py y textos.py desde cualquier carpeta
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from telegram import ReplyKeyboardRemove                       # noqa: E402
from telegram.error import TelegramError                       # noqa: E402
from telegram.ext import (                                      # noqa: E402
    CallbackQueryHandler,
    CommandHandler,
    ConversationHandler,
)

import bot        # noqa: E402
import textos     # noqa: E402
from validaciones import validar_fecha                          # noqa: E402

# "Ahora" fijo para los tests que pasan por bot.confirmar.
AHORA = datetime(2026, 11, 24, 10, 0)


class MensajeFalso:
    """Anota lo que el handler intenta mandar, sin hablar con Telegram."""

    def __init__(self, texto=None):
        self.text = texto
        self.textos = []
        self.ubicaciones = []

    async def reply_text(self, texto, reply_markup=None):
        self.textos.append((texto, reply_markup))

    async def reply_location(self, latitude, longitude):
        self.ubicaciones.append((latitude, longitude))


class QueryFalsa:
    """Simula el toque de un botón."""

    def __init__(self, data):
        self.data = data
        self.answered = False
        self.editados = []
        self.message = MensajeFalso()

    async def answer(self):
        self.answered = True

    async def edit_message_text(self, texto, reply_markup=None):
        self.editados.append((texto, reply_markup))


def botones(teclado):
    """Aplana las filas del teclado en una sola lista de botones."""
    return [boton for fila in teclado.inline_keyboard for boton in fila]


def update_de(texto, user_id=123, nombre="Ana Pérez", username="ana"):
    """Arma un update como el que llega cuando el cliente escribe."""
    mensaje = MensajeFalso(texto)
    return SimpleNamespace(
        message=mensaje,
        effective_message=mensaje,
        effective_chat=SimpleNamespace(id=user_id),
        effective_user=SimpleNamespace(
            id=user_id, full_name=nombre, username=username
        ),
    ), mensaje


# --- Menú y consultas -----------------------------------------------------

def test_menu_tiene_reservar_y_consultas():
    datos = [b.callback_data for b in botones(bot.teclado_menu())]
    assert datos == ["reservar", "horarios", "precios", "ubicacion"]


def test_cada_boton_del_menu_tiene_respuesta():
    for boton in botones(bot.teclado_menu()):
        if boton.callback_data in ("reservar", "ubicacion"):
            continue
        assert textos.CONSULTAS[boton.callback_data].strip()


def test_volver_apunta_al_menu():
    datos = [b.callback_data for b in botones(bot.teclado_volver())]
    assert datos == ["menu"]


def test_ubicacion_menciona_la_direccion():
    assert textos.DIRECCION in textos.UBICACION_TEXTO


def test_coordenadas_dentro_de_rango():
    # Un error típico de copy/paste: pegar latitud y longitud al revés o
    # dejar las de ejemplo del Obelisco para un local en otra ciudad.
    assert -90 <= textos.LATITUD <= 90
    assert -180 <= textos.LONGITUD <= 180
    assert (textos.LATITUD, textos.LONGITUD) != (0, 0)


def test_ayuda_lista_todos_los_comandos():
    for comando in ("/start", "/reservar", "/misturnos", "/cancelar",
                    "/horarios", "/precios", "/ubicacion", "/turnos",
                    "/ayuda"):
        assert comando in textos.AYUDA


def test_no_quedan_marcadores_sin_completar():
    for nombre in ("SALUDO", "HORARIOS", "PRECIOS", "UBICACION_TEXTO",
                   "AYUDA", "PREGUNTA_NOMBRE", "PREGUNTA_SERVICIO",
                   "PREGUNTA_HORA", "CONFIRMACION", "ERROR_FECHA_FORMATO",
                   "ERROR_FECHA_PASADA", "ERROR_DOMINGO",
                   "ERROR_FUERA_DE_HORARIO", "ERROR_NOMBRE",
                   "TURNO_OCUPADO", "AVISO_DUENO", "AVISO_CANCELACION",
                   "TURNO_CLIENTE", "TURNOS_DUENO", "TURNO_DUENO_LINEA"):
        valor = getattr(textos, nombre)
        assert "TODO" not in valor and "tu_" not in valor


def test_comando_ubicacion_manda_texto_y_mapa():
    mensaje = MensajeFalso()
    update = SimpleNamespace(effective_message=mensaje)

    asyncio.run(bot.ubicacion(update, None))

    assert mensaje.textos[0][0] == textos.UBICACION_TEXTO
    assert mensaje.ubicaciones == [(textos.LATITUD, textos.LONGITUD)]


def test_boton_ubicacion_contesta_y_manda_mapa():
    query = QueryFalsa("ubicacion")

    asyncio.run(bot.boton(SimpleNamespace(callback_query=query), None))

    assert query.answered, "si no se hace answer() Telegram deja la ruedita girando"
    assert query.editados[0][0] == textos.UBICACION_TEXTO
    assert query.message.ubicaciones == [(textos.LATITUD, textos.LONGITUD)]


def test_boton_horarios_responde_y_ofrece_volver():
    query = QueryFalsa("horarios")

    asyncio.run(bot.boton(SimpleNamespace(callback_query=query), None))

    assert query.editados[0][0] == textos.HORARIOS
    datos = [b.callback_data for b in botones(query.editados[0][1])]
    assert datos == ["menu"]


def test_boton_viejo_no_rompe_y_vuelve_al_menu():
    query = QueryFalsa("promo-que-ya-no-existe")

    asyncio.run(bot.boton(SimpleNamespace(callback_query=query), None))

    assert query.editados[0][0] == textos.OPCION_INVALIDA
    datos = [b.callback_data for b in botones(query.editados[0][1])]
    assert datos == ["reservar", "horarios", "precios", "ubicacion"]


# --- Reserva --------------------------------------------------------------

def test_teclado_servicios_usa_los_servicios_del_negocio():
    teclado = bot.teclado_servicios()
    planos = [b.text for fila in teclado.keyboard for b in fila]

    assert planos == textos.SERVICIOS
    assert teclado.one_time_keyboard is True
    assert teclado.resize_keyboard is True
    assert len(teclado.keyboard[0]) <= 2, "más de dos botones por fila se ve apretado"


def test_flujo_completo_de_reserva():
    context = SimpleNamespace(user_data={})

    # /reservar → pregunta nombre
    update, mensaje = update_de("/reservar")
    assert asyncio.run(bot.reservar(update, context)) == bot.NOMBRE
    assert textos.PREGUNTA_NOMBRE in mensaje.textos[0][0]

    # nombre → pregunta servicio y muestra botones
    update, mensaje = update_de("Ana")
    assert asyncio.run(bot.pedir_servicio(update, context)) == bot.SERVICIO
    assert context.user_data["nombre"] == "Ana"
    assert mensaje.textos[0][0] == textos.PREGUNTA_SERVICIO
    assert mensaje.textos[0][1] is not None

    # servicio → pide fecha y saca los botones
    update, mensaje = update_de("Corte")
    assert asyncio.run(bot.pedir_hora(update, context)) == bot.HORA
    assert context.user_data["servicio"] == "Corte"
    assert isinstance(mensaje.textos[0][1], ReplyKeyboardRemove)

    # fecha → valida, guarda, confirma y termina
    update, mensaje = update_de("25/11 15:00")
    guardados = []

    def guardar_falso(chat_id, nombre, servicio, fecha):
        guardados.append((chat_id, nombre, servicio, fecha))
        return True

    aviso = AsyncMock()
    with patch.object(
        bot, "validar_fecha", lambda texto: validar_fecha(texto, AHORA)
    ), patch.object(bot, "guardar_turno", guardar_falso), patch.object(
        bot, "avisar_dueno", aviso
    ):
        estado = asyncio.run(bot.confirmar(update, context))
    assert estado == ConversationHandler.END
    confirmacion = mensaje.textos[0][0]
    assert "Ana" in confirmacion
    assert "Corte" in confirmacion
    assert "25/11/2026 15:00" in confirmacion
    assert guardados == [(123, "Ana", "Corte", datetime(2026, 11, 25, 15, 0))]
    texto_aviso = aviso.await_args.args[1]
    assert "Ana" in texto_aviso
    assert "Corte" in texto_aviso
    assert "25/11/2026 15:00" in texto_aviso
    assert "Ana Pérez (@ana)" in texto_aviso
    assert context.user_data == {}, "no hay que dejar datos de la reserva vieja"


def test_nombre_invalido_vuelve_a_preguntar():
    context = SimpleNamespace(user_data={})
    update, mensaje = update_de("A")

    estado = asyncio.run(bot.pedir_servicio(update, context))

    assert estado == bot.NOMBRE, "tiene que quedarse esperando otro nombre"
    assert mensaje.textos[0][0].startswith("❌")
    assert "nombre" in mensaje.textos[0][0].lower()
    assert "nombre" not in context.user_data


def test_nombre_valido_se_guarda_limpio():
    context = SimpleNamespace(user_data={})
    update, _ = update_de("  Ana   María ")

    estado = asyncio.run(bot.pedir_servicio(update, context))

    assert estado == bot.SERVICIO
    assert context.user_data["nombre"] == "Ana María"


def test_confirmar_rechaza_horario_ocupado_y_muestra_cuales():
    context = SimpleNamespace(user_data={"nombre": "Ana", "servicio": "Corte"})
    update, mensaje = update_de("25/11 15:00")

    with patch.object(
        bot, "validar_fecha", lambda texto: validar_fecha(texto, AHORA)
    ), patch.object(bot, "guardar_turno", lambda *args: False), patch.object(
        bot, "horarios_ocupados", lambda fecha: ["15:00", "16:30"]
    ):
        estado = asyncio.run(bot.confirmar(update, context))

    respuesta = mensaje.textos[0][0]
    assert estado == bot.HORA, "tiene que volver a pedir otro horario"
    assert "ocupado" in respuesta.lower()
    assert "25/11" in respuesta
    assert "15:00, 16:30" in respuesta
    assert context.user_data == {"nombre": "Ana", "servicio": "Corte"}


def test_confirmar_con_fecha_invalida_vuelve_a_preguntar():
    context = SimpleNamespace(user_data={"nombre": "Ana", "servicio": "Corte"})
    update, mensaje = update_de("asdf")

    estado = asyncio.run(bot.confirmar(update, context))

    assert estado == bot.HORA, "tiene que quedarse esperando otra fecha"
    assert mensaje.textos[0][0].startswith("❌")
    assert "25/11" in mensaje.textos[0][0], "el error tiene que mostrar el formato"
    assert context.user_data == {"nombre": "Ana", "servicio": "Corte"}


def test_cancelar_limpia_los_datos():
    context = SimpleNamespace(user_data={"nombre": "Ana"})
    update, mensaje = update_de("/cancelar")

    assert asyncio.run(bot.cancelar(update, context)) == ConversationHandler.END
    assert context.user_data == {}
    assert mensaje.textos[0][0] == textos.RESERVA_CANCELADA


def test_boton_reservar_inicia_el_flujo():
    query = QueryFalsa("reservar")
    update = SimpleNamespace(callback_query=query, effective_message=query.message)

    estado = asyncio.run(bot.reservar_boton(update, SimpleNamespace(user_data={})))

    assert query.answered
    assert estado == bot.NOMBRE
    assert query.editados[0][0] == textos.RESERVA_INTRO
    assert textos.PREGUNTA_NOMBRE in query.message.textos[0][0]


def test_cancelar_fuera_de_reserva_no_rompe():
    mensaje = MensajeFalso()

    asyncio.run(bot.cancelar_fuera(SimpleNamespace(effective_message=mensaje), None))

    assert mensaje.textos[0][0] == textos.SIN_RESERVA


# --- Aviso al dueño -------------------------------------------------------

def test_aviso_al_dueno_manda_el_texto_armado():
    enviar = AsyncMock()
    context = SimpleNamespace(bot=SimpleNamespace(send_message=enviar))
    texto = textos.AVISO_DUENO.format(
        nombre="Ana",
        cliente="Ana Pérez (@ana)",
        servicio="Corte",
        cuando="25/11/2026 15:00",
    )

    with patch.object(bot, "OWNER_ID", 999):
        asyncio.run(bot.avisar_dueno(context, texto))

    enviar.assert_awaited_once()
    kwargs = enviar.await_args.kwargs
    assert kwargs["chat_id"] == 999
    assert kwargs["text"] == texto
    assert "@ana" in kwargs["text"]


def test_aviso_al_dueno_no_explota_si_telegram_falla():
    enviar = AsyncMock(side_effect=TelegramError("bot was blocked by the user"))
    context = SimpleNamespace(bot=SimpleNamespace(send_message=enviar))

    with patch.object(bot, "OWNER_ID", 999), patch.object(bot.logger, "error"):
        asyncio.run(bot.avisar_dueno(context, "🔔 Nuevo turno"))

    enviar.assert_awaited_once()


def test_sin_owner_id_no_intenta_avisar():
    enviar = AsyncMock()
    context = SimpleNamespace(bot=SimpleNamespace(send_message=enviar))

    with patch.object(bot, "OWNER_ID", None), patch.object(bot.logger, "warning"):
        asyncio.run(bot.avisar_dueno(context, "🔔 Nuevo turno"))

    enviar.assert_not_awaited()


def test_si_falla_el_aviso_el_cliente_igual_recibe_la_confirmacion():
    context = SimpleNamespace(
        user_data={"nombre": "Ana", "servicio": "Corte"},
        bot=SimpleNamespace(
            send_message=AsyncMock(side_effect=TelegramError("bloqueado"))
        ),
    )
    update, mensaje = update_de("25/11 15:00")

    with patch.object(bot, "OWNER_ID", 999), patch.object(
        bot.logger, "error"
    ), patch.object(
        bot, "validar_fecha", lambda texto: validar_fecha(texto, AHORA)
    ), patch.object(bot, "guardar_turno", lambda *args: True):
        estado = asyncio.run(bot.confirmar(update, context))

    assert estado == ConversationHandler.END
    assert "Turno reservado" in mensaje.textos[0][0]
    assert context.user_data == {}
    context.bot.send_message.assert_awaited_once()


# --- Turnos guardados y agenda del dueño ----------------------------------

def test_mostrar_formatea_la_fecha_guardada():
    assert bot.mostrar("2026-11-25 15:00") == "25/11 15:00"


def test_turnos_rechaza_a_quien_no_es_el_dueno():
    update, mensaje = update_de("/turnos", user_id=123)
    consultar = Mock()

    with patch.object(bot, "OWNER_ID", 999), patch.object(
        bot, "turnos_proximos", consultar
    ):
        asyncio.run(bot.ver_turnos(update, None))

    assert mensaje.textos[0][0] == textos.SOLO_DUENO
    consultar.assert_not_called()


def test_turnos_rechaza_a_todos_si_no_hay_owner_id():
    update, mensaje = update_de("/turnos", user_id=123)

    with patch.object(bot, "OWNER_ID", None):
        asyncio.run(bot.ver_turnos(update, None))

    assert mensaje.textos[0][0] == textos.SOLO_DUENO


def test_turnos_muestra_la_agenda_al_dueno():
    update, mensaje = update_de("/turnos", user_id=999)
    filas = [
        (1, "Ana", "Corte", "2026-12-01 15:00"),
        (2, "Beto", "Color", "2026-12-01 16:30"),
    ]

    with patch.object(bot, "OWNER_ID", 999), patch.object(
        bot, "turnos_proximos", return_value=filas
    ):
        asyncio.run(bot.ver_turnos(update, None))

    texto = mensaje.textos[0][0]
    assert "Próximos turnos" in texto
    assert "🕒 01/12 15:00 — Ana (Corte)" in texto
    assert "🕒 01/12 16:30 — Beto (Color)" in texto


def test_turnos_sin_reservas_avisa_al_dueno():
    update, mensaje = update_de("/turnos", user_id=999)

    with patch.object(bot, "OWNER_ID", 999), patch.object(
        bot, "turnos_proximos", return_value=[]
    ):
        asyncio.run(bot.ver_turnos(update, None))

    assert mensaje.textos[0][0] == textos.SIN_TURNOS_DUENO


def test_mis_turnos_lista_con_boton_de_cancelar():
    update, mensaje = update_de("/misturnos")
    consultar = Mock(return_value=[(7, "Corte", "2026-11-25 15:00")])

    with patch.object(bot, "turnos_de", consultar):
        asyncio.run(bot.mis_turnos(update, None))

    consultar.assert_called_once_with(123)
    texto, teclado = mensaje.textos[0]
    assert texto == "✂️ Corte\n🕒 25/11 15:00"
    boton = botones(teclado)[0]
    assert boton.text == textos.BOTON_CANCELAR
    assert boton.callback_data == "cancelar_7"


def test_mis_turnos_sin_reservas_invita_a_reservar():
    update, mensaje = update_de("/misturnos")

    with patch.object(bot, "turnos_de", return_value=[]):
        asyncio.run(bot.mis_turnos(update, None))

    assert mensaje.textos[0][0] == textos.SIN_TURNOS_CLIENTE
    assert "/reservar" in mensaje.textos[0][0]


def test_cancelar_guardado_borra_y_avisa_al_dueno():
    query = QueryFalsa("cancelar_7")
    update = SimpleNamespace(
        callback_query=query,
        effective_chat=SimpleNamespace(id=123),
        effective_user=SimpleNamespace(
            id=123, full_name="Ana Pérez", username="ana"
        ),
    )
    buscar = Mock(return_value=("Ana", "Corte", "2026-11-25 15:00"))
    borrar = Mock(return_value=True)
    aviso = AsyncMock()

    with patch.object(bot, "turno_de", buscar), patch.object(
        bot, "cancelar_turno", borrar
    ), patch.object(bot, "avisar_dueno", aviso):
        asyncio.run(bot.cancelar_guardado(update, None))

    assert query.answered
    buscar.assert_called_once_with(7, 123)
    borrar.assert_called_once_with(7, 123)
    assert query.editados[-1][0] == textos.TURNO_CANCELADO
    texto_aviso = aviso.await_args.args[1]
    assert "🔕 Turno cancelado" in texto_aviso
    assert "Ana" in texto_aviso
    assert "Corte" in texto_aviso
    assert "25/11/2026 15:00" in texto_aviso


def test_no_se_puede_cancelar_un_turno_ajeno():
    query = QueryFalsa("cancelar_7")
    update = SimpleNamespace(
        callback_query=query,
        effective_chat=SimpleNamespace(id=456),
        effective_user=SimpleNamespace(id=456, full_name="Beto", username=None),
    )
    borrar = Mock(return_value=False)
    aviso = AsyncMock()

    with patch.object(bot, "turno_de", return_value=None), patch.object(
        bot, "cancelar_turno", borrar
    ), patch.object(bot, "avisar_dueno", aviso):
        asyncio.run(bot.cancelar_guardado(update, None))

    assert query.editados[-1][0] == textos.TURNO_YA_NO_EXISTE
    borrar.assert_not_called()
    aviso.assert_not_awaited()


def test_si_el_turno_ya_no_esta_no_avisa_al_dueno():
    query = QueryFalsa("cancelar_7")
    update = SimpleNamespace(
        callback_query=query,
        effective_chat=SimpleNamespace(id=123),
        effective_user=SimpleNamespace(id=123, full_name="Ana", username=None),
    )
    aviso = AsyncMock()

    with patch.object(
        bot, "turno_de", return_value=("Ana", "Corte", "2026-11-25 15:00")
    ), patch.object(bot, "cancelar_turno", return_value=False), patch.object(
        bot, "avisar_dueno", aviso
    ):
        asyncio.run(bot.cancelar_guardado(update, None))

    assert query.editados[-1][0] == textos.TURNO_YA_NO_EXISTE
    aviso.assert_not_awaited()


def test_menu_publico_no_muestra_el_comando_del_dueno():
    set_my_commands = AsyncMock()
    app = SimpleNamespace(bot=SimpleNamespace(set_my_commands=set_my_commands))

    with patch.object(bot, "OWNER_ID", None):
        asyncio.run(bot.registrar_comandos(app))

    comandos = [c[0] for c in set_my_commands.await_args.args[0]]
    assert "misturnos" in comandos
    assert "turnos" not in comandos
    assert set_my_commands.await_count == 1


def test_el_dueno_tiene_turnos_en_su_menu():
    set_my_commands = AsyncMock()
    app = SimpleNamespace(bot=SimpleNamespace(set_my_commands=set_my_commands))

    with patch.object(bot, "OWNER_ID", 999):
        asyncio.run(bot.registrar_comandos(app))

    assert set_my_commands.await_count == 2
    llamada_dueno = set_my_commands.await_args_list[1]
    comandos = [c[0] for c in llamada_dueno.args[0]]
    assert "turnos" in comandos
    assert llamada_dueno.kwargs["scope"].chat_id == 999


# --- Errores no manejados -------------------------------------------------

def test_error_handler_avisa_al_usuario():
    mensaje = MensajeFalso()
    update = SimpleNamespace(effective_message=mensaje)

    with patch.object(bot.logger, "error"):
        error = SimpleNamespace(error=RuntimeError("boom"))
        asyncio.run(bot.manejar_error(update, error))

    assert mensaje.textos[0][0] == textos.MENSAJE_ERROR


# --- Cableado del ConversationHandler -------------------------------------

def test_conversacion_entra_por_comando_y_por_boton():
    tipos = [type(h) for h in bot.reserva.entry_points]
    assert CommandHandler in tipos, "falta /reservar"
    assert CallbackQueryHandler in tipos, "falta el botón del menú"


def test_conversacion_tiene_fallbacks_de_salida():
    comandos = set()
    for handler in bot.reserva.fallbacks:
        comandos |= set(getattr(handler, "commands", set()))

    assert {"cancelar", "start"} <= comandos, "sin salida, el cliente queda atrapado"


def test_la_reserva_se_puede_reiniciar_con_el_boton():
    # Si quedó una reserva a medias, tocar "Reservar turno" otra vez tiene
    # que reiniciarla y no responder "esa opción ya no está disponible".
    assert bot.reserva.allow_reentry is True

    patrones = [
        handler.pattern
        for handler in bot.reserva.entry_points
        if isinstance(handler, CallbackQueryHandler)
    ]
    assert any(patron.match("reservar") for patron in patrones)


def test_otro_boton_del_menu_corta_la_reserva():
    query = QueryFalsa("horarios")
    context = SimpleNamespace(user_data={"nombre": "Ana"})

    estado = asyncio.run(
        bot.boton_en_reserva(
            SimpleNamespace(callback_query=query), context
        )
    )

    assert estado == ConversationHandler.END, "la reserva tiene que terminar"
    assert context.user_data == {}, "no pueden quedar datos a medio cargar"
    assert query.editados[0][0] == textos.HORARIOS


def test_la_conversacion_se_registra_antes_del_boton_generico():
    app = bot.crear_app("123456789:AAHfake-token-para-probar")
    handlers = app.handlers[0]

    indice_conversacion = next(
        i for i, h in enumerate(handlers) if isinstance(h, ConversationHandler)
    )
    indice_callback = next(
        i for i, h in enumerate(handlers) if isinstance(h, CallbackQueryHandler)
    )

    # Si el genérico va primero, se come el toque de "reservar".
    assert indice_conversacion < indice_callback


def test_cancelar_turno_va_antes_del_callback_generico():
    app = bot.crear_app("123456789:AAHfake-token-para-probar")
    handlers = app.handlers[0]

    indice_cancelar = next(
        i
        for i, h in enumerate(handlers)
        if isinstance(h, CallbackQueryHandler)
        and h.callback is bot.cancelar_guardado
    )
    indice_generico = next(
        i
        for i, h in enumerate(handlers)
        if isinstance(h, CallbackQueryHandler) and h.callback is bot.boton
    )

    assert indice_cancelar < indice_generico
    assert handlers[indice_cancelar].pattern.match("cancelar_7")
    assert not handlers[indice_cancelar].pattern.match("otra_cosa")


def test_la_app_registra_el_manejador_de_errores():
    app = bot.crear_app("123456789:AAHfake-token-para-probar")

    assert bot.manejar_error in app.error_handlers


if __name__ == "__main__":
    pruebas = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    ok = 0
    for prueba in pruebas:
        try:
            prueba()
            ok += 1
            print(f"✔ {prueba.__name__}")
        except AssertionError as e:
            print(f"❌ FALLÓ: {prueba.__name__} ({e})")
    print(f"\n{'✅' if ok == len(pruebas) else '❌'} {ok} de {len(pruebas)} tests OK")
    sys.exit(0 if ok == len(pruebas) else 1)
