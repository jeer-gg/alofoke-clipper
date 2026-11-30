"""Subtítulos del audio final, en la misma zona del gancho (no en el avatar)."""
from pathlib import Path
import math
import tempfile
import unicodedata
from . import analisis, editar, pantalla, seguridad_comercial

GANCHO_SEG = 4


def bloques(segmentos, duracion):
    """Agrupa palabras reales; no adelanta palabras del gancho ni rellena silencios."""
    resultado = []
    grupo = []
    def cerrar():
        if grupo:
            resultado.append((grupo[0][0], grupo[-1][1], ' '.join(w[2] for w in grupo)))
            grupo.clear()
    for s in segmentos:
        for w in s.get('palabras') or []:
            a, b = float(w['inicio']), float(w['fin'])
            texto = ' '.join(''.join(c for c in str(w['texto']) if not unicodedata.category(c).startswith('C')).split())
            if not texto or not math.isfinite(a) or not math.isfinite(b) or b <= GANCHO_SEG or a >= duracion:
                continue
            a, b = max(GANCHO_SEG, a), min(duracion, b)
            if b <= a: continue
            if grupo and (len(grupo) >= 6 or a-grupo[-1][1] > .45 or b-grupo[0][0] > 2.8 or len(' '.join(x[2] for x in grupo)+' '+texto)>45):
                cerrar()
            grupo.append((a,b,texto))
            if texto.endswith(('.', '?', '!', '…')): cerrar()
        cerrar()
    cerrar()
    # Evitar eventos superpuestos incluso si Whisper devuelve marcas coincidentes.
    salida=[]
    for a,b,t in sorted(resultado):
        if salida: a=max(a,salida[-1][1])
        if b>a: salida.append((a,b,t))
    return salida


def _hora(t):
    cs=max(0,round(t*100)); h,cs=divmod(cs,360000); m,cs=divmod(cs,6000); s,cs=divmod(cs,100)
    return f'{h}:{m:02d}:{s:02d}.{cs:02d}'


def _texto(t):
    # Evitar inyección de comandos ASS; no inventar palabras ni énfasis semántico.
    return t.replace('\\','＼').replace('{','｛').replace('}','｝')


def escribir_ass(eventos, ruta):
    from PIL import ImageFont
    base=pantalla.px(34); minimo=pantalla.px(16); margen=pantalla.px(90)
    font=ImageFont.truetype(pantalla.FONT,base)
    cabecera=f'''[Script Info]
ScriptType: v4.00+
PlayResX: {pantalla.W}
PlayResY: {pantalla.H}
WrapStyle: 2
ScaledBorderAndShadow: yes
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Central,DejaVu Sans,{base},&H00FFFFFF,&H000000FF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,{pantalla.px(3)},0,2,{pantalla.px(36)},{pantalla.px(36)},{pantalla.H-pantalla.TOP+pantalla.px(8)},1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
'''
    lineas=[]
    for a,b,t in eventos:
        if _hora(a)==_hora(b): continue
        # División por anchura medida y reducción de tamaño para dos líneas como máximo.
        words=_texto(t).split(); size=base
        while True:
            f=font if size==base else ImageFont.truetype(pantalla.FONT,size)
            lines=[]; current=''
            for word in words:
                test=(current+' '+word).strip()
                if current and f.getlength(test)>pantalla.W-margen:
                    lines.append(current); current=word
                else: current=test
            if current: lines.append(current)
            if len(lines)<=2 and all(f.getlength(l)<=pantalla.W-margen for l in lines): break
            size-=1
            if size<minimo: break
        if size<minimo: continue
        text=r'\N'.join(lines)
        if size!=base: text=r'{\fs'+str(size)+'}'+text
        lineas.append(f'Dialogue: 0,{_hora(a)},{_hora(b)},Central,,0,0,0,,{text}\n')
    Path(ruta).write_text(cabecera+''.join(lineas),encoding='utf-8')


def aplicar(video, clip, salida):
    """Transcribir el montaje terminado incluye la voz del avatar y sus tiempos reales."""
    from .avatar import ContenidoNoApto
    with tempfile.TemporaryDirectory(prefix='subcentral-') as d:
        d=Path(d); wav=d/'final.wav'; ass=d/'central.ass'
        pantalla.ff('-i',video,'-vn','-ac','1','-ar','16000','-c:a','pcm_s16le',wav)
        segmentos=analisis.transcribir(str(wav))
        texto=' '.join(s.get('texto','') for s in segmentos).strip()
        if not texto: raise RuntimeError('No se pudo verificar el audio final')
        if seguridad_comercial.motivo(clip,texto): raise ContenidoNoApto('Audio final no apto')
        veredicto=seguridad_comercial.revisar(clip,texto)
        if veredicto is False: raise ContenidoNoApto('Audio final rechazado')
        if veredicto is not True: raise RuntimeError('Revisión del audio final pendiente')
        dur=editar.duracion(video); eventos=bloques(segmentos,dur)
        if not eventos and dur>GANCHO_SEG: print('[subtitulos] sin palabras posteriores al gancho')
        escribir_ass(eventos,ass)
        pantalla.ff('-i',video,'-vf',f'ass={ass}','-map','0:v:0','-map','0:a:0','-c:v','libx264','-threads','2','-preset','veryfast','-crf','19','-g','48','-keyint_min','48','-sc_threshold','0','-maxrate','6M','-bufsize','12M','-c:a','copy','-movflags','+faststart',salida)
        if abs(editar.duracion(salida)-dur)>.15: raise RuntimeError('Duración alterada por subtítulos')
        print(f'[subtitulos] {len(eventos)} bloques centrales; gancho {GANCHO_SEG}s')
