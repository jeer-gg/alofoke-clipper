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

## Dependencias y configuración
Python 3.11, FFmpeg, OpenCV, Whisper, Gemini o el selector alternativo configurado; SadTalker usa Python 3.8 aislado para comentarios animados. Las credenciales se gestionan mediante Secrets de GitHub, no van incluidas en este archivo. La fuente y el tamaño del segmento respetan `CANAL_LIVE_URL`, `DRIVE_CARPETA` y `SEGMENTO_SEG`. El valor por defecto del motor original es 600 segundos por segmento. La elección original conserva los reintentos y modelos alternativos; `GEMINI_MODELO` y `GEMINI_ALTERNATIVOS` permiten usar los modelos autorizados y disponibles para tu clave. Se conservan los reintentos originales de captura. La duración de la conversación puede estar entre 25 y 60 segundos, y el comentario nunca recorta la conversación por falta de espacio. La validación de congelamientos del editor original puede ajustar o rechazar tomas defectuosas. No se garantiza que las marcas de Whisper detecten todos los límites de frases.
