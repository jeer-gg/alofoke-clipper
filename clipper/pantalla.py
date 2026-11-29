"""Composición vertical: 70% clip, 30% comentarista virtual."""
from pathlib import Path
import subprocess

W, H, TOP, BOTTOM, FPS = 720, 1280, 896, 384, 24
FONT = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'

def ff(*args):
    subprocess.run(['ffmpeg','-y','-hide_banner','-loglevel','error','-filter_threads','2','-filter_complex_threads','2',*map(str,args)],check=True,timeout=300)

def _panel(src, w, h, tag):
    return (f'{src}setsar=1,split=2[{tag}bg][{tag}fg];'
            f'[{tag}bg]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},gblur=sigma=22,eq=brightness=-0.20[{tag}b];'
            f'[{tag}fg]scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2[{tag}f];'
            f'[{tag}b][{tag}f]overlay=(W-w)/2:(H-h)/2,setsar=1[{tag}]')

def panel_avatar(src,w,h,tag):
    # Recorte de cámara desde arriba: llena el panel sin estirar ni duplicar fondo.
    # El margen superior de los retratos está diseñado para conservar la cabeza.
    return (f'{src}setsar=1,scale={w}:{h}:force_original_aspect_ratio=increase:force_divisible_by=2,'
            f'crop={w}:{h}:(iw-ow)/2:(ih-oh)/2,setsar=1[{tag}]')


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
    filters=top+';'+bottom+f";[b]drawtext=fontfile={FONT}:text='AVATAR IA':fontsize=20:fontcolor=white:box=1:boxcolor=black@0.7:boxborderw=7:x=16:y=16[b2];{tlabel}[b2]vstack=inputs=2,fps={FPS},setsar=1,format=yuv420p[v]"
    # Las imágenes se leen en bucle; el clip de diálogo conserva su duración original.
    args=['-ss',max(0,float(inicio)),'-i',clip] if not comentario else ['-loop','1','-framerate',FPS,'-i',clip]
    args += ['-i',avatar] if comentario else ['-loop','1','-framerate',FPS,'-i',avatar]
    args += ['-ss',0 if comentario else max(0,float(inicio)),'-i',audio]
    ff(*args,'-filter_complex',filters,'-map','[v]','-map','2:a:0','-t',duracion,'-af','aresample=48000,apad','-c:v','libx264','-threads','2','-preset','veryfast','-crf','20','-c:a','aac','-ar','48000','-ac','2','-movflags','+faststart',salida)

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
    maxw = W-100
    def dividir(font, words):
        lineas=[]; linea=[]
        for word in words:
            prueba=' '.join(linea+[word])
            if linea and d.textlength(prueba,font=font)>maxw:
                lineas.append(linea); linea=[]
            linea.append(word)
        if linea: lineas.append(linea)
        return lineas
    for size in range(40,23,-2):
        font = ImageFont.truetype(FONT,size)
        lineas = dividir(font,palabras)
        if len(lineas)<=2 and all(d.textlength(' '.join(l),font=font)<=maxw for l in lineas): break
    else:
        font=ImageFont.truetype(FONT,24)
        # Acortar únicamente el texto visual si excepcionalmente no cabe.
        while palabras and (len(dividir(font,palabras+['…']))>2 or any(d.textlength(' '.join(l),font=font)>maxw for l in dividir(font,palabras+['…']))):
            palabras.pop()
        if not palabras: raise ValueError('Gancho demasiado largo')
        lineas=dividir(font,palabras+['…'])
        size=24
    paso=size+10
    bottom=TOP-4
    top=bottom-(len(lineas)*paso+20)
    d.rounded_rectangle((24,top,W-24,bottom),radius=15,fill=(0,0,0,220))
    # Destacar la palabra final como acento visual (sin inferir significado).
    for i,linea in enumerate(lineas):
        x=(W-d.textlength(' '.join(linea),font=font))/2
        y=top+10+i*paso+paso/2
        for j,palabra in enumerate(linea):
            color=(255,216,65,255) if i==len(lineas)-1 and j==len(linea)-1 else (255,255,255,255)
            d.text((x,y),palabra,font=font,anchor='lm',fill=color,stroke_width=1,stroke_fill=(0,0,0,255))
            x+=d.textlength(palabra+' ',font=font)
    im.save(salida)


def gancho_central(video,titulo,salida,carpeta):
    cartel=Path(carpeta)/'gancho-central.png'
    imagen_gancho(titulo,cartel)
    ff('-i',video,'-i',cartel,'-filter_complex',"[0:v][1:v]overlay=0:0:enable='lt(t,5)'[v]",'-map','[v]','-map','0:a:0','-c:v','libx264','-threads','2','-preset','veryfast','-crf','18','-c:a','copy','-movflags','+faststart',salida)
