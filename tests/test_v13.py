import tempfile, unittest, subprocess
from pathlib import Path
from unittest.mock import patch
from clipper import gancho_visual as g, config, editar, evaluacion

class Visual(unittest.TestCase):
    def test_adelanto_valido(self):
        r=dict(usar=True,apto=True,inicio=20,fin=22,impacto_visual=9,evidencia='sorpresa visible')
        self.assertEqual(g.validar_adelanto(r,40),(20,22))
        self.assertIsNone(g.validar_adelanto(r,58))
        self.assertIsNone(g.validar_adelanto(dict(r,apto=False),40))
        self.assertIsNone(g.validar_adelanto(dict(r,inicio=0),40))
    def test_ampliar_sin_reemplazar(self):
        original=[dict(inicio=0,fin=30,titulo='A',puntaje=9)]
        extra=dict(inicio=40,fin=70,titulo='B',descripcion='Sorpresa',puntaje=8,impacto_visual=9,evidencia='risas')
        seg=[dict(inicio=42,fin=45,texto='Hola amigos')]
        with patch.object(g,'activo',return_value=True),patch.object(g,'_consulta',return_value={'notas':[dict(id=0,impacto_visual=8,evidencia='gesto')],'clips':[extra]}):
            out=g.ampliar('x',seg,original,100)
        self.assertEqual(len(out),2); self.assertEqual(out[0]['impacto_visual'],8); self.assertTrue(out[1]['origen_visual'])
        self.assertNotIn('impacto_visual',original[0])
    def test_respaldo(self):
        c=[dict(inicio=0,fin=30,titulo='A',puntaje=9)]
        with patch.object(g,'activo',return_value=True),patch.object(g,'_consulta',return_value=None):
            self.assertEqual(g.ampliar('x',[],c,100),c)
    def test_peso_visual(self):
        c=[dict(titulo='A',puntaje=9,creado=1000,impacto_visual=10,evidencia_visual='sonrisa'),dict(titulo='B',puntaje=9,creado=1000,impacto_visual=5,evidencia_visual='gesto')]
        n=[dict(id=i,repetido_tema=False,**{k:8 for k in evaluacion.PESOS}) for i in range(2)]
        with patch.object(evaluacion,'_consulta',return_value=n):
            self.assertEqual(evaluacion.seleccionar(c,[],{},1000)[0]['titulo'],'A')
    def test_montaje_real(self):
        with tempfile.TemporaryDirectory() as d:
            a,b=Path(d)/'a.mp4',Path(d)/'b.mp4'
            subprocess.run(['ffmpeg','-y','-loglevel','error','-f','lavfi','-i','testsrc2=size=320x180:rate=24','-f','lavfi','-i','sine=frequency=440:sample_rate=48000','-t','8','-c:v','libx264','-threads','2','-c:a','aac','-ac','2',str(a)],check=True)
            self.assertTrue(g.anteponer(a,a,b,(4,6)))
            self.assertAlmostEqual(editar.duracion(b),10,delta=.2)
            import numpy as np
            r=subprocess.run(['ffmpeg','-v','error','-i',str(b),'-vn','-ac','1','-ar','8000','-f','s16le','-'],capture_output=True,check=True)
            x=np.frombuffer(r.stdout,dtype=np.int16).astype(float)
            self.assertLess(np.std(x[:12000]),10)
            self.assertGreater(np.std(x[24000:40000]),100)
