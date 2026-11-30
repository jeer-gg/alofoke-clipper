import unittest
from unittest.mock import patch
from clipper import seguridad_comercial as s, config, elegir

class Seguridad(unittest.TestCase):
    def test_droga(self):
        self.assertEqual(s.motivo({'titulo':'ME OFRECIERON UN PUNTO DE DROGA'}),'drogas')
        self.assertEqual(s.motivo({'transcripcion':'Me ofrecieron cocaína'}),'drogas')
    def test_ordinario(self):
        self.assertIsNone(s.motivo({'titulo':'Cena de mil dólares','transcripcion':'Me dolía la cabeza y me fui a dormir'}))
    def test_otros(self):
        for t in ('Te voy a matar','Ganancias garantizadas','Apuestas deportivas','Sexo oral','Cura milagrosa'):
            self.assertIsNotNone(s.motivo({'titulo':t}))
    def test_dialogo(self):
        self.assertEqual(s.dialogo({'inicio':2,'fin':4},[{'inicio':0,'fin':5,'palabras':[{'inicio':0,'fin':1,'texto':'fuera'},{'inicio':2,'fin':3,'texto':'drogas'}]}]),'drogas')
    def test_no_publica_sin_revision(self):
        with patch.object(config,'GEMINI_API_KEY',''):
            self.assertIsNone(s.revisar({'transcripcion':'Hola amigos'}))
            self.assertIs(s.revisar({'titulo':'Drogas'}),False)
    def test_prompt(self):
        self.assertIn('narcotráfico',elegir._armar_prompt([],[],60))
