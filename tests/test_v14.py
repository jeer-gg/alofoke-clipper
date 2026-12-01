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
                self.assertEqual(len(plan),5)
                for h,m in plan:
                    t = fecha.replace(hour=h,minute=m)
                    self.assertIsNone(reparto.turno(t-timedelta(minutes=1),i))
                    self.assertIsNotNone(reparto.turno(t,i))
                    objetivos.append(h*60+m)
                minutos = [h*60+m for h,m in plan]
                self.assertTrue(all(b-a>=170 for a,b in zip(minutos,minutos[1:])))
                self.assertTrue(minutos[-1] < 23*60)
            objetivos.sort()
            self.assertEqual(len(objetivos),20)
            self.assertTrue(all(b-a>=30 for a,b in zip(objetivos,objetivos[1:])))
    def test_intervalos(self):
        t=200000
        estado={'paginas':{'a':{'publicaciones':[t-120*60]},'b':{'publicaciones':[t-29*60]}}}
        self.assertFalse(reparto.intervalo_permitido(estado,'a',t))
        estado['paginas']['b']['publicaciones']=[t-30*60]
        self.assertTrue(reparto.intervalo_permitido(estado,'a',t))
        estado['paginas']['a']['publicaciones']=[t-119*60]
        self.assertFalse(reparto.intervalo_permitido(estado,'a',t))
        self.assertFalse(reparto.intervalo_permitido(estado,'b',t))
