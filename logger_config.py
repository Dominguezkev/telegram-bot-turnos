"""Configuración centralizada de logging: consola + archivo que rota.

El log es el diario del bot. En un servidor, cuando algo falla de madrugada,
es lo único que cuenta qué pasó. Se escribe en ``bot.log`` (ignorado por git)
y también en la consola.
"""
import logging
import os
import re
from logging.handlers import RotatingFileHandler
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

# Igual que database.py: si hay DATA_DIR (volumen en producción), el log va ahí.
DATA_DIR = Path(os.getenv("DATA_DIR", BASE_DIR))
RUTA_LOG = DATA_DIR / "bot.log"

FORMATO = "%(asctime)s | %(levelname)s | %(name)s | %(message)s"


class OcultarToken(logging.Filter):
    """Reemplaza cualquier token de BotFather que aparezca en un mensaje.

    La defensa principal es bajar ``httpx`` a WARNING (sus URLs incluyen el
    token), pero este filtro cubre cualquier otro logger que se escape.
    """

    # Sin \b al principio: en las URLs el token viene pegado a "bot".
    PATRON = re.compile(r"\d{5,}:[A-Za-z0-9_-]{10,}")

    @classmethod
    def _limpiar(cls, valor):
        if isinstance(valor, str):
            return cls.PATRON.sub("<token oculto>", valor)
        return valor

    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = self._limpiar(record.msg)
        if isinstance(record.args, tuple):
            record.args = tuple(self._limpiar(arg) for arg in record.args)
        elif isinstance(record.args, dict):
            record.args = {
                clave: self._limpiar(valor)
                for clave, valor in record.args.items()
            }
        return True


def configurar_logging(ruta_log: str | Path | None = None) -> None:
    """Configura logging de consola y archivo con rotación.

    ``ruta_log`` existe para los tests: permite escribir en una carpeta
    temporal en vez de tocar el ``bot.log`` real.
    """
    formato = logging.Formatter(FORMATO)

    consola = logging.StreamHandler()
    consola.setFormatter(formato)

    ruta = Path(ruta_log or RUTA_LOG)
    ruta.parent.mkdir(parents=True, exist_ok=True)

    # Al llegar a 1 MB, el archivo pasa a bot.log.1 y se guardan 3 viejos.
    archivo = RotatingFileHandler(
        ruta,
        maxBytes=1_000_000,
        backupCount=3,
        encoding="utf-8",
    )
    archivo.setFormatter(formato)

    filtro = OcultarToken()
    consola.addFilter(filtro)
    archivo.addFilter(filtro)

    logging.basicConfig(
        level=logging.INFO,
        handlers=[consola, archivo],
        force=True,  # si se llama dos veces, no duplica handlers
    )

    # httpx escribe la URL completa de cada pedido, y la de Telegram incluye
    # el token. En INFO lo estaríamos filtrando en los logs.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    # httpcore es la capa de abajo; por las dudas, también se silencia.
    logging.getLogger("httpcore").setLevel(logging.WARNING)
