"""Bot clipper 24/7 de La Casa de Alofoke 3.

Cada turno de GitHub Actions intenta grabar el directo durante 4 horas, en fragmentos configurables.
Mientras graba, procesa cada pedazo terminado:
  transcribe -> la IA elige los momentos -> edita Reels 9:16 -> cola -> publica el mejor cuando toca.
Al final del turno, los pedazos que no alcanzó a procesar se le entregan al siguiente turno,
cuando GitHub inicia el siguiente turno. Pueden existir huecos entre turnos o por desconexiones."""
import glob
import hashlib
import uuid
import json
import os
import shutil
import subprocess
import time
import traceback
from datetime import datetime

from clipper import analisis, captura, cola, config, editar, elegir, publicar, reparto, aprendizaje, seguridad_comercial

TRABAJO = "trabajo"
SEG_DIR = os.path.join(TRABAJO, "segmentos")
COLA_DIR = os.path.join(TRABAJO, "cola")
SOLAPE_SEG = 90  # se repiten los últimos 90 s de la hora anterior para no partir momentos


def ahora():
    return datetime.now(config.ZONA)


def fecha_captura(original, fin, solape, ahora_ts):
    """Marca aproximada de captura, no del render; evita rejuvenecer pendientes."""
    import re
    m = re.fullmatch(r"seg_(\d+)_[a-f0-9]+_(\d+)\.ts", os.path.basename(original))
    if m:
        return min(ahora_ts, int(m[1]) + int(m[2])*config.SEGMENTO_SEG + max(0, fin-solape))
    m = re.match(r"seg_(\d+)_", os.path.basename(original))
    return min(ahora_ts, int(m[1])+max(0, fin-solape)) if m else ahora_ts


NOTA_IA = "Comentarista virtual creado con IA."


def descripcion(clip):
    texto = f"{clip['titulo']}\n\n{clip['descripcion']}\n\n{config.HASHTAGS}".strip()
    # Aviso de contenido con IA: al final de la descripción, después de los hashtags.
    return f"{texto}\n\n{NOTA_IA}" if config.AVATAR_ACTIVO else texto


def _ffmpeg(*args):
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *args], check=True)


def ajustar_palabras(clip, segmentos, duracion):
    """Extiende un límite dentro de una palabra, sin recortar el diálogo ni puntuar de nuevo."""
    inicio, fin = float(clip['inicio']), float(clip['fin'])
    palabras = [w for seg in segmentos for w in seg.get('palabras', [])]
    a = min([inicio] + [max(0.0, float(w['inicio'])-.08) for w in palabras if w['inicio'] < inicio < w['fin']])
    b = max([fin] + [min(duracion, float(w['fin'])+.08) for w in palabras if w['inicio'] < fin < w['fin']])
    if b-a <= config.CLIP_MAX_SEG:
        clip.update(inicio=a, fin=b)
    return clip


class Bot:
    def __init__(self):
        if config.MODO_PRUEBA:
            self.estado, self.cola = {}, []
        else:
            cola.preparar()
            self.estado, self.cola = cola.descargar(COLA_DIR)
        from clipper import gemini_claves
        gemini_claves.vincular_estado(self.estado)
        self.estado.pop("publicaciones", None)  # formato viejo (una sola página)
        self.producidos = 0
        self.sin_clips_seguidos = 0
        self.segundos_sin_clips = 0.0
        self.cola_previa = None  # últimos segundos del pedazo anterior
        self.fallos_segmentos = 0
        self.fallos_consecutivos = 0
        self.segmentos_ok = 0
        self.podar_cola()

    # ---------- producción ----------
    def _unir_con_previa(self, video):
        """Pega los últimos 90 s del pedazo anterior al inicio de este."""
        if not (self.cola_previa and os.path.exists(self.cola_previa)):
            return video, 0.0
        unido = os.path.join(TRABAJO, "unido_" + os.path.basename(video))  # fuera de SEG_DIR
        try:
            _ffmpeg("-i", f"concat:{self.cola_previa}|{video}", "-c", "copy",
                    "-fflags", "+genpts", unido)
            return unido, editar.duracion(self.cola_previa)
        except subprocess.CalledProcessError:
            return video, 0.0

    def _guardar_cola_previa(self, video):
        previa = os.path.join(TRABAJO, "previa.ts")
        try:
            _ffmpeg("-sseof", f"-{SOLAPE_SEG}", "-i", video, "-c", "copy", previa)
            self.cola_previa = previa
        except subprocess.CalledProcessError:
            self.cola_previa = None

    def _registrar_segmento(self, segundos, nuevos):
        if nuevos:
            self.sin_clips_seguidos = 0
            self.segundos_sin_clips = 0.0
            return
        self.sin_clips_seguidos += 1
        self.segundos_sin_clips += segundos
        print(f"[main] sin clips aptos: {self.sin_clips_seguidos} fragmentos, "
              f"{self.segundos_sin_clips / 60:.1f} min de contenido analizado")
        if self.sin_clips_seguidos >= 3:
            publicar.telegram(
                f"Bot Alofoke: {self.sin_clips_seguidos} fragmentos consecutivos "
                f"({self.segundos_sin_clips / 60:.1f} minutos de contenido analizado) "
                f"sin clips aptos de {config.PUNTAJE_MINIMO}/10 o mas. "
                "Revisa los motivos de descarte en Actions.",
                clave="sin_clips", cada_min=30)

    def procesar_segmento(self, original):
        dur_original = editar.duracion(original)
        if dur_original < 60:
            print("[main] fragmento demasiado corto; no analizado")
            return
        if config.FUENTE == "drive":  # cada grabación es independiente: sin solape
            video, solape = original, 0.0
        else:
            video, solape = self._unir_con_previa(original)
            self._guardar_cola_previa(original)
        dur = editar.duracion(video)
        wav = video.replace(".ts", ".wav")
        wav_voz = video.replace(".ts", "_voz.wav")
        try:
            captura.extraer_audio(video, wav, wav_voz)
            segmentos = analisis.transcribir(wav_voz)
            if not segmentos:
                print("[main] sin conversaciones transcritas")
                self._registrar_segmento(dur_original, 0)
                return
            z = analisis.energia_por_segundo(wav)
            try:
                elegir.PISTAS = aprendizaje.pistas(self.estado, config.FB_PAGINAS)
                if elegir.PISTAS:
                    print("[aprendizaje] pistas enviadas a la IA")
            except Exception as e:
                elegir.PISTAS = ""
                print("[aprendizaje] sin pistas:", type(e).__name__)
            elegidos = elegir.elegir(segmentos, z, analisis.picos(z), dur)
            from clipper import gancho_visual
            try:
                elegidos = gancho_visual.ampliar(video, segmentos, elegidos, dur)
            except Exception as e:
                print(f"[visual] recolección original conservada: {type(e).__name__}")
            # Un clip que termina dentro del solape ya lo vio la hora anterior.
            antes = len(elegidos)
            elegidos = [c for c in elegidos if c["fin"] > solape + 5]
            print(f"[main] descartados por solape previo: {antes-len(elegidos)}")
            ancho, alto = editar.tamano_video(video)
            sello = int(time.time())
            nuevos = 0
            for i, clip in enumerate(elegidos):
                if not clip.get("revision_manual") and clip["puntaje"] < config.PUNTAJE_MINIMO:
                    print(f"[main] descartado por puntaje: {clip['puntaje']}")
                    continue
                ajustar_palabras(clip, segmentos, dur)
                clip["transcripcion"] = seguridad_comercial.dialogo(clip, segmentos)
                motivo = seguridad_comercial.motivo(clip, clip.get("evidencia_visual", ""))
                if motivo:
                    print(f"[seguridad] candidato descartado: {motivo}")
                    continue
                nombre = f"clip-{sello}-{uuid.uuid4().hex[:10]}"
                clip.update({"nombre": nombre, "huella": reparto.huella(" ".join(
                    w["texto"] for seg in segmentos for w in seg.get("palabras", [])
                    if clip["inicio"] <= w["inicio"] < clip["fin"]))})
                if not clip.get("revision_manual") and any(reparto.duplicado(clip, c)
                        for c in self.cola + self.estado.get("historial_clips", [])):
                    print("[main] descartado por duplicado en cola o historial")
                    continue
                salida = os.path.join(TRABAJO, nombre + ".mp4")
                try:
                    clip["sin_gancho_superior"] = bool(config.AVATAR_ACTIVO)
                    editar.editar(video, clip, segmentos, salida, ancho, alto)
                    clip["base_v7"] = True
                    clip["duracion_real"] = editar.duracion(salida)
                    clip["formato"] = "vertical" if editar.tamano_video(salida) in ((1080, 1920), (1080, 1344)) else "cuadrado"
                    if clip["duracion_real"] < config.CLIP_MIN_SEG * 0.7:
                        raise RuntimeError("el clip salió demasiado corto")
                except Exception as e:
                    print(f"[main] no se pudo editar {nombre}: {e}")
                    continue
                if clip.get("revision_manual"):
                    if config.ENVIAR_TODOS_TELEGRAM or config.MODO_PRUEBA:
                        publicar.telegram("[REVISIÓN MANUAL] " + descripcion(clip), salida)
                    os.remove(salida)
                    continue
                with open(salida, "rb") as f:
                    clip["sha256"] = hashlib.file_digest(f, "sha256").hexdigest()
                clip.update({"nombre": nombre, "creado": fecha_captura(original, clip["fin"], solape, sello)})
                meta = os.path.join(TRABAJO, nombre + ".json")
                with open(meta, "w") as f:
                    json.dump(clip, f, ensure_ascii=False)
                try:
                    if not config.MODO_PRUEBA:
                        cola.subir(salida, meta)
                except RuntimeError as e:
                    print("[main] no se pudo guardar en la cola (queda solo en este turno):", e)
                clip["ruta"] = salida
                self.cola.append(clip)
                self.producidos += 1
                nuevos += 1
                if config.MODO_PRUEBA and config.ENVIAR_TODOS_TELEGRAM:
                    try:
                        with __import__('tempfile').TemporaryDirectory() as tmp:
                            final = os.path.join(tmp, 'preview.mp4')
                            self._componer(salida, clip, final, 0)
                            self._subtitular_final(final, clip)
                            publicar.telegram(f"[PRUEBA {clip['puntaje']}/10] {descripcion(clip)}", final)
                    except Exception as e:
                        print(f"[avatar] prueba fallida: {type(e).__name__}")
                elif config.ENVIAR_TODOS_TELEGRAM:
                    publicar.telegram(f"[{clip['puntaje']}/10] Candidato guardado: {clip['titulo']}. El avatar se añade al publicar.")
            self._registrar_segmento(dur_original, nuevos)
            self.podar_cola()
        finally:
            for f in (wav, wav_voz, video if video != original else None):
                if f and os.path.exists(f):
                    os.remove(f)

    def podar_cola(self):
        """Bota lo viejo y deja solo los MAX_COLA mejores."""
        limite = time.time() - config.MAX_EDAD_HORAS * 3600
        historial = self.estado.get("historial_clips", [])
        vivos = [c for c in self.cola if c["creado"] >= limite
                 and c["puntaje"] >= config.PUNTAJE_MINIMO and not c.get("revision_manual")
                 and not any(reparto.duplicado(c, h) for h in historial)]
        vivos.sort(key=lambda c: (-c["puntaje"], -c["creado"]))
        quedan, sobran = vivos[: config.MAX_COLA], vivos[config.MAX_COLA:]
        sobran += [c for c in self.cola if c not in vivos]
        for c in sobran:
            if not config.MODO_PRUEBA:
                cola.borrar(c["nombre"] + ".mp4", c["nombre"] + ".json")
            if c.get("ruta") and os.path.exists(c["ruta"]):
                os.remove(c["ruta"])
        self.cola = quedan

    # ---------- publicación ----------
    def _pagina(self, pid):
        return self.estado.setdefault("paginas", {}).setdefault(pid, {"publicaciones": []})

    def puede_publicar(self, pagina):
        """Máximo MAX_POR_DIA en 24 h y un clip por ventana local."""
        t = time.time()
        p = self._pagina(pagina["id"])
        p["publicaciones"] = [x for x in p["publicaciones"] if t - x < 86400]
        if t < p.get("reintentar_desde", 0):
            return False
        indice = next((i for i, pg in enumerate(config.FB_PAGINAS) if pg["id"] == pagina["id"]), -1)
        slot = reparto.turno(ahora(), indice, len(config.FB_PAGINAS))
        if not slot or p.get("ultimo_turno") == slot:
            return False
        if len(p["publicaciones"]) >= config.MAX_POR_DIA:
            return False
        return reparto.intervalo_permitido(self.estado, pagina["id"], t, config.MIN_ENTRE_POSTS)

    def total_24h(self):
        return sum(len(self._pagina(pg["id"])["publicaciones"]) for pg in config.FB_PAGINAS)

    def _guardar_estado(self):
        if config.MODO_PRUEBA:
            return
        try:
            cola.guardar_estado(self.estado, COLA_DIR)
        except Exception as e:
            print("[main] no se pudo guardar el estado (se reintenta luego):", e)

    def _componer(self, ruta, clip, salida, indice):
        if not config.AVATAR_ACTIVO:
            shutil.copyfile(ruta, salida)
            return
        from clipper import avatar, gancho_visual
        try:
            adelanto = gancho_visual.proponer(ruta, clip)
        except avatar.ContenidoNoApto:
            raise
        except Exception as e:
            print('[avatar] adelanto no disponible:', type(e).__name__)
            adelanto = None
        opciones = {"adelanto": adelanto} if adelanto else {}
        try:
            g = avatar.guion(clip, video=ruta, indice=indice)
        except avatar.ContenidoNoApto:
            raise
        except Exception as e:
            print(f"[avatar] guion no disponible; silencio: {type(e).__name__}")
            g = None
        comentario = ' '.join(str((g or {}).get(k,'') or '') for k in ('intro','opinion')).strip()
        if comentario and (seguridad_comercial.motivo({}, comentario) or
                (clip.get('transcripcion') and seguridad_comercial.revisar(clip, comentario) is not True)):
            print('[seguridad] comentario omitido: riesgo o revisión no disponible')
            g = dict(g, intro='', opinion='')
        try:
            avatar.combinar(ruta, g, salida, indice, titulo=clip['titulo'], **opciones)
        except Exception as e:
            print(f"[avatar] render de voz fallido; intento silencioso: {type(e).__name__}")
            avatar.combinar(ruta, None, salida, indice, titulo=clip['titulo'])

    def _subtitular_final(self, final, clip):
        if not config.AVATAR_ACTIVO:
            return
        from clipper import subtitulos_centrales
        temporal = str(final) + '.sub.mp4'
        try:
            subtitulos_centrales.aplicar(final, clip, temporal)
            os.replace(temporal, final)
        finally:
            if os.path.exists(temporal):
                os.remove(temporal)

    def intentar_tiktok(self):
        """TikTok por Zernio: solo clips de más de 1 minuto, 5 al día por cuenta, cada clip a una sola cuenta."""
        from clipper import tiktok, avatar
        if not tiktok.activo():
            return
        for i, cuenta in enumerate(tiktok.CUENTAS):
            if not tiktok.puede_publicar(self.estado, cuenta):
                continue
            self.podar_cola()
            lista = sorted(tiktok.candidatos(self.cola, self.estado), key=lambda c: (-c["puntaje"], -c["creado"]))
            for clip in lista[:3]:
                if seguridad_comercial.motivo(clip, descripcion(clip)) or seguridad_comercial.revisar(clip, descripcion(clip)) is not True:
                    print(f"[tiktok] sin verificación editorial: {clip['nombre']}")
                    continue
                ruta = clip.get("ruta") if clip.get("ruta") and os.path.exists(clip["ruta"]) else \
                    cola.bajar_video(clip["nombre"] + ".mp4", COLA_DIR)
                if not ruta:
                    continue
                final = os.path.join(TRABAJO, clip["nombre"] + f"-tiktok-{i}.mp4")
                try:
                    self._componer(ruta, clip, final, config.avatar_de(cuenta, i))
                    self._subtitular_final(final, clip)
                except avatar.ContenidoNoApto:
                    print("[tiktok] candidato rechazado por seguridad")
                    tiktok.usados(self.estado).append(clip["nombre"])
                    continue
                except Exception as e:
                    print(f"[tiktok] no se pudo componer: {type(e).__name__}")
                    continue
                duracion = editar.duracion(final)
                if duracion < tiktok.DURACION_MIN:
                    print(f"[tiktok] {clip['nombre']} dura {duracion:.1f}s; TikTok necesita más de 1 minuto")
                    self.estado.setdefault("tiktok_cortos", []).append(clip["nombre"])
                    self.estado["tiktok_cortos"] = self.estado["tiktok_cortos"][-300:]
                    os.remove(final)
                    continue
                datos = self.estado["tiktok"][cuenta["id"]]
                usados = tiktok.usados(self.estado)
                # Reserva antes de enviar: si el resultado es dudoso, no se duplica.
                datos["publicaciones"].append(time.time())
                usados.append(clip["nombre"])
                del usados[:-500]
                self._guardar_estado()
                try:
                    import tempfile
                    with tempfile.TemporaryDirectory() as tmp:
                        marcado = os.path.join(tmp, "tiktok.mp4")
                        editar.marcar_pagina(final, marcado, cuenta["nombre"])
                        post_id, estado_tt = tiktok.publicar(marcado, descripcion(clip), cuenta)
                except tiktok.ErrorZernio as e:
                    # Zernio respondió con un error claro: no se publicó, se libera la reserva.
                    datos["publicaciones"].pop()
                    usados.remove(clip["nombre"])
                    datos["reintentar_desde"] = time.time() + 30 * 60
                    self._guardar_estado()
                    print(f"[tiktok] error en {cuenta['nombre']}: {e}")
                    publicar.telegram(f"Bot Alofoke: error al subir a TikTok ({cuenta['nombre']}): {e}",
                                      clave=f"tiktok_{cuenta['id']}", cada_min=60)
                    break
                except Exception as e:
                    datos["reintentar_desde"] = time.time() + 30 * 60
                    self._guardar_estado()
                    print(f"[tiktok] fallo de red en {cuenta['nombre']}: {type(e).__name__}")
                    break
                n = len(datos["publicaciones"])
                aviso = (f"TikTok ({estado_tt}) en {cuenta['nombre']} ({n}/{tiktok.MAX_POR_DIA} en 24 h, "
                         f"{duracion:.0f}s, puntaje {clip['puntaje']}): {clip['titulo']} [{post_id}]")
                print("[main]", aviso)
                publicar.telegram(aviso, final)
                if os.path.exists(final):
                    os.remove(final)
                break

    def intentar_publicar(self):
        if config.MODO_PRUEBA or not config.ACTIVAR_PUBLICACION:
            return
        try:
            self.intentar_tiktok()
        except Exception as e:
            print(f"[tiktok] error inesperado (Facebook sigue): {type(e).__name__}: {e}")
        # Recorre las páginas: a cada una le toca el mejor clip que quede (nunca el mismo).
        for pagina in config.FB_PAGINAS:
            if not self.cola or not self.puede_publicar(pagina):
                continue
            self.podar_cola()
            if not self.cola:
                return
            ajustes, _ = aprendizaje.perfil(self.estado, pagina["id"])
            self.cola.sort(key=aprendizaje.clave_cola(ajustes))
            compatibles = [c for c in self.cola if c.get("base_v7") and c.get("sin_gancho_superior") == bool(config.AVATAR_ACTIVO)
                           and not c.get("solo_tiktok") and float(c.get("duracion_real") or 0) <= 75]
            if not compatibles:
                print("[main] cola anterior conservada; esperando candidatos compatibles")
                continue
            for c in list(compatibles):
                motivo = seguridad_comercial.motivo(c, descripcion(c))
                if motivo:
                    print(f"[seguridad] descartado de reserva: {motivo}")
                    self.cola.remove(c)
                    cola.borrar(c["nombre"] + ".mp4", c["nombre"] + ".json")
                    compatibles.remove(c)
            if not compatibles:
                continue
            from clipper import evaluacion
            clip = None
            # Si un candidato no se puede verificar, prueba el siguiente en vez de perder el turno.
            for _ in range(4):
                if not compatibles:
                    break
                candidato, nota_final = evaluacion.seleccionar(compatibles, self.estado.get("historial_clips", []), ajustes)
                veredicto = seguridad_comercial.revisar(candidato, descripcion(candidato))
                if veredicto is True:
                    clip = candidato
                    break
                compatibles.remove(candidato)
                if veredicto is False:
                    print('[seguridad] candidato rechazado por revisión editorial')
                    self.cola.remove(candidato)
                    cola.borrar(candidato["nombre"] + ".mp4", candidato["nombre"] + ".json")
                    continue
                candidato["sin_verificar"] = candidato.get("sin_verificar", 0) + 1
                if not str(candidato.get("transcripcion", "")).strip():
                    # Sin diálogo guardado no se puede verificar; no descartar por fallos de proveedores.
                    print('[seguridad] candidato sin verificar descartado:', candidato["nombre"])
                    self.cola.remove(candidato)
                    cola.borrar(candidato["nombre"] + ".mp4", candidato["nombre"] + ".json")
                else:
                    print('[seguridad] revisión no disponible; pruebo el siguiente candidato')
            if clip is None:
                publicar.telegram('Bot Alofoke: revisión pendiente. '+seguridad_comercial.diagnostico(), clave='seguridad_pendiente', cada_min=120)
                continue
            if nota_final is not None:
                print(f"[evaluacion] ganador: {nota_final}/100 {clip['titulo']}")
            ruta = clip.get("ruta") if clip.get("ruta") and os.path.exists(clip["ruta"]) else \
                cola.bajar_video(clip["nombre"] + ".mp4", COLA_DIR)
            if not ruta:
                self.cola.remove(clip)
                continue
            try:
                if editar.tamano_video(ruta) not in ((1080, 1080), (1080, 1920), (1080, 1344)) or editar.duracion(ruta) < config.CLIP_MIN_SEG * 0.7 or editar._congelamiento_inicial(ruta):
                    raise RuntimeError("inicio congelado o clip corto en cola")
            except Exception as e:
                print(f"[main] descarto clip de cola no validado: {clip['nombre']}: {e}")
                self.cola.remove(clip)
                cola.borrar(clip["nombre"] + ".mp4", clip["nombre"] + ".json")
                if os.path.exists(ruta):
                    os.remove(ruta)
                continue
            datos = self._pagina(pagina["id"])
            nombre = pagina["nombre"]
            try:
                if config.MODO_PRUEBA:
                    print("[main] prueba: no se publica ni consume el turno")
                    return
                # El avatar se procesa solo tras elegir un clip; si falla, queda en cola.
                from clipper import avatar
                indice = next(i for i, pg in enumerate(config.FB_PAGINAS) if pg["id"] == pagina["id"])
                final = os.path.join(TRABAJO, clip["nombre"] + f"-final-{indice}.mp4")
                try:
                    etapa = "composición del avatar"
                    self._componer(ruta, clip, final, config.avatar_de(pagina, indice))
                    etapa = "subtítulos y revisión del audio final"
                    self._subtitular_final(final, clip)
                except avatar.ContenidoNoApto:
                    print("[avatar] candidato rechazado por seguridad")
                    self.cola.remove(clip)
                    cola.borrar(clip["nombre"] + ".mp4", clip["nombre"] + ".json")
                    continue
                except Exception as e:
                    print(f"[avatar] no se pudo componer; candidato conservado: {type(e).__name__}")
                    publicar.telegram(f"Bot Alofoke: fallo en {etapa} ({type(e).__name__}); clip conservado en cola. " + (seguridad_comercial.diagnostico() if etapa.startswith("subtítulos") else "Revisar Actions."), clave="render_avatar", cada_min=120)
                    continue
                if editar.duracion(final) > 89.5:
                    print(f"[main] {clip['nombre']} pasa de 90 s: Facebook no lo acepta; queda para TikTok")
                    clip["solo_tiktok"] = True
                    os.remove(final)
                    continue
                # Reserva persistente antes de enviar: ante un resultado ambiguo no duplicar.
                indice = next(i for i, pg in enumerate(config.FB_PAGINAS) if pg["id"] == pagina["id"])
                slot = reparto.turno(ahora(), indice, len(config.FB_PAGINAS))
                if not slot or not self.puede_publicar(pagina):
                    continue
                historial = self.estado.setdefault("historial_clips", [])
                reserva = {k: clip[k] for k in ("nombre", "huella", "sha256") if k in clip}
                reserva.update({"pagina": pagina["id"], "fecha": time.time()})
                aprendizaje.registrar(self.estado, reserva, clip)
                historial.append(reserva)
                datos["ultimo_turno"] = slot
                datos["publicaciones"].append(time.time())
                try:
                    cola.guardar_estado(self.estado, COLA_DIR)
                except Exception:
                    historial.pop()
                    datos["publicaciones"].pop()
                    datos.pop("ultimo_turno", None)
                    print("[main] sin persistencia de reserva; no publico")
                    return
                import tempfile
                with tempfile.TemporaryDirectory() as tmp_marca:
                    marcado = os.path.join(tmp_marca, "reel.mp4")
                    editar.marcar_pagina(final, marcado, nombre)
                    vid = publicar.reel(marcado, descripcion(clip), pagina["id"], pagina["token"])
                reserva["video_id"] = vid
                self._guardar_estado()
                estado_fb = publicar.estado_reel(vid, pagina["token"])
                reserva["estado_fb"] = estado_fb
            except publicar.ErrorFacebook as e:
                print(f"[main] error al publicar en {nombre}:", e)
                if e.token_malo:
                    datos["reintentar_desde"] = time.time() + 6 * 3600
                    publicar.telegram(f"Bot Alofoke: el token de {nombre} venció o perdió permisos. "
                                      f"Pausé esa página 6 horas. Saca un token nuevo y cámbialo en "
                                      f"el secreto FB_PAGINAS. Detalle: {e.mensaje}",
                                      clave=f"token_{pagina['id']}", cada_min=360)
                elif e.limite:
                    datos["reintentar_desde"] = time.time() + 2 * 3600
                    publicar.telegram(f"Bot Alofoke: Facebook frenó a {nombre} por límite. "
                                      f"Pauso 2 horas. Detalle: {e.mensaje}",
                                      clave=f"limite_{pagina['id']}", cada_min=120)
                else:
                    datos["reintentar_desde"] = time.time() + 15 * 60
                    publicar.telegram(f"Bot Alofoke: error al publicar en {nombre}: {e}",
                                      clave=f"error_{pagina['id']}", cada_min=60)
                self._guardar_estado()
                continue
            except Exception as e:  # red caída, etc.
                print(f"[main] fallo de red publicando en {nombre}:", e)
                datos["reintentar_desde"] = time.time() + 10 * 60
                self._guardar_estado()
                continue

            self.cola.remove(clip)
            cola.borrar(clip["nombre"] + ".mp4", clip["nombre"] + ".json")
            self._guardar_estado()
            n = len(datos["publicaciones"])
            if estado_fb == "error":
                publicar.telegram(f"Bot Alofoke: Facebook rechazó el Reel '{clip['titulo']}' en {nombre} "
                                  f"al procesarlo (video {vid}). Sigo con el siguiente.",
                                  clave=f"rechazo_{pagina['id']}", cada_min=30)
            aviso = (f"Facebook ({estado_fb}) en {nombre} ({n}/{config.MAX_POR_DIA} en 24 h, "
                     f"puntaje {clip['puntaje']}): {clip['titulo']} [{vid}]")
            if nota_final is not None:
                aviso += f" | Evaluación final: {nota_final}/100"
            print("[main]", aviso)
            publicar.telegram(aviso, final)
            if os.path.exists(final):
                os.remove(final)
            if os.path.exists(ruta):
                os.remove(ruta)

    # ---------- ciclo ----------
    def correr(self):
        inicio = time.time()
        fin = inicio + config.DURACION_TRABAJO
        os.makedirs(SEG_DIR, exist_ok=True)
        if not config.FB_PAGINAS and not config.MODO_PRUEBA:
            publicar.telegram("Bot Alofoke: no hay páginas configuradas (revisa el secreto FB_PAGINAS). "
                              "Sigo grabando y guardando clips en la cola.", clave="sin_paginas")

        try:
            analisis.preparar_modelo()
        except Exception as e:
            publicar.telegram(f"Bot Alofoke: Whisper no pudo inicializarse ({type(e).__name__}); turno cancelado.")
            raise
        recibidos = [] if config.MODO_PRUEBA else cola.recibir_pendientes(SEG_DIR)
        if recibidos:
            print(f"[main] recibí {len(recibidos)} pedazos del turno anterior")

        if config.FUENTE == "drive":
            from clipper.fuente_drive import FuenteDrive
            vistos = self.estado.setdefault("drive_vistos", [])
            grabador = FuenteDrive(SEG_DIR, fin, vistos,
                                   avisar=lambda t: publicar.telegram(t, clave="drive", cada_min=60))
            print("[main] fuente: carpeta de Google Drive")
        else:
            grabador = captura.GrabadorContinuo(
                SEG_DIR, fin, avisar=lambda t: publicar.telegram(t, clave="directo_caido", cada_min=60))
            print("[main] fuente: directo de YouTube")
        grabador.iniciar()
        dia_plan = None
        completos = getattr(grabador, "archivos_completos", False)
        hechos = set()
        tiempo_proceso = 0.0  # cuánto tardó el último pedazo
        while True:
            try:
                fecha_local = ahora()
                if fecha_local.date() != dia_plan:
                    dia_plan = fecha_local.date()
                    for i, pg in enumerate(config.FB_PAGINAS):
                        horas = ", ".join(f"{h:02d}:{m:02d}" for h, m in reparto.horarios_dia(fecha_local, i, len(config.FB_PAGINAS)))
                        print(f"[horarios] {dia_plan} RD | {pg['nombre']}: {horas}")
                # Revisar la ventana antes de empezar un análisis potencialmente largo.
                self.intentar_publicar()
                archivos = sorted(glob.glob(os.path.join(SEG_DIR, "seg_*.ts")))
                grabando = grabador.vivo()
                # El último pedazo se sigue grabando; solo se procesan los cerrados.
                listos = [a for a in (archivos[:-1] if grabando and not completos else archivos)
                          if a not in hechos]

                if not grabando:
                    # Se acabó el turno: lo que falte, al siguiente turno.
                    if listos and not config.MODO_PRUEBA:
                        entregados = cola.entregar_pendientes(listos)
                        print(f"[main] entregué {len(entregados)} pedazos al siguiente turno")
                    break

                if len(listos) > 3:
                    print(f"[main] atraso: {len(listos)} fragmentos; se conservan para procesar o relevar")

                # Solo empieza un pedazo si le da tiempo de terminarlo antes del cierre.
                if listos and time.time() + tiempo_proceso * 1.15 < fin:
                    a = listos[0]
                    print("[main] procesando", os.path.basename(a))
                    t0 = time.time()
                    try:
                        self.procesar_segmento(a)
                        self.segmentos_ok += 1
                        self.fallos_consecutivos = 0
                    except Exception as e:
                        self.fallos_segmentos += 1
                        self.fallos_consecutivos += 1
                        print("[main] falló el pedazo:", e)
                        traceback.print_exc()
                    tiempo_proceso = time.time() - t0
                    print(f"[main] pedazo listo en {tiempo_proceso / 60:.1f} min")
                    hechos.add(a)
                    if os.path.exists(a):
                        os.remove(a)
                    self._guardar_estado()
                else:
                    time.sleep(20)

                if self.fallos_consecutivos >= 3:
                    publicar.telegram("Bot Alofoke: tres errores consecutivos de procesamiento. Turno detenido; consulta Actions.")
                    break
                self.intentar_publicar()
                if not config.MODO_PRUEBA and aprendizaje.actualizar(self.estado, config.FB_PAGINAS):
                    self._guardar_estado()
            except Exception as e:  # nada debe tumbar el turno
                print("[main] error inesperado:", e)
                traceback.print_exc()
                publicar.telegram(f"Bot Alofoke: error inesperado (sigo trabajando): {str(e)[:300]}",
                                  clave="inesperado", cada_min=60)
                time.sleep(30)

        for pagina in config.FB_PAGINAS:
            self.puede_publicar(pagina)  # limpia publicaciones de más de 24 h
        self._guardar_estado()
        resumen = (f"Turno terminado: {self.producidos} clips nuevos, {len(self.cola)} en cola, "
                   f"{self.total_24h()} publicados en 24 h entre {len(config.FB_PAGINAS)} páginas.")
        resumen += f" Segmentos sin excepción: {self.segmentos_ok}; fallidos: {self.fallos_segmentos}."
        print("[main]", resumen)
        publicar.telegram("Bot Alofoke: " + resumen + "\n" + aprendizaje.resumen(self.estado, config.FB_PAGINAS))
        if self.fallos_consecutivos >= 3 or (self.fallos_segmentos and not self.segmentos_ok):
            raise RuntimeError("Todos los segmentos procesados fallaron")


if __name__ == "__main__":
    os.makedirs(TRABAJO, exist_ok=True)
    try:
        Bot().correr()
    finally:
        shutil.rmtree(TRABAJO, ignore_errors=True)
