import unittest
from unittest.mock import patch, Mock
from clipper import config, gemini_claves as g

class ClavesTests(unittest.TestCase):
    def setUp(self):
        self.t = 1000
        for name in ('_pausas','_fallos','_avisados','_memoria'):
            p=patch.object(g,name,{}); p.start(); self.addCleanup(p.stop)
        for name in ('_ultimo','_ultimo_fin','_ultima_clave'):
            p=patch.object(g,name,None); p.start(); self.addCleanup(p.stop)
        for target, kwargs in [('monotonic',{'side_effect':lambda:self.t}),('sleep',{'side_effect':self.sleep})]:
            p=patch.object(g.time,target,**kwargs); p.start(); self.addCleanup(p.stop)
        p=patch.object(config,'GEMINI_API_KEY','gratis\npago'); p.start(); self.addCleanup(p.stop)
        p=patch('clipper.publicar.telegram'); self.aviso=p.start(); self.addCleanup(p.stop)
        p=patch('requests.post'); self.post=p.start(); self.addCleanup(p.stop)
        self.llamadas=[]
    def sleep(self,s): self.t+=s
    def respuesta(self,c,d=None):
        r=Mock(status_code=c,headers={}); r.json.return_value=d or {}; return r
    def preparar(self,*rs):
        it=iter(rs)
        def enviar(*a,**kw):
            self.llamadas.append((self.t,kw['headers']['x-goog-api-key'])); return next(it)
        self.post.side_effect=enviar
    def test_separadores(self):
        with patch.object(config,'GEMINI_API_KEY',' a\n\n b, c; a \\n d\u200b '): self.assertEqual(g.claves(),['a','b','c','d'])
    def test_rotacion_intervalo(self):
        self.preparar(self.respuesta(429),self.respuesta(200),self.respuesta(200))
        with patch.object(g.random,'randint',side_effect=[190,270]):
            g.post('https://example.invalid/m:generateContent'); g.post('https://example.invalid/m:generateContent')
        self.assertEqual(self.llamadas,[(1000,'gratis'),(1190,'pago'),(1460,'gratis')])
    def test_misma_clave(self):
        self.preparar(self.respuesta(200),self.respuesta(200)); g.post('https://example.invalid/m'); g.post('https://example.invalid/m'); self.assertEqual(self.llamadas,[(1000,'gratis'),(1060,'gratis')])
    def test_error_modelo(self):
        self.preparar(self.respuesta(404)); self.assertEqual(g.post('https://example.invalid/m').status_code,404); self.assertEqual(len(self.llamadas),1)
    def test_bloqueos_y_avisos(self):
        r=self.respuesta(429,{'error':{'details':[{'retryDelay':'900s'}]}})
        self.preparar(r,r); self.assertEqual(g.post('https://example.invalid/m').status_code,429); self.assertEqual(g.post('https://example.invalid/m').status_code,429)
        self.assertEqual(len(self.llamadas),2); self.assertEqual(self.aviso.call_count,1)
    def test_modelos_independientes(self):
        self.preparar(self.respuesta(429),self.respuesta(200));
        with patch.object(config,'GEMINI_API_KEY','gratis'):
            g.post('https://example.invalid/m1'); self.assertEqual(g.post('https://example.invalid/m2').status_code,200)
    def test_retry_after(self):
        r=self.respuesta(503); r.headers={'Retry-After':'240'}; self.preparar(r,self.respuesta(200)); g.post('https://example.invalid/m'); g.post('https://example.invalid/m'); self.assertGreaterEqual(self.llamadas[1][0]-1000,240)
    def test_400_no_rotar(self):
        self.preparar(self.respuesta(400)); self.assertEqual(g.post('https://example.invalid/m').status_code,400); self.assertEqual(len(self.llamadas),1)

    def test_401_persistente_y_sin_avisos_repetidos(self):
        self.preparar(self.respuesta(401), self.respuesta(200), self.respuesta(200), self.respuesta(200))
        estado={}; g.vincular_estado(estado)
        g.post('https://example.invalid/m'); self.t+=4000
        g.post('https://example.invalid/m')
        g.vincular_estado(estado); g._avisados.clear()
        g.post('https://example.invalid/m')
        self.assertEqual([k for _,k in self.llamadas],['gratis','pago','pago','pago'])
        self.assertEqual(self.aviso.call_count,1)
        self.assertNotIn('gratis',str(estado))
    def test_clave_nueva_no_hereda_401(self):
        self.preparar(self.respuesta(401),self.respuesta(200),self.respuesta(200))
        estado={}; g.vincular_estado(estado); g.post('https://example.invalid/m')
        with patch.object(config,'GEMINI_API_KEY','nueva\npago'):
            g.vincular_estado(estado); g.post('https://example.invalid/m')
        self.assertEqual(self.llamadas[-1][1],'nueva')
    def test_cuota_persistente(self):
        self.preparar(self.respuesta(429,{'error':{'details':[{'retryDelay':'900s'}]}}),self.respuesta(200),self.respuesta(200))
        estado={}; g.vincular_estado(estado); g.post('https://example.invalid/m')
        g._pausas.clear(); g.vincular_estado(estado); g.post('https://example.invalid/m')
        self.assertEqual([k for _,k in self.llamadas],['gratis','pago','pago'])
