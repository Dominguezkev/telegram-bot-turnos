"""Acceso a SQLite: tabla de turnos y operaciones.

El archivo ``turnos.db`` vive junto al bot y está ignorado por git porque
contiene datos de clientes. En el despliegue (Railway/Render) va a necesitar
un volumen persistente o PostgreSQL.
"""
import sqlite3
from contextlib import closing
from datetime import date, datetime
from pathlib import Path

from rutas import carpeta_datos
from zona import ahora_local

# En producción se monta un volumen (por ejemplo /data) y se configura
# DATA_DIR. Si falta, rutas.py usa el volumen que detecta Railway. Sin nada
# de eso, todo queda junto al código, como en local.
DATA_DIR = carpeta_datos()
DB = str(DATA_DIR / "turnos.db")


def _conectar() -> sqlite3.Connection:
    return sqlite3.connect(DB)


def init_db() -> None:
    """Crea la carpeta y la tabla si no existen. Se llama en cada arranque."""
    Path(DB).parent.mkdir(parents=True, exist_ok=True)
    with closing(_conectar()) as con, con:
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS turnos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                chat_id INTEGER NOT NULL,
                nombre TEXT NOT NULL,
                servicio TEXT NOT NULL,
                fecha_hora TEXT NOT NULL UNIQUE
            )
            """
        )


def guardar_turno(
    chat_id: int, nombre: str, servicio: str, fecha: datetime
) -> bool:
    """Guarda un turno. Devuelve False si ese horario ya estaba ocupado.

    Los valores van con ``?`` (consultas parametrizadas): así un nombre con
    comillas o SQL adentro se guarda como texto y no altera la base.
    """
    try:
        with closing(_conectar()) as con, con:
            con.execute(
                "INSERT INTO turnos (chat_id, nombre, servicio, fecha_hora) "
                "VALUES (?, ?, ?, ?)",
                (chat_id, nombre, servicio, fecha.strftime("%Y-%m-%d %H:%M")),
            )
        return True
    except sqlite3.IntegrityError:
        # La restricción UNIQUE de fecha_hora impide dos turnos a la misma hora.
        return False


def horarios_ocupados(dia: date | datetime) -> list[str]:
    """Devuelve las horas ya reservadas para ese día, ej: ['15:00', '17:30']."""
    patron = f"{dia.strftime('%Y-%m-%d')}%"
    with closing(_conectar()) as con:
        filas = con.execute(
            "SELECT fecha_hora FROM turnos WHERE fecha_hora LIKE ? "
            "ORDER BY fecha_hora",
            (patron,),
        ).fetchall()
    return [fila[0][11:16] for fila in filas]


def _ahora_texto() -> str:
    """Las fechas se guardan como 'AAAA-MM-DD HH:MM', así que comparar texto sirve."""
    return ahora_local().strftime("%Y-%m-%d %H:%M")


def turnos_proximos() -> list[tuple[int, str, str, str]]:
    """Todos los turnos futuros, ordenados por fecha (para el dueño)."""
    with closing(_conectar()) as con:
        return con.execute(
            "SELECT id, nombre, servicio, fecha_hora FROM turnos "
            "WHERE fecha_hora >= ? ORDER BY fecha_hora",
            (_ahora_texto(),),
        ).fetchall()


def turnos_de(chat_id: int) -> list[tuple[int, str, str]]:
    """Turnos futuros de un cliente: (id, servicio, fecha_hora)."""
    with closing(_conectar()) as con:
        return con.execute(
            "SELECT id, servicio, fecha_hora FROM turnos "
            "WHERE chat_id = ? AND fecha_hora >= ? ORDER BY fecha_hora",
            (chat_id, _ahora_texto()),
        ).fetchall()


def turno_de(turno_id: int, chat_id: int) -> tuple[str, str, str] | None:
    """Datos de un turno SI pertenece a ese cliente: (nombre, servicio, fecha_hora).

    Se usa antes de borrar para poder avisarle al dueño qué turno se canceló.
    """
    with closing(_conectar()) as con:
        fila = con.execute(
            "SELECT nombre, servicio, fecha_hora FROM turnos "
            "WHERE id = ? AND chat_id = ?",
            (turno_id, chat_id),
        ).fetchone()
    return tuple(fila) if fila else None


def cancelar_turno(turno_id: int, chat_id: int) -> bool:
    """Borra el turno SOLO si pertenece a ese cliente. True si lo borró.

    El ``AND chat_id = ?`` es clave: aunque alguien adivine el número de turno
    de otra persona, no puede borrarlo.
    """
    with closing(_conectar()) as con:
        cur = con.execute(
            "DELETE FROM turnos WHERE id = ? AND chat_id = ?",
            (turno_id, chat_id),
        )
        con.commit()
        return cur.rowcount > 0
