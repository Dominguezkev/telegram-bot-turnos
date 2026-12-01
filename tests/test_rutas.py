# tests/test_rutas.py
"""Tests de la carpeta de datos: DATA_DIR, volumen de Railway y local.

Requieren pytest por los fixtures tmp_path y monkeypatch:

    pytest tests/test_rutas.py
"""
from pathlib import Path

import database
import logger_config
import rutas


def test_sin_variables_usa_la_carpeta_del_proyecto(monkeypatch):
    monkeypatch.delenv("DATA_DIR", raising=False)
    monkeypatch.delenv("RAILWAY_VOLUME_MOUNT_PATH", raising=False)

    assert rutas.carpeta_datos() == rutas.BASE_DIR


def test_data_dir_tiene_prioridad(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("RAILWAY_VOLUME_MOUNT_PATH", "/otra/carpeta")

    assert rutas.carpeta_datos() == tmp_path


def test_usa_el_volumen_de_railway_si_falta_data_dir(monkeypatch, tmp_path):
    monkeypatch.delenv("DATA_DIR", raising=False)
    monkeypatch.setenv("RAILWAY_VOLUME_MOUNT_PATH", str(tmp_path))

    assert rutas.carpeta_datos() == tmp_path


def test_data_dir_vacio_no_rompe(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", "")
    monkeypatch.setenv("RAILWAY_VOLUME_MOUNT_PATH", str(tmp_path))

    assert rutas.carpeta_datos() == tmp_path


def test_la_base_y_el_log_comparten_la_carpeta():
    assert Path(database.DB).parent == database.DATA_DIR
    assert logger_config.RUTA_LOG.parent == database.DATA_DIR
