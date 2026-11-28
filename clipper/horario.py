"""Ventanas de publicación por página, en hora dominicana."""
from datetime import datetime

HORARIOS = ((8, 12, 18), (9, 13, 19), (10, 14, 20), (11, 15, 21))
VENTANA_MIN = 60


def franja(fecha, indice=0):
    minuto = fecha.hour * 60 + fecha.minute
    return next((h for h in HORARIOS[indice % len(HORARIOS)]
                 if h * 60 <= minuto < h * 60 + VENTANA_MIN), None)


def disponible(fecha, publicaciones, maximo=3, indice=0):
    actual = franja(fecha, indice)
    if actual is None:
        return False
    hoy = [datetime.fromtimestamp(t, fecha.tzinfo) for t in publicaciones]
    hoy = [f for f in hoy if f.date() == fecha.date()]
    return len(hoy) < maximo and all(franja(f, indice) != actual for f in hoy)
