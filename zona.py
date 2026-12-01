"""Hora local del negocio, sin depender del reloj del servidor.

Railway y la mayoría de los servidores corren en UTC. En Argentina eso
significa que, después de las 21:00, para el servidor ya es el día siguiente.
Como las fechas de los turnos se comparan en hora local, usar UTC haría que
"hoy" se rechace como fecha pasada y que los turnos del día desaparezcan de
las listas. Por eso todo el código pide la hora acá.
"""
from datetime import datetime
from zoneinfo import ZoneInfo

# Argentina no tiene horario de verano: es UTC-3 todo el año.
ZONA = ZoneInfo("America/Argentina/Buenos_Aires")


def ahora_local() -> datetime:
    """Hora actual en Buenos Aires, sin tzinfo (igual que el resto del código)."""
    return datetime.now(ZONA).replace(tzinfo=None)
