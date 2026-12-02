import unittest
from clipper import config, vestuario

class AvatarFijo(unittest.TestCase):
    def test_por_id(self):
        self.assertEqual(config.avatar_de({"id": "106609781069815"}, 0), 1)   # Pensan2: luna
        self.assertEqual(config.avatar_de({"id": "103738348001210"}, 1), 2)   # History Time: marco
        self.assertEqual(config.avatar_de({"id": "1445980195268914"}, 2), 3)  # La Casa por Dentro: mia
    def test_campo_avatar_y_respaldo(self):
        self.assertEqual(config.avatar_de({"id": "1", "avatar": "Mia"}, 0), 3)
        self.assertEqual(config.avatar_de({"id": "1"}, 2), 2)
        self.assertEqual(config.PERSONAJES, vestuario.PERSONAJES)
