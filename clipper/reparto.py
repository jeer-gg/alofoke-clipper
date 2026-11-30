"""Horarios locales y deduplicación compartida entre páginas."""
import re
import unicodedata


HORARIOS = ((8,12,18),(9,13,19),(10,14,20),(11,15,21))


def horarios_dia(fecha, indice):
    """Plan reproducible por fecha local, independiente de reinicios y de Gemini.

    Minutos 05–35: entre objetivos de horas consecutivas hay al menos 30 min.
    El identificador del turno conserva el formato V13 para no duplicar al migrar.
    """
    from hashlib import sha256
    if not 0 <= indice < len(HORARIOS):
        return ()
    dia = fecha.date() if hasattr(fecha, 'date') else fecha
    # Una rotación diaria garantiza que cada objetivo cambie de minuto al día siguiente.
    return tuple((h, 5 + (int.from_bytes(sha256(f'v14:{indice}:{h}'.encode()).digest()[:4], 'big')
                         + dia.toordinal() * (7 + indice * 2)) % 31)
                 for h in HORARIOS[indice])


def turno(fecha, indice, total=4):
    if total not in (1,2,3,4) or not 0 <= indice < total:
        return None
    for hora, minuto in horarios_dia(fecha, indice):
        # Ventana de tolerancia para análisis, render y retrasos del runner.
        if fecha.hour == hora and fecha.minute >= minuto:
            return f'{fecha.date()}:{hora * 60}'
    return None


def intervalo_permitido(estado, pid, t, minimo=30):
    """Separación entre reservas de envío, también tras reiniciar."""
    paginas = estado.get('paginas', {})
    propia = paginas.get(pid, {}).get('publicaciones', [])
    todas = [x for p in paginas.values() for x in p.get('publicaciones', [])]
    return (t - max(propia, default=0) >= max(180, minimo) * 60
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
