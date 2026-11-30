import tempfile, unittest, subprocess
from pathlib import Path
from unittest.mock import patch
from clipper import subtitulos_centrales as s, editar, avatar, pantalla

class Centrales(unittest.TestCase):
    def segmentos(self):
        return [{'texto':'Hola amigos seguimos aquí', 'palabras':[{'inicio':3,'fin':3.5,'texto':'Hola'},{'inicio':3.8,'fin':4.3,'texto':'amigos'},{'inicio':4.4,'fin':4.8,'texto':'seguimos'},{'inicio':5,'fin':5.4,'texto':'aquí'}]}]
    def test_tiempos(self):
        e=s.bloques(self.segmentos(),6)
        self.assertEqual(e,[(4,5.4,'amigos seguimos aquí')])
    def test_render(self):
        with tempfile.TemporaryDirectory() as d:
            a,b=Path(d)/'a.mp4',Path(d)/'b.mp4'
            subprocess.run(['ffmpeg','-y','-loglevel','error','-f','lavfi','-i',f'color=blue:s={pantalla.W}x{pantalla.H}:r=24','-f','lavfi','-i','sine=frequency=440','-t','6','-c:v','libx264','-threads','2','-c:a','aac',str(a)],check=True)
            with patch.object(s.analisis,'transcribir',return_value=self.segmentos()),patch.object(s.seguridad_comercial,'revisar',return_value=True):
                s.aplicar(a,{'transcripcion':'Hola amigos'},b)
            self.assertEqual(editar.tamano_video(b),(pantalla.W,pantalla.H))
            self.assertAlmostEqual(editar.duracion(a),editar.duracion(b),delta=.15)
            import cv2, numpy as np
            def frame(p,t):
                cap=cv2.VideoCapture(str(p)); cap.set(cv2.CAP_PROP_POS_MSEC,t*1000); ok,f=cap.read(); cap.release(); self.assertTrue(ok); return f
            f=frame(b,4.7); self.assertGreater(np.sum(f[pantalla.px(790):pantalla.TOP,:,2]>200),100)
            self.assertEqual(np.sum(f[pantalla.TOP:,:,2]>200),0)
            self.assertEqual(np.sum(frame(b,2)[:,:,2]>200),0)
    def test_seguridad(self):
        with tempfile.TemporaryDirectory() as d, patch.object(s.pantalla,'ff'),patch.object(s.analisis,'transcribir',return_value=[{'texto':'Me ofrecieron drogas'}]):
            with self.assertRaises(avatar.ContenidoNoApto): s.aplicar('x',{},Path(d)/'b.mp4')
