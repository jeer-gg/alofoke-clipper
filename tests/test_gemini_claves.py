import unittest
from unittest.mock import patch, Mock
from clipper import config, gemini_claves as g

class ClavesTests(unittest.TestCase):
    def setUp(self):
        g._pausas.clear()
        self.addCleanup(g._pausas.clear)

    @patch.object(config, 'GEMINI_API_KEY', 'gratis\npago')
    @patch('requests.post')
    def test_cambio_y_regreso(self, post):
        post.side_effect = [Mock(status_code=429), Mock(status_code=200), Mock(status_code=200), Mock(status_code=200)]
        with patch.object(g.time, 'monotonic', return_value=100):
            self.assertEqual(g.post('https://example.invalid').status_code, 200)
            g.post('https://example.invalid')
        with patch.object(g.time, 'monotonic', return_value=401):
            g.post('https://example.invalid')
        self.assertEqual([c.kwargs['headers']['x-goog-api-key'] for c in post.call_args_list], ['gratis','pago','pago','gratis'])

    @patch.object(config, 'GEMINI_API_KEY', 'gratis\npago')
    @patch('requests.post')
    def test_no_cambia_por_error_de_modelo(self, post):
        post.return_value = Mock(status_code=404)
        self.assertEqual(g.post('https://example.invalid').status_code, 404)
        self.assertEqual(post.call_count, 1)

    @patch.object(config, 'GEMINI_API_KEY', 'gratis\npago')
    @patch('requests.post')
    def test_ambas_agotadas(self, post):
        post.return_value = Mock(status_code=429)
        self.assertEqual(g.post('https://example.invalid').status_code, 429)
        self.assertEqual(g.post('https://example.invalid').status_code, 429)
        self.assertEqual(post.call_count, 2)

    def test_formatos(self):
        for valor in ['gratis pago tercera', 'gratis\n\npago\ntercera', 'gratis,pago;tercera', r'gratis\n\npago\r\ntercera', '  gratis\t pago\ntercera gratis  ', '\ufeffgratis\u200b pago tercera']:
            with self.subTest(valor=valor), patch.object(config, 'GEMINI_API_KEY', valor):
                self.assertEqual(g.claves(), ['gratis', 'pago', 'tercera'])

    @patch.object(config, 'GEMINI_API_KEY', r'gratis\nsegunda\npago')
    @patch('requests.post')
    def test_tres_claves(self, post):
        post.side_effect = [Mock(status_code=429), g.requests.exceptions.InvalidHeader('secreto ficticio'), Mock(status_code=200)]
        self.assertEqual(g.post('https://example.invalid', headers={'X-Goog-Api-Key':'no enviar'}).status_code, 200)
        self.assertEqual([c.kwargs['headers'] for c in post.call_args_list], [{'x-goog-api-key':k} for k in ['gratis','segunda','pago']])

    @patch.object(config, 'GEMINI_API_KEY', 'gratis pago')
    @patch('requests.post')
    def test_error_transporte_sin_secreto(self, post):
        post.side_effect = g.requests.ConnectionError('secreto ficticio')
        with self.assertRaisesRegex(g.requests.RequestException, '^Gemini: error de transporte$'):
            g.post('https://example.invalid')
