"""Sube Reels a la página de Facebook y avisa por Telegram."""
import os

import requests

from . import config


def _graph(ruta):
    return f"https://graph.facebook.com/{config.GRAPH_VERSION}/{ruta}"


class ErrorFacebook(RuntimeError):
    def __init__(self, paso, datos):
        err = datos.get("error", {}) if isinstance(datos, dict) else {}
        self.codigo = err.get("code")
        self.tipo = err.get("type", "")
        self.mensaje = err.get("message", str(datos))[:300]
        super().__init__(f"Facebook falló en {paso}: [{self.codigo}] {self.mensaje}")

    @property
    def token_malo(self):
        """Token vencido, revocado o sin permisos."""
        return self.codigo in (190, 102, 10, 200) or self.tipo == "OAuthException"

    @property
    def limite(self):
        return self.codigo in (4, 17, 32, 613, 368) or "limit" in self.mensaje.lower()


def _ok(r, paso):
    try:
        datos = r.json()
    except ValueError:
        datos = {"texto": r.text[:300]}
    if r.status_code >= 400 or "error" in datos:
        raise ErrorFacebook(paso, datos)
    return datos


def reel(ruta_video, descripcion, pagina, token):
    """Publica un Reel en la página indicada. Devuelve el id del video."""
    inicio = _ok(requests.post(_graph(f"{pagina}/video_reels"),
                               data={"upload_phase": "start", "access_token": token}, timeout=60),
                 "inicio")
    video_id, upload_url = inicio["video_id"], inicio["upload_url"]

    tam = os.path.getsize(ruta_video)
    with open(ruta_video, "rb") as f:
        _ok(requests.post(upload_url, data=f, timeout=600,
                          headers={"Authorization": f"OAuth {token}",
                                   "offset": "0", "file_size": str(tam)}), "subida")

    _ok(requests.post(_graph(f"{pagina}/video_reels"), timeout=60, data={
        "upload_phase": "finish", "video_id": video_id, "video_state": "PUBLISHED",
        "description": descripcion, "access_token": token}), "publicación")
    print(f"[publicar] Reel enviado: {video_id}")
    return video_id


def estado_reel(video_id, token, intentos=6, espera=30):
    """Espera a que Facebook procese el Reel. Devuelve 'ready', 'error' o 'processing'."""
    import time
    ultimo = "processing"
    for _ in range(intentos):
        time.sleep(espera)
        try:
            r = requests.get(_graph(video_id), timeout=30,
                             params={"fields": "status", "access_token": token}).json()
        except (requests.RequestException, ValueError):
            continue
        st = r.get("status", {})
        ultimo = st.get("video_status", ultimo)
        if ultimo in ("ready", "error"):
            break
        if st.get("publishing_phase", {}).get("status") == "complete":
            return "ready"
    return ultimo


_ultimos_avisos = {}


def telegram(texto, video=None, clave=None, cada_min=60):
    """Notificación informativa; devuelve True si Telegram confirmó el envío."""
    import time
    import tempfile
    import subprocess
    if not (config.TELEGRAM_TOKEN and config.TELEGRAM_CHAT_ID):
        print("[telegram] faltan credenciales")
        return False
    if clave and time.time() - _ultimos_avisos.get(clave, 0) < cada_min * 60:
        return False
    base = f"https://api.telegram.org/bot{config.TELEGRAM_TOKEN}"
    with tempfile.TemporaryDirectory(prefix="telegram-") as tmp:
        if video:
            if not os.path.isfile(video):
                print("[telegram] video no encontrado")
                return False
            if os.path.getsize(video) >= 49_000_000:
                try:
                    dur = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(video)], text=True).strip())
                    kbps = max(64, min(3500, int(43_000_000 * 8 / max(dur, 1) / 1000) - 96))
                    copia = os.path.join(tmp, "telegram.mp4")
                    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(video), "-vf", "scale=-2:720", "-c:v", "libx264", "-preset", "veryfast", "-b:v", f"{kbps}k", "-maxrate", f"{kbps}k", "-bufsize", f"{kbps*2}k", "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", copia], check=True, timeout=300)
                    if os.path.getsize(copia) >= 49_000_000:
                        raise ValueError("copia demasiado grande")
                    video = copia
                except (OSError, ValueError, subprocess.SubprocessError):
                    print("[telegram] no se pudo preparar copia ligera")
                    return False
        for _ in range(3):
            try:
                if video:
                    with open(video, "rb") as f:
                        r = requests.post(f"{base}/sendVideo", timeout=300, files={"video": f}, data={"chat_id": config.TELEGRAM_CHAT_ID, "caption": texto[:1000], "supports_streaming": "true"})
                else:
                    r = requests.post(f"{base}/sendMessage", timeout=60, data={"chat_id": config.TELEGRAM_CHAT_ID, "text": texto[:4000]})
                if r.status_code == 429:
                    time.sleep(min(120, int(r.json().get("parameters", {}).get("retry_after", 5)) + 1))
                    continue
                if r.ok and r.json().get("ok") is True:
                    if clave: _ultimos_avisos[clave] = time.time()
                    return True
                print(f"[telegram] HTTP {r.status_code}; envío no confirmado")
                if 400 <= r.status_code < 500: return False
            except (requests.RequestException, ValueError, OSError) as e:
                print("[telegram] fallo:", type(e).__name__)
            time.sleep(5)
    return False
