"""Encuadre por hablante: corte seco entre 2 personas y paneo suave en conversaciones de grupo.

Solo corta cuando hace falta: si en el plano hay una sola persona, o todas caben
juntas, deja un plano fijo sin cortes. Nunca hace paneos ni sigue movimiento
(eso era lo que terminaba enfocando piernas). Recorta a la altura completa de la
fuente para no ampliar de más y que la imagen no se vea borrosa.
Detección facial local: no identifica a nadie.
"""
try:
    import cv2
except Exception:
    cv2 = None
import os
import subprocess
import numpy as np

PASO = 0.2          # segundos entre muestras de análisis
MIN_PLANO = 1.6     # duración mínima de un plano antes de cortar
VENTANA = 0.8       # habla clara necesaria para cambiar a otra persona
GRUPO = 3           # desde 3 personas en el plano: paneo suave en vez de corte
DUR_PANEO = 0.7     # segundos que dura el paneo hacia quien habla
ANTICIPO = 0.35     # el paneo empieza antes de que hable, para llegar a tiempo
ANCHO_ANALISIS = 560


def _cascadas():
    base = os.environ.get('CASCADAS_DIR') or cv2.data.haarcascades
    frontal = cv2.CascadeClassifier(os.path.join(base, 'haarcascade_frontalface_default.xml'))
    perfil = cv2.CascadeClassifier(os.path.join(base, 'haarcascade_profileface.xml'))
    if frontal.empty():
        raise RuntimeError('detector facial no disponible')
    return frontal, (None if perfil.empty() else perfil)


def _caras(gris, frontal, perfil):
    """Caras de frente y de perfil (ambos lados), sin duplicados."""
    h, w = gris.shape
    eq = cv2.equalizeHist(gris)
    m = max(24, h // 18)
    todas = [tuple(map(float, r)) for r in frontal.detectMultiScale(eq, 1.1, 6, minSize=(m, m))]
    if perfil is not None:
        todas += [tuple(map(float, r)) for r in perfil.detectMultiScale(eq, 1.1, 6, minSize=(m, m))]
        for x, y, a, b in perfil.detectMultiScale(cv2.flip(eq, 1), 1.1, 6, minSize=(m, m)):
            todas.append((float(w - x - a), float(y), float(a), float(b)))
    unicas = []
    for c in sorted(todas, key=lambda r: -r[2] * r[3]):
        cx, cy = c[0] + c[2] / 2, c[1] + c[3] / 2
        if all(abs(cx - (r[0] + r[2] / 2)) > r[2] * .6 or abs(cy - (r[1] + r[3] / 2)) > r[3] * .6 for r in unicas):
            unicas.append(c)
    return unicas


def _boca(caja, gris, previo, global_dif):
    """Movimiento en la zona de la boca, descontando el movimiento general del cuadro."""
    x, y, a, b = caja
    h, w = gris.shape
    x1, x2 = int(max(0, x + a * .15)), int(min(w, x + a * .85))
    y1, y2 = int(max(0, y + b * .55)), int(min(h, y + b * 1.05))
    if x2 - x1 < 4 or y2 - y1 < 4:
        return 0.0
    zona = cv2.absdiff(gris[y1:y2, x1:x2], previo[y1:y2, x1:x2])
    return max(0.0, float(np.mean(zona)) - global_dif)


def _voz(origen, total, fps):
    """Por muestra: True si hay voz (sin audio se asume que sí)."""
    try:
        crudo = subprocess.run(['ffmpeg', '-nostdin', '-loglevel', 'error', '-i', origen, '-vn', '-ac', '1',
                                '-ar', '8000', '-f', 's16le', '-'], capture_output=True, timeout=120).stdout
        audio = np.frombuffer(crudo, dtype=np.int16).astype(np.float32)
    except Exception:
        audio = np.zeros(0)
    if audio.size < 8000:
        return None
    paso = int(8000 * PASO)
    rms = np.array([np.sqrt(np.mean(audio[i:i + paso] ** 2) + 1e-9) for i in range(0, audio.size - paso + 1, paso)])
    voz = rms > max(np.percentile(rms, 10) * 1.5, 120.0)
    # Audio plano (música o tono constante): no sirve para saber si hay voz.
    return voz if voz.mean() >= .15 else None


def _analizar(origen, frontal, perfil):
    cap = cv2.VideoCapture(origen)
    if not cap.isOpened():
        raise RuntimeError('no se pudo abrir el video')
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    salto = max(1, round(fps * PASO))
    muestras, cortes = [], [0]
    previos, chico_ant, n, W, H, ultimas = [], None, 0, 0, 0, []
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            H, W = frame.shape[:2]
            escala = min(1.0, ANCHO_ANALISIS / W)
            gris = cv2.cvtColor(cv2.resize(frame, (round(W * escala), round(H * escala))), cv2.COLOR_BGR2GRAY)
            chico = cv2.resize(gris, (160, max(2, round(160 * H / W))))
            if chico_ant is not None:
                dif = float(np.mean(cv2.absdiff(chico, chico_ant)))
                h1 = cv2.calcHist([chico], [0], None, [32], [0, 256])
                h2 = cv2.calcHist([chico_ant], [0], None, [32], [0, 256])
                if dif > 30 and cv2.compareHist(h1, h2, cv2.HISTCMP_CORREL) < .7 and n - cortes[-1] > fps * .4:
                    cortes.append(n)
                    previos, ultimas = [], []
            chico_ant = chico
            if n % salto == 0:
                # Caras cada 2 muestras (lo más costoso); la boca se mide en todas.
                if len(muestras) % 2 == 0 or not ultimas:
                    ultimas = _caras(gris, frontal, perfil)
                caras = ultimas
                actividad = []
                if len(previos) >= 2:
                    previo = previos[0]
                    global_dif = float(np.median(cv2.absdiff(gris, previo)))
                    actividad = [_boca(c, gris, previo, global_dif) for c in caras]
                muestras.append({'n': n, 'caras': [tuple(v / escala for v in c) for c in caras],
                                 'actividad': actividad or [0.0] * len(caras)})
            previos = (previos + [gris])[-3:]
            n += 1
    finally:
        cap.release()
    return muestras, cortes, n, W, H, fps


def _personas(muestras, W):
    """Agrupa las caras de un plano por posición; descarta detecciones sueltas (falsos positivos)."""
    grupos = []
    for i, m in enumerate(muestras):
        for j, (x, y, a, b) in enumerate(m['caras']):
            cx = x + a / 2
            g = next((g for g in grupos if abs(g['cx'] - cx) < max(W * .07, a * .8)), None)
            if g is None:
                g = {'cx': cx, 'cajas': [], 'act': {}}
                grupos.append(g)
            g['cajas'].append((x, y, a, b))
            g['act'][i] = max(g['act'].get(i, 0.0), m['actividad'][j])
            g['cx'] = float(np.median([c[0] + c[2] / 2 for c in g['cajas']]))
    minimo = max(2, .25 * len(muestras))
    personas = [g for g in grupos if len(g['cajas']) >= minimo]
    for g in personas:
        g['izq'] = float(np.median([c[0] for c in g['cajas']]))
        g['der'] = float(np.median([c[0] + c[2] for c in g['cajas']]))
    return sorted(personas, key=lambda g: g['cx'])


def _hablante(personas, idx, voz, fps, inicio):
    """Lista de (cuadro, persona): corta solo cuando otra persona habla con claridad."""
    k = max(1, round(VENTANA / PASO))
    act = np.array([[p['act'].get(j, 0.0) for j in range(len(idx))] for p in personas])
    if act.shape[1] == 0:
        return [(inicio, int(np.argmax([len(p['cajas']) for p in personas])))]
    suave = np.array([np.convolve(f, np.ones(k) / k, mode='same') for f in act])
    umbral = max(.15, .35 * float(np.percentile(suave, 90)))
    dominante = []
    for t in range(suave.shape[1]):
        orden = np.argsort(-suave[:, t])
        top, seg = suave[orden[0], t], (suave[orden[1], t] if len(orden) > 1 else 0.0)
        hay_voz = voz is None or bool(voz[min(len(voz) - 1, int(idx[t] / fps / PASO))])
        dominante.append(int(orden[0]) if hay_voz and top > umbral and top >= 1.35 * seg else None)
    actual = next((d for d in dominante if d is not None), int(np.argmax(act.sum(axis=1))))
    planos, ultimo = [(inicio, actual)], inicio
    t = 0
    while t < len(dominante):
        d = dominante[t]
        if d is not None and d != actual:
            fin = t
            while fin < len(dominante) and dominante[fin] == d:
                fin += 1
            if fin - t >= k:
                cuadro = max(idx[t], ultimo + int(MIN_PLANO * fps))
                if cuadro < idx[min(fin, len(idx) - 1)]:
                    planos.append((cuadro, d))
                    actual, ultimo = d, cuadro
            t = fin
        else:
            t += 1
    return planos


def plan(muestras, cortes, total, W, H, fps, ratio, voz=None):
    """Plan: lista de (cuadro_inicial, centro_x, ancho, alto, modo); modo "corte" o "paneo"."""
    alto = H
    ancho = alto * ratio
    if ancho > W:
        ancho, alto = W, W / ratio
    tramos, resumen = [], {'planos': 0, 'cortes_hablante': 0, 'paneos': 0}
    limites = sorted(set(cortes)) + [total]
    centro_prev = W / 2
    for a, b in zip(limites, limites[1:]):
        if b <= a:
            continue
        pos = [i for i, m in enumerate(muestras) if a <= m['n'] < b]
        sub = [muestras[i] for i in pos]
        personas = _personas(sub, W)
        resumen['planos'] += 1
        if not personas:
            tramos.append((a, centro_prev, 'corte'))
            continue
        juntos = (personas[-1]['der'] - personas[0]['izq']) <= ancho * .92
        if len(personas) == 1 or juntos:
            centro = (personas[0]['izq'] + personas[-1]['der']) / 2
            tramos.append((a, centro, 'corte'))
            centro_prev = centro
            continue
        # Varias personas que no caben juntas: plano de quien habla.
        # Con 2 personas, corte seco; con un grupo (3 o más), paneo suave que llega a tiempo.
        for p in personas:
            p['act'] = {j: p['act'].get(j, 0.0) for j in range(len(sub))}
        idx = [m['n'] for m in sub]
        elegidos = _hablante(personas, idx, voz, fps, a)
        grupo = len(personas) >= GRUPO
        for i, (cuadro, p) in enumerate(elegidos):
            tramos.append((cuadro, personas[p]['cx'], 'paneo' if grupo and i else 'corte'))
            centro_prev = personas[p]['cx']
        resumen['paneos' if grupo else 'cortes_hablante'] += len(elegidos) - 1
    final = []
    for cuadro, cx, modo in tramos:
        x = max(ancho / 2, min(W - ancho / 2, cx))
        final.append((int(cuadro), x, ancho, alto, modo))
    return final, resumen


def centros(tramos, total, fps):
    """Centro horizontal de cada cuadro: saltos secos en los cortes, curva suave en los paneos."""
    c = np.zeros(total)
    for i, t in enumerate(tramos):
        fin = tramos[i + 1][0] if i + 1 < len(tramos) else total
        c[t[0]:fin] = t[1]
    for i in range(1, len(tramos)):
        cuadro, x, _, _, modo = tramos[i]
        if modo != 'paneo':
            continue
        previo = tramos[i - 1][1]
        ini = max(tramos[i - 1][0], cuadro - int(ANTICIPO * fps))
        fin = min(total, ini + max(2, int(DUR_PANEO * fps)),
                  tramos[i + 1][0] if i + 1 < len(tramos) else total)
        for n in range(ini, fin):
            s = (n - ini) / max(1, fin - ini - 1)
            c[n] = previo + (x - previo) * s * s * (3 - 2 * s)
    return c


def _renderizar_cortes(origen, salida, ancho_sal, alto_sal):
    cv2.setNumThreads(2)
    frontal, perfil = _cascadas()
    muestras, cortes, total, W, H, fps = _analizar(origen, frontal, perfil)
    if not total:
        raise RuntimeError('video vacío')
    voz = _voz(origen, total, fps)
    tramos, resumen = plan(muestras, cortes, total, W, H, fps, ancho_sal / alto_sal, voz)
    posiciones = centros(tramos, total, fps)
    _, _, ancho, alto, _ = tramos[0]
    cap = cv2.VideoCapture(origen)
    cmd = ['ffmpeg', '-y', '-nostdin', '-loglevel', 'error', '-f', 'rawvideo', '-pixel_format', 'bgr24',
           '-video_size', f'{ancho_sal}x{alto_sal}', '-framerate', f'{fps:.3f}', '-i', '-', '-an',
           '-c:v', 'libx264', '-threads', '2', '-preset', 'veryfast', '-crf', '17', '-pix_fmt', 'yuv420p', salida]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    n = 0
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            cx = posiciones[min(n, total - 1)]
            x = int(round(cx - ancho / 2))
            y = int(round((frame.shape[0] - alto) / 2))
            parte = frame[y:y + int(round(alto)), x:x + int(round(ancho))]
            metodo = cv2.INTER_LANCZOS4 if parte.shape[1] < ancho_sal else cv2.INTER_AREA
            proc.stdin.write(cv2.resize(parte, (ancho_sal, alto_sal), interpolation=metodo).tobytes())
            n += 1
        proc.stdin.close()
        if proc.wait(timeout=60) or not n:
            raise RuntimeError('falló el render del encuadre')
    finally:
        cap.release()
        if proc.poll() is None:
            proc.kill()
            proc.wait()
    print(f"[encuadre] {n} cuadros {ancho_sal}x{alto_sal}; planos de cámara: {resumen['planos']}; "
          f"cortes por hablante: {resumen['cortes_hablante']}; paneos de grupo: {resumen['paneos']}")


def _formato(origen, detector=None):
    """Compatibilidad: el formato lo define ahora el tamaño de salida."""
    return 9 / 16


def verificar_opencv():
    if cv2 is None:
        raise RuntimeError("OpenCV no disponible")
    _cascadas()
    return cv2.__version__


def _centrado(origen, salida, ancho=1080, alto=1920):
    subprocess.run(["ffmpeg", "-y", "-nostdin", "-loglevel", "error",
                    "-i", origen, "-an", "-vf",
                    f"crop='trunc(min(iw,ih*{ancho}/{alto})/2)*2':'trunc(min(ih,iw*{alto}/{ancho})/2)*2',"
                    f"scale={ancho}:{alto}:flags=lanczos,setsar=1",
                    "-c:v", "libx264", "-threads", "2", "-preset", "veryfast",
                    "-crf", "17", "-pix_fmt", "yuv420p", salida],
                   check=True, timeout=360)


def renderizar(origen, salida, ancho=1080, alto=1920):
    try:
        verificar_opencv()
        _renderizar_cortes(origen, salida, ancho, alto)
    except Exception as exc:
        print(f"[encuadre] cortes no disponibles ({type(exc).__name__}); recorte centrado de respaldo")
        if os.path.exists(salida):
            os.remove(salida)
        _centrado(origen, salida, ancho, alto)
