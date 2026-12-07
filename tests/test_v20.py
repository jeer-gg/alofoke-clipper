import json, unittest
from clipper import elegir

def resp(titulo):
    return json.dumps({'clips': [{'inicio': '00:10', 'fin': '00:45', 'titulo': titulo, 'descripcion': 'x', 'puntaje': 9}]})

class TitulosGenericos(unittest.TestCase):
    def test_descarta_genericos(self):
        for t in ('INTERACCIÓN DINÁMICA EN EL GRUPO', 'COREOGRAFÍA GRUPAL', 'ENTRADA Y DESFILE CON BANDA',
                  'MOMENTO DIVERTIDO EN LA COCINA', 'BAILAN EN LA SALA'):
            self.assertEqual(elegir.parsear(resp(t), 600), [], t)

    def test_conserva_los_que_funcionan(self):
        for t in ('SUPREMO LE RECLAMA A MANUEL POR PEDIRLE HUMILDAD', 'ADVIERTE QUE SI SE ACABA EL AMOR HAY QUE TERMINAR',
                  'DESCUBREN QUIEN MANDO LAS FLORES A ESCONDIDAS', 'DEFENDIÓ A LAS MELLAS A ESPALDAS DE LA CASA'):
            self.assertEqual(len(elegir.parsear(resp(t), 600)), 1, t)

    def test_prompt_lo_pide(self):
        p = elegir._armar_prompt([], [], 600)
        self.assertIn('PROHIBIDOS los títulos genéricos', p)
        self.assertIn('Descarta bailes', p)
