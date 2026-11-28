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

def segmento(clip, avatar, audio, salida, duracion, inicio=0, comentario=False):
    """El audio activo es exclusivo: no se pisan el diálogo y el comentario.
    En comentarios se congela una imagen del clip; en diálogo se usa el retrato neutral.
    avatar debe ser el render vertical de SadTalker o una fotografía PNG.
    """
    duracion=float(duracion)
    if duracion <= 0: raise ValueError('Duración inválida')
    top = _panel('[0:v]', W, TOP, 't')
    if comentario:
        top += f";[t]drawtext=fontfile={FONT}:text='CLIP EN PAUSA':fontsize=22:fontcolor=white:box=1:boxcolor=black@0.75:boxborderw=8:x=16:y=20[t2]"
        ainput='[1:v]crop=iw:iw:0:(ih-iw)/2,'
        # El render de avatar.render es vertical con un retrato cuadrado centrado.
        bottom=ainput+'setsar=1[actor];'+_panel('[actor]',W,BOTTOM,'b')
        tlabel='[t2]'
    else:
        bottom=_panel('[1:v]',W,BOTTOM,'b')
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
