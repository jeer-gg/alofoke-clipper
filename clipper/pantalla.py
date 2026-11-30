"""Composición vertical: 70% clip, 30% comentarista virtual."""
from pathlib import Path
import subprocess

# 1080x1920: resolución recomendada por Meta para Reels. ESCALA ajusta letras y márgenes del diseño original de 720.
W, H, TOP, BOTTOM, FPS = 1080, 1920, 1344, 576, 24
ESCALA = W / 720

def px(v):
    return int(round(v * ESCALA))
FONT = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'

def ff(*args):
    subprocess.run(['ffmpeg','-y','-hide_banner','-loglevel','error','-filter_threads','2','-filter_complex_threads','2',*map(str,args)],check=True,timeout=300)

def _panel(src, w, h, tag):
    # Cover: sin relleno ni deformación; recorte centrado de la escena ya reencuadrada.
    return (f'{src}scale={w}:{h}:force_original_aspect_ratio=increase:force_divisible_by=2:flags=lanczos,'
            f'crop={w}:{h},setsar=1[{tag}]')

def panel_avatar(src,w,h,tag):
    # Retratos horizontales: recorte superior leve, preserva cabeza y hombros.
    return (f'{src}scale={w}:{h}:force_original_aspect_ratio=increase:force_divisible_by=2:flags=lanczos,'
            f'crop={w}:{h}:(iw-ow)/2:0,setsar=1[{tag}]')


def segmento(clip, avatar, audio, salida, duracion, inicio=0, comentario=False):
    """El audio activo es exclusivo: no se pisan el diálogo y el comentario.
    En comentarios se congela una imagen del clip; en diálogo se usa el retrato neutral.
    avatar debe ser el render horizontal de SadTalker o una fotografía PNG.
    """
    duracion=float(duracion)
    if duracion <= 0: raise ValueError('Duración inválida')
    top = _panel('[0:v]', W, TOP, 't')
    bottom=panel_avatar('[1:v]',W,BOTTOM,'b')
    tlabel='[t]'
    filters=top+';'+bottom+f";{tlabel}[b]vstack=inputs=2,fps={FPS},setsar=1,format=yuv420p[v]"
    # Las imágenes se leen en bucle; el clip de diálogo conserva su duración original.
    args=['-ss',max(0,float(inicio)),'-i',clip] if not comentario else ['-loop','1','-framerate',FPS,'-i',clip]
    args += ['-loop','1','-framerate',FPS,'-i',avatar] if Path(avatar).suffix.lower() in ('.png','.jpg','.jpeg','.webp') else ['-i',avatar]
    args += ['-ss',0 if comentario else max(0,float(inicio)),'-i',audio]
    ff(*args,'-filter_complex',filters,'-map','[v]','-map','2:a:0','-t',duracion,'-af','aresample=48000,apad','-c:v','libx264','-threads','2','-preset','veryfast','-crf','20','-g','48','-keyint_min','48','-sc_threshold','0','-maxrate','6M','-bufsize','12M','-c:a','aac','-ar','48000','-ac','2','-movflags','+faststart',salida)

def fotograma(clip, segundo, salida):
    ff('-ss',max(0,float(segundo)),'-i',clip,'-frames:v','1','-threads','1',salida)
    if not Path(salida).is_file(): raise RuntimeError('No se pudo extraer imagen del clip')


def imagen_gancho(titulo, salida):
    """Cartela transparente, máximo dos líneas, pegada al borde inferior del clip."""
    from PIL import Image, ImageDraw, ImageFont
    import unicodedata
    # Evitar controles y caracteres de presentación no soportados por esta fuente.
    texto = ' '.join(''.join(c for c in str(titulo).upper()
        if not unicodedata.category(c).startswith('C') and ord(c) < 0x1F000).split())
    if not texto:
        raise ValueError('Gancho vacío')
    palabras = texto.split()
    im = Image.new('RGBA', (W,H), (0,0,0,0))
    d = ImageDraw.Draw(im)
    maxw = W-px(100)
    def dividir(font, words):
        lineas=[]; linea=[]
        for word in words:
            prueba=' '.join(linea+[word])
            if linea and d.textlength(prueba,font=font)>maxw:
                lineas.append(linea); linea=[]
            linea.append(word)
        if linea: lineas.append(linea)
        return lineas
    for size in range(px(40),px(23),-2):
        font = ImageFont.truetype(FONT,size)
        lineas = dividir(font,palabras)
        if len(lineas)<=2 and all(d.textlength(' '.join(l),font=font)<=maxw for l in lineas): break
    else:
        font=ImageFont.truetype(FONT,px(24))
        # Acortar únicamente el texto visual si excepcionalmente no cabe.
        while palabras and (len(dividir(font,palabras+['…']))>2 or any(d.textlength(' '.join(l),font=font)>maxw for l in dividir(font,palabras+['…']))):
            palabras.pop()
        if not palabras: raise ValueError('Gancho demasiado largo')
        lineas=dividir(font,palabras+['…'])
        size=px(24)
    paso=size+px(10)
    bottom=TOP-px(4)
    top=bottom-(len(lineas)*paso+px(20))
    d.rounded_rectangle((px(24),top,W-px(24),bottom),radius=px(15),fill=(0,0,0,220))
    # Destacar la palabra final como acento visual (sin inferir significado).
    for i,linea in enumerate(lineas):
        x=(W-d.textlength(' '.join(linea),font=font))/2
        y=top+px(10)+i*paso+paso/2
        for j,palabra in enumerate(linea):
            color=(255,216,65,255) if i==len(lineas)-1 and j==len(linea)-1 else (255,255,255,255)
            d.text((x,y),palabra,font=font,anchor='lm',fill=color,stroke_width=px(1),stroke_fill=(0,0,0,255))
            x+=d.textlength(palabra+' ',font=font)
    im.save(salida)


def gancho_central(video,titulo,salida,carpeta):
    cartel=Path(carpeta)/'gancho-central.png'
    imagen_gancho(titulo,cartel)
    ff('-i',video,'-i',cartel,'-filter_complex',"[0:v][1:v]overlay=0:0:enable='lt(t,4)'[v]",'-map','[v]','-map','0:a:0','-c:v','libx264','-threads','2','-preset','veryfast','-crf','19','-g','48','-keyint_min','48','-sc_threshold','0','-maxrate','6M','-bufsize','12M','-c:a','copy','-movflags','+faststart',salida)
