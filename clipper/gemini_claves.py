"""Prioridad de claves Gemini compartida por todos los módulos del proceso."""
import re
import time
import requests
from . import config

_pausas = {}
_GRACIA = 300


def claves():
    return list(dict.fromkeys(x for x in re.split(r'[\s,;]+', config.GEMINI_API_KEY.strip()) if x))


def _error_clave(r):
    if r.status_code in (401, 403, 429):
        return True
    if r.status_code == 400:
        try:
            error = r.json().get('error', {})
            return any(isinstance(d, dict) and d.get('reason') in ('API_KEY_INVALID', 'API_KEY_EXPIRED', 'API_KEY_SERVICE_BLOCKED') for d in error.get('details', []))
        except (ValueError, AttributeError, TypeError):
            return False
    return False


def post(url, *, headers=None, **kwargs):
    llaves = claves()
    if not llaves:
        raise RuntimeError('Falta GEMINI_API_KEY')
    base = dict(headers or {})
    kwargs.setdefault('allow_redirects', False)
    ultimo = None
    ahora = time.monotonic()
    disponibles = [(i, k) for i, k in enumerate(llaves, 1) if _pausas.get(k, 0) <= ahora]
    if not disponibles:
        # Devolver un estado de cuota sin llamar a una clave aún en pausa.
        r = requests.Response()
        r.status_code = 429
        r._content = b'{"error":{"status":"RESOURCE_EXHAUSTED"}}'
        return r
    for i, clave in disponibles:
        r = requests.post(url, headers={**base, 'x-goog-api-key': clave}, **kwargs)
        if not _error_clave(r):
            return r
        ultimo = r
        # Con una sola clave se conserva el comportamiento original.
        if len(llaves) > 1:
            _pausas[clave] = time.monotonic() + _GRACIA
            print(f'[Gemini] clave {i}/{len(llaves)} en pausa (HTTP {r.status_code}); probando respaldo si disponible')
    return ultimo
