# tests/test_database.py
"""Tests de SQLite con una base temporal (nunca tocan turnos.db real).

Requieren pytest por los fixtures tmp_path y monkeypatch:

    pytest tests/test_database.py
"""
import sqlite3
from contextlib import closing
from datetime import date, datetime

import database


def preparar(tmp_path, monkeypatch):
    """Apunta database.DB a un archivo temporal y crea la tabla."""
    monkeypatch.setattr(database, "DB", str(tmp_path / "test.db"))
    database.init_db()


def test_no_permite_duplicados(tmp_path, monkeypatch):
    preparar(tmp_path, monkeypatch)
    fecha = datetime(2026, 11, 25, 15, 0)

    assert database.guardar_turno(1, "Ana", "Corte", fecha) is True
    assert database.guardar_turno(2, "Beto", "Color", fecha) is False


def test_otro_horario_del_mismo_dia_se_guarda(tmp_path, monkeypatch):
    preparar(tmp_path, monkeypatch)

    assert database.guardar_turno(
        1, "Ana", "Corte", datetime(2026, 11, 25, 15, 0)
    ) is True
    assert database.guardar_turno(
        2, "Beto", "Color", datetime(2026, 11, 25, 16, 0)
    ) is True


def test_init_db_se_puede_llamar_varias_veces(tmp_path, monkeypatch):
    preparar(tmp_path, monkeypatch)
    database.init_db()
    database.init_db()

    assert database.guardar_turno(
        1, "Ana", "Corte", datetime(2026, 11, 25, 15, 0)
    ) is True


def test_horarios_ocupados_del_dia(tmp_path, monkeypatch):
    preparar(tmp_path, monkeypatch)
    database.guardar_turno(1, "Ana", "Corte", datetime(2026, 11, 25, 17, 30))
    database.guardar_turno(2, "Beto", "Color", datetime(2026, 11, 25, 15, 0))
    database.guardar_turno(3, "Caro", "Peinado", datetime(2026, 11, 26, 10, 0))

    assert database.horarios_ocupados(date(2026, 11, 25)) == ["15:00", "17:30"]


def test_horarios_ocupados_dia_sin_turnos(tmp_path, monkeypatch):
    preparar(tmp_path, monkeypatch)

    assert database.horarios_ocupados(date(2026, 11, 25)) == []


def test_turnos_proximos_ordena_y_saltea_los_pasados(tmp_path, monkeypatch):
    preparar(tmp_path, monkeypatch)
    database.guardar_turno(1, "Ana", "Corte", datetime(2099, 1, 5, 16, 0))
    database.guardar_turno(2, "Beto", "Color", datetime(2099, 1, 5, 10, 0))
    database.guardar_turno(3, "Caro", "Peinado", datetime(2000, 1, 5, 10, 0))

    filas = database.turnos_proximos()

    assert [fila[1] for fila in filas] == ["Beto", "Ana"]
    assert filas[0][2:] == ("Color", "2099-01-05 10:00")


def test_turnos_de_filtra_por_cliente_y_por_futuro(tmp_path, monkeypatch):
    preparar(tmp_path, monkeypatch)
    database.guardar_turno(1, "Ana", "Corte", datetime(2099, 1, 5, 15, 0))
    database.guardar_turno(2, "Beto", "Color", datetime(2099, 1, 5, 16, 0))
    database.guardar_turno(1, "Ana", "Peinado", datetime(2000, 1, 5, 10, 0))

    filas = database.turnos_de(1)

    assert len(filas) == 1
    assert filas[0][1:] == ("Corte", "2099-01-05 15:00")


def test_turno_de_solo_devuelve_si_es_del_cliente(tmp_path, monkeypatch):
    preparar(tmp_path, monkeypatch)
    database.guardar_turno(1, "Ana", "Corte", datetime(2099, 1, 5, 15, 0))
    turno_id = database.turnos_de(1)[0][0]

    assert database.turno_de(turno_id, 1) == ("Ana", "Corte", "2099-01-05 15:00")
    assert database.turno_de(turno_id, 2) is None


def test_cancelar_solo_si_es_tu_turno(tmp_path, monkeypatch):
    preparar(tmp_path, monkeypatch)
    fecha = datetime(2099, 1, 5, 10, 0)  # lejana: el test no caduca nunca

    database.guardar_turno(1, "Ana", "Corte", fecha)
    turno_id = database.turnos_de(1)[0][0]

    assert database.cancelar_turno(turno_id, chat_id=2) is False  # otro cliente
    assert database.cancelar_turno(turno_id, chat_id=1) is True   # el dueño
    assert database.turnos_de(1) == []
    # El horario quedó libre: otro cliente puede reservarlo.
    assert database.guardar_turno(3, "Beto", "Color", fecha) is True


def test_cancelar_turno_inexistente_devuelve_false(tmp_path, monkeypatch):
    preparar(tmp_path, monkeypatch)

    assert database.cancelar_turno(999, chat_id=1) is False


def test_nombre_con_sql_no_rompe_la_base(tmp_path, monkeypatch):
    # Si el INSERT se armara pegando texto, esto borraría la tabla.
    preparar(tmp_path, monkeypatch)
    peligroso = "Ana'); DROP TABLE turnos;--"

    assert database.guardar_turno(
        1, peligroso, "Corte", datetime(2026, 11, 25, 15, 0)
    ) is True

    with closing(sqlite3.connect(database.DB)) as con:
        fila = con.execute("SELECT nombre FROM turnos").fetchone()
        cantidad_tablas = con.execute(
            "SELECT COUNT(*) FROM sqlite_master WHERE name = 'turnos'"
        ).fetchone()[0]

    assert fila[0] == peligroso, "el nombre tiene que guardarse tal cual"
    assert cantidad_tablas == 1, "la tabla sigue existiendo"
