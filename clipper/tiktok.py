"""Publicación en TikTok a través de Zernio (https://docs.zernio.com).

Secretos:
  ZERNIO_API_KEY   clave de la API de Zernio (Settings > API keys)
  TIKTOK_CUENTAS   JSON, por ejemplo:
    [{"nombre": "Alofoke TikTok 1", "usuario": "micuenta1", "avatar": "luna"},
     {"nombre": "Alofoke TikTok 2", "usuario": "micuenta2", "avatar": "marco"}]
  Cada cuenta puede llevar su propio "api_key" (si están en cuentas de Zernio distintas)
  y su "account_id"; si falta, se busca por "usuario" en Zernio.
"""
import json
import os
import time
from datetime import datetime
from zoneinfo import ZoneInfo

import requests

BASE = "https://zernio.com/api/v1"
MAX_POR_DIA = 5             # Reels por cuenta en 24 h
DURACION_MIN = 60.5         # TikTok paga por videos de más de 1 minuto
ENTRE_POSTS = 150 * 60      # al menos 2 h 30 min entre publicaciones de una misma cuenta
HORAS = range(8, 24)        # publica de 8:00 a 23:59 hora RD
TIEMPO = 120


class ErrorZernio(RuntimeError):
    pass


def _leer_cuentas():
    try:
        datos = json.loads(os.environ.get("TIKTOK_CUENTAS", "") or "[]")
    except ValueError:
        print("[tiktok] TIKTOK_CUENTAS no es un JSON válido")
        return []
    if isinstance(datos, dict):
        datos = [datos]
    cuentas = []
    for i, c in enumerate(datos if isinstance(datos, list) else []):
        if not isinstance(c, dict):
            continue
        clave = str(c.get("api_key") or os.environ.get("ZERNIO_API_KEY", "")).strip()
        usuario = str(c.get("usuario", "")).strip().lstrip("@")
        if not clave or not (usuario or c.get("account_id")):
            print(f"[tiktok] cuenta {i+1} incompleta (falta clave de Zernio o usuario)")
            continue
        cuentas.append({"nombre": str(c.get("nombre") or usuario or f"TikTok {i+1}").strip(),
                        "usuario": usuario, "account_id": str(c.get("account_id", "")).strip(),
                        "api_key": clave, "avatar": c.get("avatar"), "id": f"tiktok:{usuario or c.get('account_id')}"})
    return cuentas[:4]


CUENTAS = _leer_cuentas()


def activo():
    return bool(CUENTAS)


def _cabeceras(cuenta):
    return {"Authorization": f"Bearer {cuenta['api_key']}", "Content-Type": "application/json"}


def _ok(r, paso):
    if r.status_code >= 400:
        try:
            detalle = r.json().get("error") or r.json().get("message") or ""
        except ValueError:
            detalle = ""
        raise ErrorZernio(f"{paso}: HTTP {r.status_code} {str(detalle)[:160]}")
    try:
        return r.json()
    except ValueError:
        return {}


def cuenta_id(cuenta):
    """accountId de Zernio; si no está en el secreto, lo busca por el usuario de TikTok."""
    if cuenta.get("account_id"):
        return cuenta["account_id"]
    r = requests.get(f"{BASE}/accounts/health", headers=_cabeceras(cuenta), timeout=TIEMPO)
    for a in _ok(r, "cuentas").get("accounts", []):
        if a.get("platform") == "tiktok" and str(a.get("username", "")).lstrip("@").lower() == cuenta["usuario"].lower():
            cuenta["account_id"] = a.get("accountId") or a.get("_id") or ""
            if cuenta["account_id"]:
                return cuenta["account_id"]
    raise ErrorZernio(f"la cuenta @{cuenta['usuario']} no está conectada en Zernio")


def subir_video(ruta, cuenta):
    """Sube el MP4 al almacenamiento de Zernio y devuelve su URL pública."""
    r = requests.post(f"{BASE}/media/presign", headers=_cabeceras(cuenta), timeout=TIEMPO,
                      json={"filename": os.path.basename(ruta), "contentType": "video/mp4",
                            "size": os.path.getsize(ruta)})
    datos = _ok(r, "presign")
    if not datos.get("uploadUrl") or not datos.get("publicUrl"):
        raise ErrorZernio("presign sin URL de subida")
    with open(ruta, "rb") as f:
        r = requests.put(datos["uploadUrl"], data=f, headers={"Content-Type": "video/mp4"}, timeout=900)
    if r.status_code >= 400:
        raise ErrorZernio(f"subida: HTTP {r.status_code}")
    return datos["publicUrl"]


def publicar(ruta, texto, cuenta):
    """Publica el video ya. Devuelve (id del post, estado)."""
    url = subir_video(ruta, cuenta)
    cuerpo = {
        "content": texto[:2200],
        "mediaItems": [{"type": "video", "url": url}],
        "platforms": [{"platform": "tiktok", "accountId": cuenta_id(cuenta)}],
        "tiktokSettings": {"privacy_level": "PUBLIC_TO_EVERYONE", "allow_comment": True,
                           "allow_duet": False, "allow_stitch": False,
                           "content_preview_confirmed": True, "express_consent_given": True},
        "publishNow": True,
    }
    r = requests.post(f"{BASE}/posts", headers=_cabeceras(cuenta), json=cuerpo, timeout=TIEMPO)
    post = _ok(r, "publicar").get("post", {})
    estados = [p.get("status") for p in post.get("platforms", []) if isinstance(p, dict)]
    estado = estados[0] if estados else post.get("status", "desconocido")
    if estado == "failed":
        errores = [p.get("error") or p.get("errorMessage") for p in post.get("platforms", []) if isinstance(p, dict)]
        raise ErrorZernio(f"TikTok rechazó el video: {str(errores[0] if errores else '')[:160]}")
    return post.get("_id", ""), estado


def puede_publicar(estado, cuenta, t=None):
    """Máximo 5 en 24 h, 2 h 30 min entre posts y solo en horario de audiencia (RD)."""
    t = time.time() if t is None else t
    datos = estado.setdefault("tiktok", {}).setdefault(cuenta["id"], {"publicaciones": []})
    datos["publicaciones"] = [x for x in datos["publicaciones"] if t - x < 86400]
    if t < datos.get("reintentar_desde", 0):
        return False
    if datos["publicaciones"] and t - max(datos["publicaciones"]) < ENTRE_POSTS:
        return False
    if datetime.fromtimestamp(t, ZoneInfo("America/Santo_Domingo")).hour not in HORAS:
        return False
    return len(datos["publicaciones"]) < MAX_POR_DIA


def usados(estado):
    """Clips ya publicados en alguna cuenta de TikTok (cada clip va a una sola cuenta)."""
    return estado.setdefault("tiktok_usados", [])


def candidatos(cola, estado, minimo=50):
    """Clips de la cola lo bastante largos para pasar de 1 minuto con el comentario del avatar."""
    hechos = set(usados(estado)) | set(estado.get("tiktok_cortos", []))
    return [c for c in cola if c.get("base_v7") and c.get("nombre") not in hechos
            and float(c.get("duracion_real") or 0) >= minimo]
