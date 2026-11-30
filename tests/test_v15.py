import unittest
from unittest.mock import patch

from clipper import avatar, elegir


class AportaValor(unittest.TestCase):
    def test_prompt_pide_contexto(self):
        p = elegir._armar_prompt([], [], 600)
        self.assertIn('"contexto"', p)
        self.assertIn("No describas el video", p)

    def test_parsear_conserva_contexto(self):
        r = elegir.parsear('{"clips":[{"inicio":"00:10","fin":"00:40","titulo":"JURO QUE NO",'
                           '"descripcion":"x","contexto":"A las 03:10 dijo que nunca la nominaria",'
                           '"puntaje":9}]}', 600)
        self.assertEqual(r[0]["contexto"], "A las 03:10 dijo que nunca la nominaria")

    def test_contexto_llega_al_avatar(self):
        enviado = {}

        def falso(modelo, partes, generation):
            enviado["texto"] = partes[0]["text"]
            return [{"text": '{"publicar":true,"intro":"Ayer juro que no la nominaba",'
                             '"opinion":"Si la nomina ahora pierde su alianza con el grupo de la cocina",'
                             '"emocion":"serio"}'}]

        clip = {"inicio": 0, "fin": 30, "transcripcion": "no la voy a nominar",
                "contexto": "A las 03:10 dijo que nunca la nominaria"}
        with patch.object(avatar, "consulta", side_effect=falso):
            g = avatar.guion(clip)
        self.assertIn("nunca la nominaria", enviado["texto"])
        self.assertIn("Prohibido narrar", enviado["texto"])
        self.assertEqual(g["intro"], "Ayer juro que no la nominaba")


if __name__ == "__main__":
    unittest.main()
