# V7 recuperación original

Base: último ZIP original aportado. `captura.py` y `elegir.py` sin modificaciones.

- Umbral 8/10; máximo 3 reservas por página en 24 h y una por ventana local.
- Página por orden de FB_PAGINAS: Nico 8/12/18; Luna 9/13/19; Marco 10/14/20; Mía 11/15/21.
- La selección y la edición de base no necesitan avatar. La composición final ocurre al publicar, con comentario opcional al final y alternativa silenciosa. El gancho ocupa cinco segundos justo encima del avatar.
- Candidatos nuevos: aviso de texto a Telegram; video final cuando se publica; en prueba se manda vista previa de Nico sin escribir la cola persistente.
- Ventanas de una hora, no minutos exactos; generar el avatar y analizar segmentos puede retrasar o saltar ventanas. No se garantiza llenar los cupos.
- El historial de publicaciones y los retratos existentes se conservan. Los clips anteriores que no tienen formato V7 no se publican con esta versión y se retiran según caducidad y reglas normales de la cola.
- Instala los archivos de código y retratos con el instalador V7; sustituye manualmente `.github/workflows/clipper.yml` con `clipper-v7.yml`. No cambies secretos.
- Crea o ajusta `ACTIVAR_PUBLICACION` a `0` antes de instalar. Ejecuta manualmente con `solo_prueba_avatar` desmarcado y `sin_publicar` marcado. Después de confirmar clips reales, pon la variable a `1` para los turnos automáticos. Para publicar manualmente desmarca `sin_publicar`.
- Las pruebas locales no comprueban llamadas reales a YouTube, Whisper, Gemini, SadTalker o Meta. Usa únicamente material con derechos/autorización. Un avatar silencioso no convierte material ajeno en original.


## Actualización audiovisual V8
Subir bot-completo-v8.zip y ejecutar el instalador V7 corregido indicando el nombre del ZIP, o usar el instalador incluido. No es necesario sustituir el flujo principal de V7. La animación local aproxima parpadeos y gestos con deformaciones suaves; usa retrato de respaldo si falla. Se mantiene el mismo modelo TTS con instrucciones expresivas. La composición usa recorte a sangre sin relleno; conserva proporciones, puede recortar el campo visual.
