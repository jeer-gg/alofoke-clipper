import unittest
from clipper import encuadre as e

FPS = 30
def muestras(caras_fn, segundos=10):
    salto = round(FPS * e.PASO)
    out = []
    for n in range(0, segundos * FPS, salto):
        caras, act = caras_fn(n / FPS)
        out.append({'n': n, 'caras': caras, 'actividad': act})
    return out

IZQ, DER = (350, 150, 270, 270), (1300, 150, 290, 290)

class CortesPorHablante(unittest.TestCase):
    def plan(self, m, cortes=(0,), total=300):
        tramos, res = e.plan(m, list(cortes), total, 1920, 1080, FPS, 1080/1344)
        return [(round(a / FPS, 1), round(x)) for a, x, _, _ in tramos], res

    def test_corta_al_que_habla(self):
        habla = lambda t: 0 if t < 3.5 or t >= 7 else 1
        m = muestras(lambda t: ([IZQ, DER], [1.0, 0.0] if habla(t) == 0 else [0.0, 1.0]))
        tramos, res = self.plan(m)
        self.assertEqual(res['cortes_hablante'], 2)
        self.assertEqual([x for _, x in tramos], [485, 1445, 485])
        self.assertTrue(3.2 <= tramos[1][0] <= 3.9 and 6.8 <= tramos[2][0] <= 7.5)

    def test_sin_cortes_si_caben_juntos(self):
        cerca = (700, 150, 270, 270)
        m = muestras(lambda t: ([IZQ, cerca], [1.0, 0.0] if t < 5 else [0.0, 1.0]))
        tramos, res = self.plan(m)
        self.assertEqual(res['cortes_hablante'], 0)
        self.assertEqual(len(tramos), 1)

    def test_una_persona_plano_fijo(self):
        m = muestras(lambda t: ([DER], [1.0]))
        tramos, res = self.plan(m)
        self.assertEqual(tramos, [(0.0, 1445)])

    def test_no_corta_por_ruido_breve(self):
        # La otra persona mueve la boca medio segundo: no basta para cortar.
        m = muestras(lambda t: ([IZQ, DER], [0.0, 1.0] if 4 <= t < 4.4 else [1.0, 0.0]))
        tramos, res = self.plan(m)
        self.assertEqual(res['cortes_hablante'], 0)

    def test_plano_minimo(self):
        m = muestras(lambda t: ([IZQ, DER], [1.0, 0.0] if int(t * 1.25) % 2 == 0 else [0.0, 1.0]))
        tramos, _ = self.plan(m)
        for (a, _), (b, _) in zip(tramos, tramos[1:]):
            self.assertGreaterEqual(b - a, e.MIN_PLANO - .05)

    def test_respeta_cortes_de_camara(self):
        m = muestras(lambda t: ([IZQ], [1.0]) if t < 5 else ([DER], [1.0]))
        tramos, res = self.plan(m, cortes=(0, 150))
        self.assertEqual(tramos, [(0.0, 485), (5.0, 1445)])
        self.assertEqual(res['planos'], 2)

    def test_sin_caras_no_persigue_movimiento(self):
        m = muestras(lambda t: ([], []))
        tramos, _ = self.plan(m)
        self.assertEqual(tramos, [(0.0, 960)])

    def test_recorte_altura_completa(self):
        m = muestras(lambda t: ([IZQ], [1.0]))
        tramos, _ = e.plan(m, [0], 300, 1920, 1080, FPS, 1080/1344)
        self.assertEqual(round(tramos[0][3]), 1080)  # no amplía más de la cuenta
