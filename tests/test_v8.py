import tempfile, unittest, subprocess
from pathlib import Path
from unittest.mock import patch
import cv2, numpy as np
from clipper import avatar, pantalla, reacciones, vestuario, editar

class Audiovisual(unittest.TestCase):
    def test_eventos(self):
        self.assertEqual(reacciones.eventos_validos([{'segundo':2,'tipo':'alegre'},{'segundo':3,'tipo':'serio'},{'segundo':100,'tipo':'asentir'}],10),[(2.,'alegre')])
    def test_voz(self):
        with tempfile.TemporaryDirectory() as d, patch.object(avatar,'consulta',side_effect=RuntimeError('simulado')) as m:
            with self.assertRaises(RuntimeError): avatar._voz_gemini('Eso cambia todo.',Path(d)/'voz.wav',0,'sorpresa')
            self.assertIn('Eso cambia todo.',m.call_args.args[1][0]['text'])
            self.assertIn('podcast dominicano',m.call_args.args[1][0]['text'])
    def test_animacion_y_panel(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'actor.mp4'; reacciones.animar(vestuario.retrato(0),p,3,[{'segundo':1,'tipo':'sorpresa'}])
            cap=cv2.VideoCapture(str(p)); ok,a=cap.read(); self.assertTrue(ok)
            cap.set(cv2.CAP_PROP_POS_MSEC,1300); ok,b=cap.read(); cap.release(); self.assertTrue(ok)
            self.assertGreater(np.abs(a.astype(float)-b).sum(),1000)
            self.assertAlmostEqual(editar.duracion(str(p)),3,delta=.1)
            self.assertNotIn('blur',pantalla._panel('[0:v]',720,896,'t'))
            self.assertIn('crop=720:896',pantalla._panel('[0:v]',720,896,'t'))
