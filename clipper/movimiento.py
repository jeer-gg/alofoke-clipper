"""CPU: deformación suave del torso, sin generar extremidades nuevas."""
import math, subprocess, wave
import cv2
import numpy as np


def animar(video, audio, salida, emocion='pensativo'):
    cap=cv2.VideoCapture(str(video))
    fps=cap.get(cv2.CAP_PROP_FPS) or 24
    ok, first=cap.read()
    if not ok: raise RuntimeError('Video facial vacío')
    h,w=first.shape[:2]
    # SadTalker full devuelve el retrato cuadrado; admitir otros tamaños.
    side=min(h,w,720); side-=side%2
    cascade=cv2.CascadeClassifier(cv2.data.haarcascades+'haarcascade_frontalface_default.xml')
    faces=cascade.detectMultiScale(cv2.cvtColor(first,cv2.COLOR_BGR2GRAY),1.1,5)
    if len(faces):
        x,y,fw,fh=max(faces,key=lambda r:r[2]*r[3]); cx=(x+fw/2)/w; neck=min(.66,(y+fh)/h+.035)
    else: cx=.5; neck=.45
    with wave.open(str(audio),'rb') as f:
        sr=f.getframerate(); samples=np.frombuffer(f.readframes(f.getnframes()),dtype='<i2').astype(np.float32)/32768
    yy,xx=np.mgrid[0:side,0:side].astype(np.float32); u=xx/(side-1); v=yy/(side-1)
    # El rostro y los bordes del estudio quedan protegidos; transición suave hacia hombros.
    z=np.clip((v-neck)/.15,0,1); z=z*z*(3-2*z)
    mask=z*np.exp(-((u-cx)/.39)**4)*np.clip((1-v)/.12,0,1)
    gain={'alegre':1.2,'sorpresa':1.25,'serio':.65}.get(emocion,.85)
    proc=subprocess.Popen(['ffmpeg','-y','-loglevel','error','-f','rawvideo','-pix_fmt','bgr24','-s',f'{side}x{side}','-r',str(fps),'-i','-','-an','-c:v','libx264','-preset','veryfast','-crf','18','-pix_fmt','yuv420p',str(salida)],stdin=subprocess.PIPE)
    smooth=0.; i=0; frame=first
    try:
        while True:
            t=i/fps; a=int(t*sr); b=min(len(samples),int((t+.12)*sr)); rms=float(np.sqrt(np.mean(samples[a:b]**2))) if b>a else 0.
            smooth=.86*smooth+.14*min(1.,rms*8)
            sway=gain*(.007*math.sin(t*2.0)+.009*smooth*math.sin(t*4.1)); breath=.004*math.sin(t*2.4)+.007*smooth
            dx=side*mask*(sway+.009*smooth*(u-cx)); dy=side*mask*(-breath+.005*gain*math.sin(t*3.1)*(u-cx))
            img=cv2.resize(frame,(side,side),interpolation=cv2.INTER_AREA) if w==h else cv2.resize(frame[:,max(0,(w-h)//2):min(w,(w+h)//2)] if w>h else frame[max(0,(h-w)//2):min(h,(h+w)//2),:],(side,side))
            img=cv2.remap(img,(xx-dx).astype(np.float32),(yy-dy).astype(np.float32),cv2.INTER_LINEAR,borderMode=cv2.BORDER_REFLECT_101)
            proc.stdin.write(img.tobytes()); i+=1
            ok,frame=cap.read()
            if not ok: break
    finally:
        cap.release(); proc.stdin.close(); rc=proc.wait()
    if rc or not i: raise RuntimeError('Falló movimiento corporal CPU')
