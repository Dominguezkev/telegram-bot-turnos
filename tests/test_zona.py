# tests/test_zona.py
"""Tests de la hora local: Argentina es UTC-3 y no depende del servidor.

Requieren pytest por monkeypatch:

    pytest tests/test_zona.py
"""
from datetime import datetime, timedelta, timezone

import database
import textos
import validaciones
import zona


def test_argentina_esta_tres_horas_atras_de_utc():
    utc = datetime.now(timezone.utc).replace(tzinfo=None)
    diferencia = utc - zona.ahora_local()

    assert timedelta(hours=2, minutes=59) < diferencia < timedelta(
        hours=3, minutes=1
    )


def test_validar_fecha_usa_la_hora_local(monkeypatch):
    # 22:00 en Buenos Aires: "hoy 19:00" ya pasó, aunque en UTC sea mañana.
    monkeypatch.setattr(
        validaciones, "ahora_local", lambda: datetime(2026, 12, 1, 22, 0)
    )

    _, error = validaciones.validar_fecha("01/12 19:00")

    assert error == textos.ERROR_FECHA_PASADA


def test_la_agenda_compara_en_hora_local(monkeypatch, tmp_path):
    monkeypatch.setattr(database, "DB", str(tmp_path / "test.db"))
    database.init_db()
    # A las 17:00 locales, un turno de las 18:00 todavía es futuro.
    # Si se usara UTC (20:00), el turno quedaría afuera de la agenda.
    monkeypatch.setattr(
        database, "ahora_local", lambda: datetime(2026, 12, 1, 17, 0)
    )
    database.guardar_turno(1, "Ana", "Corte", datetime(2026, 12, 1, 18, 0))

    assert len(database.turnos_proximos()) == 1
    assert len(database.turnos_de(1)) == 1
