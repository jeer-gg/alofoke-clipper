from clipper.avatar import render
import argparse, tempfile
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--pagina',type=int,choices=range(1,5),default=1);p.add_argument('--audio-prueba');p.add_argument('--salida',default='demo_avatar.mp4');a=p.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        render('Una discusión no se gana hablando más fuerte. Escuchar primero puede cambiar el resultado.', 'pensativo',a.salida,tmp,a.pagina-1,a.audio_prueba)
