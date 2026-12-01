"""Dónde viven los datos del bot: ``turnos.db`` y ``bot.log``.

Prioridad:

1. ``DATA_DIR``: variable propia, sirve en cualquier plataforma.
2. ``RAILWAY_VOLUME_MOUNT_PATH``: la setea Railway sola cuando hay un
   volumen montado en el servicio.
3. La carpeta del proyecto: desarrollo local.

Así, si en Railway hay un volumen pero alguien olvidó cargar ``DATA_DIR``,
los datos igual se guardan en el volumen y sobreviven a los redeploys.
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


def carpeta_datos() -> Path:
    """Carpeta persistente elegida, o la del proyecto si no hay ninguna."""
    elegida = os.getenv("DATA_DIR") or os.getenv("RAILWAY_VOLUME_MOUNT_PATH")
    return Path(elegida) if elegida else BASE_DIR
