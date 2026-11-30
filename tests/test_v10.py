import unittest
from unittest.mock import patch
from clipper import evaluacion

class Evaluacion(unittest.TestCase):
    def setUp(self):
        self.c=[dict(titulo='A',puntaje=9,creado=900),dict(titulo='B',puntaje=9,creado=950)]
    def notas(self,a,b,rep=False):
        return [dict(id=i,**{k:v for k in evaluacion.PESOS},repetido_tema=rep and i==0) for i,v in enumerate([a,b])]
    def test_mejor_no_mas_reciente(self):
        with patch.object(evaluacion,'_consulta',return_value=self.notas(8,10)):
            c,n=evaluacion.seleccionar(self.c,[],{},1000)
        self.assertEqual(c['titulo'],'A'); self.assertGreater(n,99)
    def test_diversidad(self):
        with patch.object(evaluacion,'_consulta',return_value=[dict(id=i,**{k:9 for k in evaluacion.PESOS},repetido_tema=i==1) for i in range(2)]):
            self.assertEqual(evaluacion.seleccionar(self.c,[],{},1000)[0]['titulo'],'B')
    def test_respaldo(self):
        for r in (None,[],self.notas(11,9),[{'id':0},{'id':0}]):
            with patch.object(evaluacion,'_consulta',return_value=r):
                self.assertEqual(evaluacion.seleccionar(self.c,[],{},1000),(self.c[1],None))
    def test_unico(self):
        with patch.object(evaluacion,'_consulta') as m:
            self.assertEqual(evaluacion.seleccionar(self.c[:1],[],{},1000),(self.c[0],None)); m.assert_not_called()
