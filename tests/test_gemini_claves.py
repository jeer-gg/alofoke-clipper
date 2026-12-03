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
