import time, unittest
from clipper import aprendizaje as a, elegir

def clip(p, t, creado, titulo='x'):
    return {'puntaje':p,'titulo':titulo,'descripcion':t,'creado':creado,'inicio':0,'fin':30}

class Aprendizaje(unittest.TestCase):
    def test_orden(self):
        aj = {'tema:discusion': .5, 'tema:humor': -.5}
        pelea, risa = clip(8,'una pelea',2), clip(8,'risas',3)
        cola = sorted([risa, pelea], key=a.clave_cola(aj))
        self.assertIs(cola[0], pelea)            # mismo puntaje: gana lo aprendido
        diez = clip(10,'risas',1)
        self.assertIs(sorted([pelea, diez], key=a.clave_cola(aj))[0], diez)  # nunca salva uno flojo
    def test_pistas(self):
        ahora = time.time(); hist = []
        for i in range(30):
            pelea = i % 2 == 0
            hist.append({'pagina':'p','fecha':ahora-86400*2-i,'plays24':5000 if pelea else 50,'hora':10,
                         'titulo':('Pelea %d' if pelea else 'Risa %d') % i,
                         'rasgos':['tema:discusion' if pelea else 'tema:humor','duracion:25-39s']})
        txt = a.pistas({'historial_clips':hist},[{'id':'p'}],ahora)
        self.assertIn('discusiones', txt); self.assertIn('humor', txt); self.assertIn('Pelea', txt)
        self.assertEqual(a.pistas({},[{'id':'p'}],ahora), '')
    def test_prompt(self):
        elegir.PISTAS = 'PISTA DE PRUEBA'
        try: self.assertIn('PISTA DE PRUEBA', elegir._armar_prompt([], [], 600))
        finally: elegir.PISTAS = ''
        self.assertNotIn('PISTA DE PRUEBA', elegir._armar_prompt([], [], 600))
