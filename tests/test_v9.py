import unittest, time
from unittest.mock import patch
from main import Bot, fecha_captura
from clipper import config

class Reserva(unittest.TestCase):
    def test_reserva_100_mejores(self):
        b=Bot.__new__(Bot); b.estado={}; t=time.time()
        b.cola=[dict(nombre=str(i),puntaje=8+i/1000,creado=t) for i in range(105)]
        b.cola.append(dict(nombre='viejo',puntaje=10,creado=t-86401))
        with patch.object(config,'MODO_PRUEBA',True), patch.object(config,'MAX_COLA',100):
            b.podar_cola()
        self.assertEqual(len(b.cola),100)
        self.assertEqual(b.cola[0]['nombre'],'104')
        self.assertNotIn('viejo',[c['nombre'] for c in b.cola])
    def test_publicacion_desactivada_no_consume_reserva(self):
        b=Bot.__new__(Bot); b.cola=[{'nombre':'a'}]
        with patch.object(config,'MODO_PRUEBA',False), patch.object(config,'ACTIVAR_PUBLICACION',False), patch.object(b,'puede_publicar') as m:
            b.intentar_publicar(); m.assert_not_called()
        self.assertEqual(len(b.cola),1)
    def test_fecha_real_aproximada(self):
        with patch.object(config,'SEGMENTO_SEG',600):
            self.assertEqual(fecha_captura('seg_1000_abcdef12_0002.ts',40,10,5000),2230)
