"""Animación silenciosa local: deformaciones suaves y limitadas de un retrato.
No sintetiza expresiones completas ni modifica el audio. Las marcas de Gemini
son sugerencias visuales; si faltan, sólo se usan parpadeos y gestos neutros.
"""
import math
import subprocess
import random
import cv2
import numpy as np


def eventos_validos(datos, dur):
    if not isinstance(datos,list): return []
    out=[]
    for e in datos[:12]:
        if not isinstance(e,dict): continue
        try: t=float(e['segundo'])
        except (KeyError,TypeError,ValueError): continue
        tipo=e.get('tipo')
        if not math.isfinite(t) or not 0<=t<dur or tipo not in ('alegre','sorpresa','serio','asentir'): continue
        out.append((t,tipo))
    result=[]
    for t,tipo in sorted(out):
        if not result or t-result[-1][0]>=2.5: result.append((t,tipo))
    return result[:8]


def detectar(im):
    gris=cv2.cvtColor(im,cv2.COLOR_BGR2GRAY)
    face=cv2.CascadeClassifier(cv2.data.haarcascades+'haarcascade_frontalface_default.xml')
    eyes=cv2.CascadeClassifier(cv2.data.haarcascades+'haarcascade_eye_tree_eyeglasses.xml')
    caras=face.detectMultiScale(gris,1.1,5,minSize=(35,35))
    if not len(caras): return None,[]
    x,y,w,h=map(int,max(caras,key=lambda a:a[2]*a[3]))
    encontrados=eyes.detectMultiScale(gris[y:y+int(h*.65),x:x+w],1.08,4,minSize=(10,10))
    pares=[]
    for a,b,c,d in encontrados:
        if .08*w<a+c/2<.92*w and .17*h<b+d/2<.59*h:
            pares.append((x+a+c*.5,y+b+d*.50,float(c)))
    # Sólo animar ojos detectados de ambos lados, sin posiciones inventadas.
    izq=[p for p in pares if p[0]<x+w*.5]; der=[p for p in pares if p[0]>=x+w*.5]
    return (x,y,w,h),([max(izq,key=lambda p:p[2]),max(der,key=lambda p:p[2])] if izq and der else [])


def _pulso(t,centro,radio):
    u=abs(t-centro)/radio
    return .5+.5*math.cos(math.pi*u) if u<1 else 0.


def animar(foto,salida,dur,eventos=None,fps=24):
    im=cv2.imread(str(foto));
    if im is None: raise RuntimeError('Retrato ilegible')
    cv2.setNumThreads(2)
    from .pantalla import W as ANCHO
    h,w=im.shape[:2]; im=cv2.resize(im,(ANCHO,round(h*ANCHO/w/2)*2),interpolation=cv2.INTER_AREA if w>=ANCHO else cv2.INTER_LANCZOS4)
    k=ANCHO/720  # los movimientos se diseñaron en píxeles a 720 de ancho
    h,w=im.shape[:2]
    cara,ojos=detectar(im)
    ev=eventos_validos(eventos,dur)
    rng=random.Random(27); parpadeos=[]; t=1.3
    while t<dur:
        parpadeos.append(t); t+=rng.uniform(2.7,5.4)
    if not cara: print('[avatar] cara no detectada; movimiento de cámara mínimo',flush=True)
    else: print(f'[avatar] animación silenciosa local: {len(ojos)} ojos, {len(ev)} reacciones',flush=True)
    if cara:
        x,y,a,b=cara; x0=max(0,int(x-a*.3)); y0=max(0,int(y-b*.4)); x1=min(w,int(x+a*1.3)); y1=min(h,int(y+b*1.25))
        patch=im[y0:y1,x0:x1]; Y,X=np.mgrid[y0:y1,x0:x1].astype(np.float32)
        def gauss(cx,cy,sx,sy): return np.exp(-.5*(((X-cx)/sx)**2+((Y-cy)/sy)**2)).astype(np.float32)
        centro=gauss(x+a*.5,y+b*.47,a*.48,b*.53)
        # La deformación desaparece en los bordes del parche para no mover fondo/torso.
        edge=np.minimum.reduce([X-x0,x1-1-X,Y-y0,y1-1-Y]); feather=np.clip(edge/(12*k),0,1).astype(np.float32)
        eye_masks=[(cx,cy,gauss(cx,cy,s*.36,s*.27)) for cx,cy,s in ojos]
        brow=gauss(x+a*.5,y+b*.27,a*.38,b*.13)
        mouth=[gauss(x+a*p,y+b*.76,a*.12,b*.12) for p in (.31,.69)]
    cmd=['ffmpeg','-y','-hide_banner','-loglevel','error','-f','rawvideo','-pix_fmt','bgr24','-s',f'{w}x{h}','-r',str(fps),'-i','-','-an','-c:v','libx264','-threads','2','-preset','veryfast','-crf','18','-pix_fmt','yuv420p',str(salida)]
    proc=subprocess.Popen(cmd,stdin=subprocess.PIPE)
    try:
        for i in range(max(1,math.ceil(dur*fps))):
            t=i/fps; out=im.copy(); actividad={k:0. for k in ('alegre','sorpresa','serio','asentir')}
            for cuando,tipo in ev: actividad[tipo]=max(actividad[tipo],_pulso(t,cuando+.35,1.1))
            if cara:
                blink=max((_pulso(t,p,.14) for p in parpadeos),default=0.)
                dx=centro*(.6*math.sin(t*1.2)); dy=centro*(.7*math.sin(t*1.6)+actividad['asentir']*2.0*math.sin(t*6))
                for cx,cy,mask in eye_masks:
                    dy+=np.clip((Y-cy)*1.9,-4,4)*mask*blink
                dy+=brow*(1.8*actividad['sorpresa']-.8*actividad['serio'])
                dy+=(mouth[0]+mouth[1])*1.6*actividad['alegre']
                dx+=(mouth[0]-mouth[1])*.65*actividad['alegre']
                dx=dx*k; dy=dy*k
                out[y0:y1,x0:x1]=cv2.remap(patch,(X-x0+dx*feather).astype(np.float32),(Y-y0+dy*feather).astype(np.float32),cv2.INTER_LINEAR,borderMode=cv2.BORDER_REFLECT_101)
            else:
                M=cv2.getRotationMatrix2D((w/2,h/2),.12*math.sin(t*1.3),1.006)
                out=cv2.warpAffine(im,M,(w,h),borderMode=cv2.BORDER_REFLECT_101)
            proc.stdin.write(out.tobytes())
        proc.stdin.close()
        if proc.wait(timeout=60): raise RuntimeError('FFmpeg animación silenciosa falló')
    finally:
        if proc.poll() is None: proc.kill(); proc.wait()
