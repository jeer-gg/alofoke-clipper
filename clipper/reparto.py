"""Horarios locales y deduplicación compartida entre páginas."""
import re
import unicodedata


INICIO = 8 * 60        # primer turno del día: 8:00 hora RD
CICLO = 180            # cada página publica cada 3 horas
POR_PAGINA = 5         # turnos por página al día (8:00 a ~23:00)


def _ventanas(indice, total):
    """Inicio y largo (minutos) de cada ventana; las páginas se turnan dentro de cada ciclo."""
    if total not in (1, 2, 3, 4) or not 0 <= indice < total:
        return ()
    largo = CICLO // total
    return tuple((INICIO + k * CICLO + indice * largo, largo) for k in range(POR_PAGINA))


def _minuto(fecha, indice, inicio):
    """Desfase reproducible de 0 a 10 min que cambia cada día."""
    from hashlib import sha256
    dia = fecha.date() if hasattr(fecha, 'date') else fecha
    semilla = int.from_bytes(sha256(f'v15:{indice}:{inicio}'.encode()).digest()[:4], 'big')
    return inicio + (semilla + dia.toordinal() * (7 + indice * 2)) % 11


def horarios_dia(fecha, indice, total=4):
    """Plan reproducible por fecha local: (hora, minuto) de cada turno."""
    return tuple(divmod(_minuto(fecha, indice, ini), 60) for ini, _ in _ventanas(indice, total))


def turno(fecha, indice, total=4):
    actual = fecha.hour * 60 + fecha.minute
    for ini, largo in _ventanas(indice, total):
        # Ventana de tolerancia para análisis, render y retrasos del runner.
        if _minuto(fecha, indice, ini) <= actual < ini + largo:
            return f'{fecha.date()}:{ini}'
    return None


def intervalo_permitido(estado, pid, t, minimo=30):
    """Separación entre reservas de envío, también tras reiniciar."""
    paginas = estado.get('paginas', {})
    propia = paginas.get(pid, {}).get('publicaciones', [])
    todas = [x for p in paginas.values() for x in p.get('publicaciones', [])]
    return (t - max(propia, default=0) >= max(120, minimo) * 60
            and t - max(todas, default=0) >= 30 * 60)


def huella(texto):
    texto = unicodedata.normalize('NFKD', texto.lower())
    palabras = re.findall(r'\w+', ''.join(c for c in texto if not unicodedata.combining(c)))
    return sorted(set(' '.join(palabras[i:i+4]) for i in range(len(palabras)-3)))


def duplicado(a, b):
    if a['nombre'] == b['nombre'] or (a.get('sha256') and a.get('sha256') == b.get('sha256')):
        return True
    x, y = set(a.get('huella', [])), set(b.get('huella', []))
    return min(len(x), len(y)) >= 8 and len(x & y) / min(len(x),len(y)) >= .6
