# Bot de Telegram para turnos y consultas

Bot para un negocio chico (acá, una peluquería de ejemplo) que atiende a los
clientes por Telegram: responde las consultas de siempre con botones, manda la
ubicación en un mapa y toma turnos paso a paso.

> ✅ **Estado: terminado y desplegado.** Corre 24/7 en Railway con un volumen
> persistente: los turnos sobreviven a los redeploys. Funcionan `/start`, el menú con botones,
> `/horarios`, `/precios`, `/ubicacion` (con mapa), `/ayuda` y el flujo de
> reserva con `ConversationHandler` (`/reservar` + `/cancelar`). Las fechas y
> el nombre se validan, los turnos se guardan en **SQLite** (sin duplicados) y
> el dueño recibe un **aviso por Telegram** cuando entra o se cancela una
> reserva. El cliente puede ver y cancelar sus turnos con `/misturnos`, y el
> dueño tiene la agenda completa con `/turnos`. El bot registra todo en
> consola y en `bot.log`, sin exponer el token.

## Demo

Probalo en Telegram: **[@asistente_turnos_demo_bot](https://t.me/asistente_turnos_demo_bot)**

1. Mandá `/start` y aparece el menú.
2. Tocá **📅 Reservar turno** y reservá con un nombre de prueba.
3. Mandá `/misturnos` para verlo y cancelarlo.
4. Si sos el dueño, `/turnos` muestra la agenda completa.

> Es una demo con la peluquería de ejemplo. Los turnos de prueba se pueden
> cancelar desde `/misturnos`.

### Capturas

<table>
  <tr>
    <td align="center" width="50%">
      <img src="img/01-menu.jpeg" width="280" alt="Menú principal del bot"><br>
      <sub>Menú principal</sub>
    </td>
    <td align="center" width="50%">
      <img src="img/02-horarios.jpeg" width="280" alt="Horarios de atención"><br>
      <sub>Horarios de atención</sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <img src="img/03-ubicacion.jpeg" width="280" alt="Dirección y mapa"><br>
      <sub>Ubicación y mapa</sub>
    </td>
    <td align="center" width="50%">
      <img src="img/04-precios.jpeg" width="280" alt="Lista de precios"><br>
      <sub>Lista de precios</sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <img src="img/05-reserva.jpeg" width="280" alt="Reserva paso a paso"><br>
      <sub>Reserva paso a paso</sub>
    </td>
    <td align="center" width="50%">
      <img src="img/06-misturnos.jpeg" width="280" alt="Mis turnos y cancelación"><br>
      <sub>Mis turnos y cancelación</sub>
    </td>
  </tr>
  <tr>
    <td align="center" colspan="2">
      <img src="img/07-agenda.jpeg" width="280" alt="Agenda del dueño"><br>
      <sub>Agenda del dueño (<code>/turnos</code>)</sub>
    </td>
  </tr>
</table>

## Qué hace ahora

- `/start`: saluda y muestra el menú (📅 Reservar turno · 🕒 Horarios · 💲 Precios · 📍 Ubicación).
- `/reservar`: guía al cliente paso a paso (nombre → servicio → día/hora).
  También se puede iniciar tocando **📅 Reservar turno** en el menú.
- Valida el nombre: entre 2 y 50 caracteres, con espacios normalizados.
- Valida la fecha: formato, que no sea pasada, que no sea domingo y que esté
  dentro del horario de atención (sábados hasta más temprano). Si está mal,
  vuelve a preguntar sin perder lo ya cargado.
- Guarda el turno en `turnos.db`. Si el horario ya está ocupado, muestra las
  horas tomadas de ese día y vuelve a preguntar.
- Avisa al dueño por Telegram con el nombre, el servicio y el horario.
- `/misturnos`: lista los turnos próximos del cliente, cada uno con un botón
  **❌ Cancelar**. Al cancelar, el horario queda libre y el dueño recibe el aviso.
- `/turnos`: agenda completa de turnos próximos, **solo para el dueño**.
- `/cancelar`: corta la reserva en curso (no cancela turnos ya guardados).
- `/horarios`, `/precios`, `/ubicacion`: responden también como comandos sueltos.
- `/ubicacion` manda la dirección y después el mapa con `reply_location`.
- `/ayuda`: lista los comandos disponibles.
- Registra los comandos en el menú de Telegram (el que aparece al escribir `/`).
  `/turnos` solo aparece en el menú del dueño.
- Si algo falla, el usuario recibe un mensaje amable y el error queda en el log.

## Requisitos

- Python 3.10 o superior (probado con 3.14).
- Un token de Telegram: hablá con [@BotFather](https://t.me/BotFather),
  mandá `/newbot`, elegí nombre y usuario, y copiá el token.

## Instalación

Desde la carpeta del proyecto (`telegram-bot-turnos`):

```bash
python -m venv venv
source venv/bin/activate          # En Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### Configurar el token

```bash
cp .env.example .env
```

Abrí `.env` y reemplazá el valor de `TOKEN` por el de BotFather:

```dotenv
TOKEN=123456789:AAH...
```

El `.env` está en `.gitignore`: nunca se sube al repo. Si lo subiste por error,
regenerá el token en BotFather con `/revoke` (borrar el archivo no alcanza,
queda en el historial de git).

### Configurar el aviso al dueño

1. Escribile a [@userinfobot](https://t.me/userinfobot) y copiá tu ID numérico.
2. Agregalo al `.env`:

```dotenv
OWNER_ID=123456789
```

3. Mandale `/start` a tu bot **una sola vez**. Telegram no permite que un bot
   le escriba primero a una persona: si el dueño no hizo `/start`, el aviso
   falla (el bot lo registra y la reserva sigue funcionando).

Sin `OWNER_ID` el bot atiende igual, pero no manda avisos: al arrancar deja un
warning en la terminal.

### Correr el bot

```bash
python bot.py
```

En Windows: `venv\Scripts\python bot.py`.

Vas a ver algo así:

```text
2026-11-23 18:30:00,000 | INFO | __main__ | Bot iniciado. Abrí Telegram y mandá /start.
```

Abrí el bot en Telegram, mandá `/start` y probá los botones. `Ctrl+C` lo frena.

## Logs

[`logger_config.py`](logger_config.py) configura dos destinos:

- **Consola**: lo que ves mientras el bot corre.
- **`bot.log`**: un archivo que rota al llegar a 1 MB y guarda 3 versiones
  viejas (`bot.log.1`, `bot.log.2`, `bot.log.3`).

Se registran los eventos importantes:

```text
INFO  | Turno guardado: chat_id=123 fecha=2026-12-01 15:00
INFO  | Turno cancelado: id=7 chat_id=123
WARN  | Intento no autorizado de ver_turnos: user_id=456
ERROR | No pude avisar al dueño: ...
```

Los logs **no guardan el nombre del cliente**: con `chat_id` alcanza para
seguir un caso, y así se cuidan los datos personales. `bot.log*` está en
`.gitignore`.

Para mirar el log en el servidor:

```bash
tail -f bot.log
```

### Protección del token

El token de Telegram viaja dentro de la URL de cada pedido. `httpx` (la
librería que usa `python-telegram-bot`) registra esas URLs a nivel INFO, así que
`configurar_logging()` lo baja a WARNING. Además hay un filtro que reemplaza
cualquier token que se escape por `<token oculto>`, como segunda barrera.

Si alguna vez ves el token en un log o en un commit: andá a BotFather, usá
`/revoke` y cambiá el token en el momento.

## Flujo de reserva

```
/reservar (o botón 📅)
   ↓
¿Cómo te llamás?           → validaciones.py limpia y valida (2 a 50 caracteres)
   ↓                          si está mal, vuelve a preguntar (estado NOMBRE)
¿Qué servicio querés?      → botones: Corte / Corte + barba / Color / Peinado
   ↓
¿Qué día y hora?           → el cliente escribe, ej: 25/11 15:00
   ↓
validaciones.py revisa formato, fecha futura, domingo y horario
   ↓
   ├── si está mal → mensaje de error y vuelve a preguntar (mismo estado HORA)
   ↓
database.py guarda el turno (restricción UNIQUE)
   ├── si está ocupado → muestra las horas tomadas y vuelve a preguntar
   ↓
✅ Confirmación al cliente
   ↓
🔔 Aviso al dueño (si falla, queda en el log y la reserva no se rompe)
```

- Los estados (`NOMBRE`, `SERVICIO`, `HORA`) los maneja un `ConversationHandler`.
- Lo que responde el cliente se guarda en `context.user_data`.
- Si la fecha es inválida, `confirmar` devuelve `HORA` otra vez: no se pierden
  el nombre ni el servicio.
- Acepta `25/11 15:00` y `25/11/2026 15:00`. Sin año, usa el año actual (y en
  diciembre entiende que un enero es del año siguiente).
- `/cancelar` funciona en cualquier paso y `/start` también corta la reserva
  y vuelve al menú.
- Si el cliente toca **📅 Reservar turno** con una reserva a medias, el flujo se
  reinicia (`allow_reentry`), y si toca otro botón del menú la reserva se corta
  y se muestra la consulta.
- **Los turnos se guardan en `turnos.db`**: sobreviven a los reinicios del bot.

> 💡 El botón del menú entra al mismo flujo que `/reservar` mediante un
> `CallbackQueryHandler` como `entry_point` de la conversación.

## Validación de fechas

La lógica vive en [`validaciones.py`](validaciones.py), sin nada de Telegram,
para poder testearla con una fecha fija:

| Regla | Ejemplo rechazado |
|---|---|
| Formato `dd/mm hh:mm` o `dd/mm/aaaa hh:mm` | `mañana`, `31/02 15:00` |
| Tiene que ser futura | hoy a las 9:00 si ya son las 10:00 |
| Domingos cerrado | domingo 29/11 15:00 |
| Lunes a viernes 9:00–19:00 | 21:00 u 8:59 |
| Sábados 9:00–14:00 | sábado 15:00 |

Los horarios están en `textos.py` (`HORARIO_SEMANA` y `HORARIO_SABADO`) y se
usan tanto para el texto de `/horarios` como para la validación.

### Zona horaria

Las fechas se comparan en **hora argentina**, sin importar dónde corra el bot.
[`zona.py`](zona.py) le pide la hora a `America/Argentina/Buenos_Aires`
(UTC-3, sin horario de verano). Railway suele estar en UTC: si se usara el
reloj del servidor, después de las 21:00 "hoy" se rechazaría como fecha
pasada y los turnos del día desaparecerían de `/turnos` y `/misturnos`.

Los logs llevan la hora del servidor. Si querés leerlos también en hora
argentina, agregá `TZ=America/Argentina/Buenos_Aires` en las variables de la
plataforma (es opcional: la lógica de turnos ya no depende de eso).

## Base de datos

Los turnos se guardan en `turnos.db`, un archivo SQLite junto al bot:

| Columna | Tipo | Para qué |
|---|---|---|
| `id` | INTEGER | Clave primaria autoincremental |
| `chat_id` | INTEGER | Chat de Telegram del cliente |
| `nombre` | TEXT | Nombre que escribió |
| `servicio` | TEXT | Corte, Color, etc. |
| `fecha_hora` | TEXT | `2026-11-25 15:00`, con **UNIQUE** |

La restricción `UNIQUE` es la que impide dos turnos a la misma hora, incluso
si dos clientes confirman al mismo tiempo. `guardar_turno()` no revisa "a
mano": intenta insertar y, si SQLite lanza `IntegrityError`, devuelve `False`.

Funciones de consulta y cancelación:

| Función | Para qué |
|---|---|
| `horarios_ocupados(dia)` | Horas tomadas de un día (se muestran al rechazar) |
| `turnos_proximos()` | Agenda del dueño: futuros, ordenados por fecha |
| `turnos_de(chat_id)` | Turnos futuros de un cliente |
| `turno_de(id, chat_id)` | Datos del turno, solo si es de ese cliente |
| `cancelar_turno(id, chat_id)` | Borra solo si es de ese cliente (`AND chat_id`) |

El archivo está en `.gitignore` porque tiene datos de clientes. Por defecto
vive junto al código; si se define `DATA_DIR` (por ejemplo `/data` en un
volumen de Railway), se guarda en esa carpeta. Si `DATA_DIR` falta pero hay un
volumen de Railway, se usa la ruta que informa la plataforma.

```bash
# ver los turnos cargados
sqlite3 turnos.db "SELECT * FROM turnos ORDER BY fecha_hora;"
```

> ⚠️ En Railway o Render el disco del contenedor se puede borrar en cada
> redeploy. Con `DATA_DIR=/data` y un volumen montado en `/data`, la base y el
> log sobreviven. Si `DATA_DIR` falta, el bot usa el volumen que detecta
> Railway (`RAILWAY_VOLUME_MOUNT_PATH`). La alternativa es pasar a PostgreSQL.

## Aviso al dueño

Cada turno nuevo le llega al dueño por Telegram:

```text
🔔 Nuevo turno
👤 Ana (Telegram: Ana Pérez (@ana))
✂️ Corte
🕒 25/11/2026 15:00
```

Y cuando un cliente cancela:

```text
🔕 Turno cancelado
👤 Ana (Telegram: Ana Pérez (@ana))
✂️ Corte
🕒 25/11/2026 15:00
```

- Se manda **después** de guardar (o cancelar) el turno y confirmarle al cliente.
- `avisar_dueno(context, texto)` recibe el texto ya armado. Así el mismo
  manejo de errores sirve para los dos avisos, sin duplicar código.
- Atrapa `TelegramError` (por ejemplo, si el dueño nunca hizo `/start`) y solo
  lo registra en el log: la reserva, la cancelación y la confirmación no se
  pierden.
- Para la demo: dos celulares o dos cuentas, uno reserva y el otro recibe el
  aviso.

## Turnos guardados y agenda

### Cliente: `/misturnos`

Lista solo los turnos **futuros de ese chat**, ordenados por fecha, cada uno
con su botón:

```text
✂️ Corte
🕒 25/11 15:00
[ ❌ Cancelar ]
```

El botón manda `cancelar_7` (el número es el `id` del turno). Al tocarlo:

1. Se verifica que el turno exista **y sea de ese `chat_id`**.
2. Se borra con `DELETE ... WHERE id = ? AND chat_id = ?`.
3. El horario queda libre para que otro cliente lo reserve.
4. El dueño recibe el aviso de cancelación.

> 🔒 Aunque alguien adivine el número de turno de otra persona, el `AND
> chat_id = ?` impide borrarlo. Nunca confíes solo en el dato que llega en el
> botón.

### Dueño: `/turnos`

```text
📋 Próximos turnos:

🕒 25/11 15:00 — Ana (Corte)
🕒 25/11 17:30 — Beto (Color)
```

Está protegido con el decorador `solo_dueno`, que compara
`update.effective_user.id` con `OWNER_ID`. Si no coincide (o si `OWNER_ID` no
está configurado), responde **"Este comando es solo para el dueño."** y no
consulta la base.

El decorador se escribe una vez y se puede reutilizar en cualquier comando de
administración futuro:

```python
@solo_dueno
async def ver_turnos(update, context):
    ...
```

## Personalizarlo para otro negocio

Casi todo está en [`textos.py`](textos.py): nombre, horarios, precios,
dirección, coordenadas y los formatos de aviso al dueño (`AVISO_DUENO` y
`AVISO_CANCELACION`). Los
horarios son tuplas (`HORARIO_SEMANA`, `HORARIO_SABADO`) para que el texto de
`/horarios` y la validación de turnos usen los mismos números. Para las
coordenadas, abrí Google Maps, hacé clic derecho sobre el local → "¿Qué hay
aquí?" y copiá los dos números en `LATITUD` y `LONGITUD`.

Después, en [`bot.py`](bot.py), cambiá las etiquetas de los botones si querés
otros rubros (por ejemplo "🛠 Servicios" en vez de "💲 Precios").

## Desplegar

El bot usa **polling**: le pregunta a Telegram cada tanto y no abre ningún
puerto. Por eso en Railway, Render o similar tiene que correr como **worker /
proceso en segundo plano**, no como "web service".

Checklist:

1. Crear el servicio apuntando a este repositorio.
2. Cargar `TOKEN` y `OWNER_ID` en el panel de variables de entorno. **No** se
   sube el archivo `.env`.
3. Comando de inicio: `python bot.py`.
4. Elegir una versión de Python que ofrezca la plataforma y probar localmente
   con esa misma versión. `requirements.txt` tiene las versiones exactas que
   usa el proyecto.
5. Montar un **volumen persistente** para `turnos.db` (y `bot.log`), o pasar a
   PostgreSQL. Sin volumen, los turnos se pierden en cada redeploy.
6. Revisar los planes actuales de la plataforma: cambian seguido y no todos los
   planes gratuitos permiten workers o discos persistentes.

La consola del servidor también recibe los logs, así que aunque `bot.log` no
persista, los eventos se pueden ver en el panel de la plataforma.

### Railway, paso a paso

1. En el servicio, ir a **Variables** y cargar:

```dotenv
TOKEN=el_token_real
OWNER_ID=tu_id_numérico
DATA_DIR=/data
# Opcional: solo para que los logs se lean en hora argentina.
# TZ=America/Argentina/Buenos_Aires
```

2. En **Volumes**, agregar un volumen montado en `/data`. Ahí van a vivir
   `turnos.db` y `bot.log`, y sobreviven a los redeploys. Si el volumen está
   montado, Railway expone `RAILWAY_VOLUME_MOUNT_PATH`; el bot lo usa solo
   cuando `DATA_DIR` no está definida.
3. En **Settings → Deploy**, fijar el comando de inicio:

```text
python bot.py
```

Railpack detecta el proyecto por `requirements.txt` y `bot.py`, e instala las
dependencias solo. La versión por defecto es Python 3.13; el proyecto soporta
3.10 o superior.
4. **No** escalar a más de una réplica: dos procesos haciendo polling con el
   mismo token chocan (`Conflict: terminated by other getUpdates request`).
5. Deploy y revisar los logs del servicio. Tiene que aparecer:

```text
Datos en /data (turnos.db y bot.log)
Bot iniciado. Abrí Telegram y mandá /start.
Application started
```

Esa primera línea confirma dónde está escribiendo. Si dice la carpeta del
proyecto y no `/data`, el volumen no está montado: los turnos se van a perder
en el próximo redeploy.
6. Probar la persistencia **después** de montar el volumen: reservar un turno,
   hacer un redeploy y mandar `/turnos`. El turno tiene que seguir ahí. Los
   turnos creados antes de montar el volumen no se recuperan.

## Estructura

```text
telegram-bot-turnos/
├── bot.py              # handlers, teclados, conversación y arranque
├── config.py           # lee TOKEN y OWNER_ID desde .env o el entorno
├── database.py         # SQLite: guardar, consultar y cancelar turnos
├── rutas.py            # carpeta de datos: DATA_DIR, volumen de Railway o local
├── zona.py             # hora argentina, independiente del reloj del servidor
├── logger_config.py    # logging a consola y bot.log, con filtro de token
├── textos.py           # textos y datos del negocio (editar acá)
├── validaciones.py     # validación de nombre y fechas/horarios, sin Telegram
├── turnos.db           # se crea al arrancar (ignorado por git)
├── bot.log             # se crea al arrancar (ignorado por git)
├── img/                # capturas del bot para el README
├── .env.example        # plantilla del .env
├── requirements.txt
├── requirements-dev.txt
└── tests/
    ├── test_bot.py           # textos, reserva, /turnos, /misturnos y avisos
    ├── test_config.py        # lectura de OWNER_ID desde el entorno
    ├── test_database.py      # duplicados, agenda, cancelación y SQL injection
    ├── test_logging.py       # eventos importantes y token fuera de los logs
    ├── test_rutas.py         # DATA_DIR, volumen de Railway y carpeta local
    ├── test_validaciones.py  # nombre y fechas válidas, pasadas, domingos y horarios
    └── test_zona.py          # hora argentina y agenda sin depender del servidor
```

## Tests

No necesitan token ni conexión. Con pytest:

```bash
pip install -r requirements-dev.txt
python -m pytest tests/ -q
```

`test_database.py`, `test_config.py`, `test_logging.py`, `test_rutas.py` y
`test_zona.py` usan fixtures de pytest (`tmp_path`, `monkeypatch`, `caplog`,
`pytest.raises`), así que esos archivos necesitan pytest. `test_bot.py` y
`test_validaciones.py` también se pueden correr sin pytest:

```bash
python tests/test_bot.py
python tests/test_validaciones.py
```

Los tests del aviso usan `AsyncMock` para simular el envío y comprobar que, si
Telegram rechaza el mensaje, el cliente igual recibe su confirmación. Los de
`/turnos` verifican que un usuario que no es el dueño sea rechazado sin
consultar la base, y los de `/misturnos` que un cliente no pueda borrar un
turno ajeno. `test_logging.py` comprueba que el token no aparezca en el archivo
de log, que `httpx` no registre las URLs con token y que los eventos clave
(turno guardado, cancelado e intento no autorizado) queden registrados.

## Seguridad

| Medida | Qué hace |
|---|---|
| Token en `.env` | Ni en el código ni en GitHub; `.env` está ignorado |
| Logs sin token | `httpx` bajado a WARNING y filtro que reemplaza tokens por `<token oculto>` |
| SQL parametrizado | Los valores van con `?`: un nombre con comillas no altera la base |
| Base fuera de git | `turnos.db` tiene datos de clientes y está ignorado |
| Aviso aislado | Si falla el mensaje al dueño, la reserva no se rompe |
| Comando de dueño | `/turnos` compara el ID con `OWNER_ID` antes de consultar |
| Cancelación verificada | `DELETE ... AND chat_id = ?`: no se borran turnos ajenos |
| Nombre validado | 2 a 50 caracteres, sin espacios de más |
| Error controlado | El usuario ve un mensaje genérico, el detalle va al log |
| Opción inválida | Un botón viejo no rompe nada: se muestra el menú |
| `/revoke` documentado | Si el token se filtra, se regenera en BotFather |
