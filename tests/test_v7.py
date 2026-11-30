import os, sys, tempfile, unittest, subprocess
from pathlib import Path
from unittest.mock import patch, Mock
from clipper import analisis, config, avatar, editar, vestuario
from main import Bot, ajustar_palabras

class Recuperacion(unittest.TestCase):
    def test_whisper_limpieza_y_cache(self):
        mock = Mock()
        with patch.dict(sys.modules, {'faster_whisper': mock}), patch.object(config, 'WHISPER_MODELO', 'small\n'), patch.object(analisis, '_modelo', None):
            self.assertIs(analisis.preparar_modelo(), analisis.preparar_modelo())
            self.assertEqual(mock.WhisperModel.call_args.args[0], 'small')
            mock.WhisperModel.assert_called_once()
    def test_no_corta_palabra(self):
        c = dict(inicio=2,fin=30)
        ajustar_palabras(c,[dict(palabras=[dict(inicio=1.7,fin=2.4),dict(inicio=29.8,fin=30.2)])],45)
        self.assertLess(c['inicio'],2); self.assertGreater(c['fin'],30)
    def test_avatar_error_reintenta_silencio(self):
        with patch.object(config,'AVATAR_ACTIVO', True), patch.object(avatar,'guion',return_value={'opinion':'algo'}), patch.object(avatar,'combinar',side_effect=[RuntimeError('voz'),None]) as m:
            Bot.__new__(Bot)._componer('a',{'titulo':'titulo'},'b',0)
            self.assertIsNone(m.call_args.args[1])
    def test_prueba_no_toca_cola_persistente(self):
        with patch.object(config,'MODO_PRUEBA',True), patch('main.cola.preparar') as p, patch('main.cola.descargar') as d, patch('main.cola.guardar_estado') as g:
            bot=Bot(); bot._guardar_estado(); bot.intentar_publicar()
            p.assert_not_called(); d.assert_not_called(); g.assert_not_called()
    def test_video_silencioso_real(self):
        with tempfile.TemporaryDirectory() as t:
            a,b=Path(t)/'a.mp4',Path(t)/'b.mp4'
            subprocess.run(['ffmpeg','-y','-loglevel','error','-f','lavfi','-i','testsrc2=size=320x180:rate=24','-f','lavfi','-i','sine=frequency=440:sample_rate=48000','-t','6','-c:v','libx264','-threads','2','-c:a','aac',str(a)],check=True)
            avatar.combinar(a,None,b,0,titulo='GANCHO DE PRUEBA')
            from clipper import pantalla
            self.assertEqual(editar.tamano_video(b),(pantalla.W,pantalla.H))
            self.assertAlmostEqual(editar.duracion(b),editar.duracion(a),delta=.2)
            r=subprocess.run(['ffprobe','-v','error','-select_streams','a:0','-show_entries','stream=codec_type','-of','csv=p=0',str(b)],capture_output=True,text=True,check=True)
            self.assertIn('audio',r.stdout)
