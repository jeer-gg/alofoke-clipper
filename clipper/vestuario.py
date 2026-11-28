"""Rotación determinista por fecha local: no depende de reinicios ni del número de clips."""
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ZONA = ZoneInfo('America/Santo_Domingo')
INICIO = date(2026, 11, 28)
PERSONAJES = ('nico', 'luna', 'marco', 'mia')


def hoy():
    return datetime.now(ZONA).date()


def retrato(indice, fecha=None):
    fecha = fecha if fecha is not None else hoy()
    if isinstance(fecha, datetime):
        if fecha.tzinfo is None:
            raise ValueError('Fecha sin zona horaria')
        fecha = fecha.astimezone(ZONA).date()
    variante = (fecha - INICIO).days % 4 + 1
    nombre = PERSONAJES[indice % 4]
    sufijo = '' if variante == 1 else f'_{variante:02d}'
    return Path(__file__).parent / 'assets' / 'realistas' / f'{nombre}{sufijo}.png'
