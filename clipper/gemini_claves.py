"""Gestión central de Gemini: prioridad, pausas y avisos sin credenciales."""
import re
import hashlib
import time
import random
import threading
import math
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from zoneinfo import ZoneInfo
import requests
from . import config

INTERVALO = 60
CAMBIO_MIN = 180
CAMBIO_MAX = 300
AVISO_REPETIDO = 1800
_pausas = {}
_fallos = {}
_avisados = {}
_ultimo = None
_ultimo_fin = None
_ultima_clave = None
_lock = threading.RLock()
_memoria = {}

def vincular_estado(estado):
    global _memoria
    _memoria = estado.setdefault('gemini_estado_v2', {})
    vigentes = {_huella(k) for k in claves()}
    invalidas = _memoria.setdefault('invalidas', {})
    pausas = _memoria.setdefault('pausas', {})
    for k in list(pausas):
        if k.split(':',1)[0] not in vigentes or pausas[k][0] <= time.time(): pausas.pop(k)
    for k in list(invalidas):
        if k not in vigentes: invalidas.pop(k)

def _huella(clave):
    return hashlib.sha256(clave.encode()).hexdigest()



def claves():
    raw = re.sub(r'\\[nrt]', ' ', config.GEMINI_API_KEY)
    raw = raw.translate(dict.fromkeys(map(ord, '\ufeff\u200b\u200c\u200d\u2060')))
    return list(dict.fromkeys(v for x in re.split(r'[\s,;]+', raw)
                              if (v := x.strip('"\'[]'))))


def _datos(r):
    try:
        d = r.json()
        return d.get('error', {}) if isinstance(d, dict) else {}
    except (ValueError, TypeError, AttributeError):
        return {}


def _motivo(r):
    cuerpo = str(_datos(r)).lower()
    c = r.status_code
    if any(s in cuerpo for s in ('api_key_invalid', 'api_key_expired', 'api_key_service_blocked', 'api key not valid', 'invalid api key')):
        return 'credencial inválida'
    if any(s in cuerpo for s in ('billing_disabled', 'billing_not_enabled', 'enable billing', 'billing is not enabled')):
        return 'facturación no habilitada'
    if c == 401: return 'credencial inválida'
    if c == 429:
        if any(s in cuerpo for s in ('perday','per_day','per day','daily quota','daily limit','requestsperday','tokensperday')):
            return 'cuota diaria'
        if any(s in cuerpo for s in ('spend cap','spend rate','spend_cap','insufficient balance','billing limit')):
            return 'límite de gasto'
        if any(s in cuerpo for s in ('perminute','per_minute','per minute','rpm','tpm')):
            return 'cuota por minuto'
        return 'cuota o límite no especificado'
    return {401:'autenticación rechazada',403:'acceso denegado',400:'solicitud inválida',404:'modelo no disponible'}.get(c, 'fallo temporal del servicio' if c >= 500 else 'solicitud rechazada')


def _espera(r, motivo, n):
    valores = []
    h = getattr(r, 'headers', {}).get('Retry-After')
    if isinstance(h, str):
        try: valores.append(float(h))
        except ValueError:
            try: valores.append((parsedate_to_datetime(h)-datetime.now(timezone.utc)).total_seconds())
            except (ValueError, TypeError, OverflowError): pass
    d = _datos(r)
    if isinstance(d, dict):
        for item in d.get('details', []) or []:
            if not isinstance(item, dict): continue
            v = item.get('retryDelay', '')
            if isinstance(v, str) and re.fullmatch(r'\d+(?:\.\d+)?s',v): valores.append(float(v[:-1]))
    minimo = max((x for x in valores if math.isfinite(x) and x >= 0), default=0)
    if motivo == 'cuota diaria':
        ahora = datetime.now(ZoneInfo('America/Los_Angeles'))
        manana = (ahora+timedelta(days=1)).replace(hour=0,minute=0,second=0,microsecond=0)
        return max(minimo, (manana.astimezone(timezone.utc)-ahora.astimezone(timezone.utc)).total_seconds()+5)
    base = 3600 if r.status_code in (400,401,403) else 600 if motivo == 'límite de gasto' else min(900,60*2**min(n-1,4))
    return max(minimo,base)+random.uniform(2,8)


def _respuesta(c):
    r = requests.Response(); r.status_code = c
    r._content = b'{"error":{"status":"RESOURCE_EXHAUSTED"}}' if c == 429 else b'{"error":{"status":"UNAVAILABLE"}}'
    return r


def _aviso(modelo, estado):
    # Firma estable: no incluye segundos restantes ni la distinción en espera.
    firma = (modelo, tuple(estado))
    if _avisados.get(modelo) == firma or _memoria.setdefault('avisos', {}).get(modelo) == list(estado): return
    _avisados[modelo] = firma
    _memoria['avisos'][modelo] = list(estado)
    texto = '[Alofoke] Gemini (' + modelo + '): ' + '; '.join(estado)
    print(texto, flush=True)
    try:
        from . import publicar
        publicar.telegram(texto)
    except Exception:
        print('[Gemini] No se pudo enviar el diagnóstico', flush=True)


def _enviar(url, clave, base, kwargs):
    global _ultimo, _ultimo_fin, _ultima_clave
    if _ultimo is not None:
        objetivo = _ultimo + INTERVALO
        if clave != _ultima_clave:
            objetivo = max(objetivo, _ultimo_fin + random.randint(CAMBIO_MIN,CAMBIO_MAX))
        demora = objetivo-time.monotonic()
        if demora > 0: time.sleep(demora)
    _ultimo = time.monotonic(); _ultima_clave = clave
    try:
        return requests.post(url, headers={**base,'x-goog-api-key':clave}, **kwargs)
    except requests.RequestException as e:
        # No propagar mensajes que puedan contener cabeceras o credenciales.
        raise requests.RequestException('Gemini: error de conexión ('+type(e).__name__+')') from None
    finally:
        _ultimo_fin = time.monotonic()


def post(url, *, headers=None, **kwargs):
    with _lock:
        llaves = claves()
        if not llaves: raise RuntimeError('Falta GEMINI_API_KEY')
        base = {k:v for k,v in (headers or {}).items() if k.lower() != 'x-goog-api-key'}
        kwargs['allow_redirects'] = False
        modelo = url.rsplit('/',1)[-1].split(':')[0]
        estados = []; ultimo = None
        for i, clave in enumerate(llaves,1):
            ident = (clave, modelo)
            huella = _huella(clave)
            if huella in _memoria.setdefault('invalidas', {}):
                estados.append(f'Clave {i}: credencial inválida (HTTP 401 o clave rechazada)'); continue
            persistidas = _memoria.setdefault('pausas', {})
            id_persistente = huella + ':' + modelo
            guardado = persistidas.get(id_persistente)
            if ident not in _pausas and guardado and guardado[0] > time.time():
                estados.append(f'Clave {i}: {guardado[1]}'); continue
            bloqueo = _pausas.get(ident)
            if bloqueo and bloqueo[0] > time.monotonic():
                estados.append(f'Clave {i}: {bloqueo[1]}'); continue
            r = _enviar(url, clave, base, kwargs)
            c = r.status_code
            if 200 <= c < 300:
                _pausas.pop(ident,None); _fallos.pop(ident,None); persistidas.pop(id_persistente,None)
                if estados or modelo in _memoria.setdefault('avisos', {}): _aviso(modelo, estados+[f'Clave {i}: conexión exitosa'])
                return r
            motivo = _motivo(r)
            if c in (500,502,503,504):
                # El módulo solicitante puede reintentar el mismo modelo; no rotar por caída del servidor.
                n = _fallos.get(ident,0)+1; _fallos[ident]=n
                espera = _espera(r,motivo,n)
                global _ultimo
                _ultimo = max(_ultimo, time.monotonic()+espera-INTERVALO)
                return r
            if c not in (401,403,429) and motivo not in ('credencial inválida','facturación no habilitada'):
                return r
            if c == 401 or motivo == 'credencial inválida':
                _memoria['invalidas'][huella] = True
                estados.append(f'Clave {i}: credencial inválida (HTTP 401 o clave rechazada)')
                ultimo = r
                continue
            n = _fallos.get(ident,0)+1; _fallos[ident]=n
            etiqueta = f'{motivo} (HTTP {c})'
            espera = _espera(r,motivo,n)
            _pausas[ident] = (time.monotonic()+espera, etiqueta)
            persistidas[id_persistente] = [time.time()+espera, etiqueta]
            estados.append(f'Clave {i}: {etiqueta}'); ultimo = r
        _aviso(modelo, estados+['Ninguna clave disponible'])
        return ultimo if ultimo is not None else _respuesta(429)
