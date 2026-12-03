import unittest
from unittest import mock
from clipper import seguridad_comercial as s

CLIP = {'titulo': 'Discusión en la cocina', 'descripcion': 'x', 'transcripcion': 'eso no fue lo que dijiste'}

class RevisorDeRespaldo(unittest.TestCase):
    def test_usa_codex_si_gemini_no_responde(self):
        with mock.patch.object(s, '_con_gemini', return_value=None), \
             mock.patch.object(s, '_con_codex', return_value=True) as codex, \
             mock.patch.object(s, '_con_openai', return_value=None) as openai:
            self.assertTrue(s.revisar(CLIP))
            codex.assert_called_once(); openai.assert_not_called()

    def test_usa_openai_al_final_y_respeta_rechazo(self):
        with mock.patch.object(s, '_con_gemini', return_value=None), \
             mock.patch.object(s, '_con_codex', return_value=None), \
             mock.patch.object(s, '_con_openai', return_value=False):
            self.assertFalse(s.revisar(CLIP))

    def test_ninguno_disponible(self):
        with mock.patch.object(s, '_con_gemini', return_value=None), \
             mock.patch.object(s, '_con_codex', return_value=None), \
             mock.patch.object(s, '_con_openai', return_value=None):
            self.assertIsNone(s.revisar(CLIP))

    def test_lee_json_con_texto_alrededor(self):
        self.assertTrue(s._apto('Listo:\n```json\n{"apto": true}\n```'))
        self.assertFalse(s._apto('{"apto":false}'))
