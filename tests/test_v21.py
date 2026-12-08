import importlib, json, os, time, unittest
from datetime import datetime
from unittest import mock
from zoneinfo import ZoneInfo

def cargar(cuentas, clave='zk'):
    with mock.patch.dict(os.environ, {'TIKTOK_CUENTAS': json.dumps(cuentas), 'ZERNIO_API_KEY': clave}):
        from clipper import tiktok
        return importlib.reload(tiktok)

class Respuesta:
    def __init__(self, codigo, datos=None): self.status_code, self._d = codigo, datos or {}
    def json(self): return self._d

class TikTok(unittest.TestCase):
    def test_cuentas(self):
        t = cargar([{'nombre': 'TT1', 'usuario': '@uno', 'avatar': 'luna'}, {'usuario': 'dos', 'api_key': 'otra'}, {'nombre': 'mala'}])
        self.assertEqual([c['usuario'] for c in t.CUENTAS], ['uno', 'dos'])
        self.assertEqual(t.CUENTAS[1]['api_key'], 'otra')
        self.assertTrue(t.activo())
        self.assertFalse(cargar([]).activo())

    def test_cupo_y_horario(self):
        t = cargar([{'usuario': 'uno'}])
        c = t.CUENTAS[0]
        dia = datetime(2026, 12, 8, 12, 0, tzinfo=ZoneInfo('America/Santo_Domingo')).timestamp()
        noche = datetime(2026, 12, 8, 4, 0, tzinfo=ZoneInfo('America/Santo_Domingo')).timestamp()
        estado = {}
        self.assertTrue(t.puede_publicar(estado, c, dia))
        self.assertFalse(t.puede_publicar(estado, c, noche))
        estado['tiktok'][c['id']]['publicaciones'] = [dia - 3600]
        self.assertFalse(t.puede_publicar(estado, c, dia))           # menos de 2 h 30 min
        estado['tiktok'][c['id']]['publicaciones'] = [dia - 20000 - i for i in range(5)]
        self.assertFalse(t.puede_publicar(estado, c, dia))           # ya van 5 en 24 h

    def test_candidatos_largos_y_sin_repetir(self):
        t = cargar([{'usuario': 'uno'}])
        cola = [{'nombre': 'a', 'base_v7': True, 'duracion_real': 58}, {'nombre': 'b', 'base_v7': True, 'duracion_real': 35},
                {'nombre': 'c', 'base_v7': True, 'duracion_real': 66}]
        estado = {'tiktok_usados': ['c']}
        self.assertEqual([c['nombre'] for c in t.candidatos(cola, estado)], ['a'])

    def test_publicar_por_zernio(self):
        t = cargar([{'usuario': 'uno'}])
        c = t.CUENTAS[0]
        llamadas = []
        def post(url, **k):
            llamadas.append((url, k.get('json')))
            if url.endswith('/media/presign'):
                return Respuesta(200, {'uploadUrl': 'https://s/up', 'publicUrl': 'https://s/v.mp4'})
            return Respuesta(201, {'post': {'_id': 'p1', 'platforms': [{'platform': 'tiktok', 'status': 'published'}]}})
        get = mock.Mock(return_value=Respuesta(200, {'accounts': [{'platform': 'tiktok', 'username': 'uno', 'accountId': 'acc1'}]}))
        put = mock.Mock(return_value=Respuesta(200))
        import tempfile
        with tempfile.NamedTemporaryFile(suffix='.mp4') as f, \
             mock.patch('requests.post', side_effect=post), mock.patch('requests.get', get), mock.patch('requests.put', put):
            f.write(b'x' * 10); f.flush()
            self.assertEqual(t.publicar(f.name, 'texto', c), ('p1', 'published'))
        cuerpo = llamadas[-1][1]
        self.assertEqual(cuerpo['platforms'], [{'platform': 'tiktok', 'accountId': 'acc1'}])
        self.assertEqual(cuerpo['mediaItems'][0]['url'], 'https://s/v.mp4')
        self.assertTrue(cuerpo['tiktokSettings']['content_preview_confirmed'] and cuerpo['tiktokSettings']['express_consent_given'])
        self.assertTrue(cuerpo['publishNow'])

    def test_error_claro(self):
        t = cargar([{'usuario': 'uno', 'account_id': 'acc1'}])
        with mock.patch('requests.post', return_value=Respuesta(401, {'error': 'Invalid API key'})):
            with self.assertRaises(t.ErrorZernio):
                t.subir_video(__file__, t.CUENTAS[0])
