import unittest
from datetime import datetime, timedelta
from clipper import reparto

class HorariosDinamicos(unittest.TestCase):
    def test_plan(self):
        d = datetime(2026,11,30)
        for n in range(365):
            fecha = d + timedelta(days=n)
            objetivos = []
            for i in range(4):
                plan = reparto.horarios_dia(fecha,i)
                self.assertEqual(plan,reparto.horarios_dia(fecha,i))
                self.assertEqual(len(plan),3)
                anterior = reparto.horarios_dia(fecha-timedelta(days=1),i)
                for (h,m),(_,prev) in zip(plan,anterior):
                    self.assertTrue(5<=m<=35)
                    self.assertNotEqual(m,prev)
                    self.assertIsNone(reparto.turno(fecha.replace(hour=h,minute=m-1),i))
                    self.assertEqual(reparto.turno(fecha.replace(hour=h,minute=m),i),f'{fecha.date()}:{h*60}')
                    objetivos.append(h*60+m)
                minutos = [h*60+m for h,m in plan]
                self.assertTrue(all(b-a>=180 for a,b in zip(minutos,minutos[1:])))
            objetivos.sort()
            self.assertTrue(all(b-a>=30 for a,b in zip(objetivos,objetivos[1:])))
    def test_intervalos(self):
        t=200000
        estado={'paginas':{'a':{'publicaciones':[t-180*60]},'b':{'publicaciones':[t-29*60]}}}
        self.assertFalse(reparto.intervalo_permitido(estado,'a',t))
        estado['paginas']['b']['publicaciones']=[t-30*60]
        self.assertTrue(reparto.intervalo_permitido(estado,'a',t))
        estado['paginas']['a']['publicaciones']=[t-179*60]
        self.assertFalse(reparto.intervalo_permitido(estado,'a',t))
        self.assertFalse(reparto.intervalo_permitido(estado,'b',t))
