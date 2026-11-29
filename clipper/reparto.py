"""Horarios locales y deduplicación compartida entre páginas."""
import re
import unicodedata


HORARIOS = ((8,12,18),(9,13,19),(10,14,20),(11,15,21))


def turno(fecha, indice, total=4):
    if total not in (1,2,3,4) or not 0 <= indice < total:
        return None
    if fecha.hour in HORARIOS[indice]:
        return f'{fecha.date()}:{fecha.hour * 60}'
    return None


def huella(texto):
    texto = unicodedata.normalize('NFKD', texto.lower())
    palabras = re.findall(r'\w+', ''.join(c for c in texto if not unicodedata.combining(c)))
    return sorted(set(' '.join(palabras[i:i+4]) for i in range(len(palabras)-3)))


def duplicado(a, b):
    if a['nombre'] == b['nombre'] or (a.get('sha256') and a.get('sha256') == b.get('sha256')):
        return True
    x, y = set(a.get('huella', [])), set(b.get('huella', []))
    return min(len(x), len(y)) >= 8 and len(x & y) / min(len(x),len(y)) >= .6
