# Comentaristas virtuales V2

Conserva el workflow y los secretos existentes. Subir main.py, demo_avatar.py, AVATAR.md, clipper/avatar.py y los cuatro PNG de clipper/assets/. El resto del ZIP es la versión anterior sin cambios. No subir el ZIP ni sobrescribir .github. No requiere nuevas dependencias Python. Los PNG son ilustraciones 2.5D reutilizables, no modelos 3D reales.

## Voz y análisis
Usa GEMINI_API_KEY existente. Gemini genera comentarios a partir de transcripción Whisper y cinco imágenes del fragmento (no video completo). Gemini TTS usa por defecto gemini-2.5-flash-preview-tts; si el modelo no está disponible para tu clave, puedes establecer GEMINI_TTS_MODELO en el entorno del workflow con un modelo TTS compatible. No hay sustitución silenciosa con voz robótica: si falla la API, conserva el clip para reintentar. Cuota y acceso dependen de Google. No se garantiza acento dominicano perfecto.

## Personajes y horarios (República Dominicana)
Orden de FB_PAGINAS: Nico/Puck 8,12,18; Luna/Kore 9,13,19; Marco/Charon 10,14,20; Mía/Aoede 11,15,21. Máximo 3 por página y una publicación por franja de 60 min. Se genera el comentario al publicar para asignar la personalidad correcta y evitar llamadas TTS por clips descartados. Los clips antiguos ya renderizados se conservan y pueden publicarse con avatar anterior; los antiguos sin avatar se omiten como antes. Las franjas pueden perderse si no hay clips o falla el servicio.

## Render
FFmpeg y fuentes DejaVu siguen siendo requeridos. Rhubarb Lip Sync es opcional: si está instalado y en PATH se usan visemas fonéticos; si no, se anima por energía de audio. Las imágenes de los participantes no se envían como audio: se usa transcripción. Las reacciones son intervenciones antes (opcional) y al final, sin interrumpir el clip. El movimiento es de cabeza/cuerpo por capas, ojos, cejas y boca, no manos articuladas.

## Prueba
Desde el entorno con dependencias: `python demo_avatar.py --pagina 1` (requiere clave y consume cuota); repetir con 2,3,4. Para probar sin API, `python demo_avatar.py --pagina 1 --audio-prueba ruta.wav` usa un audio local de prueba. No publica nada. La captura original y el bloqueo de YouTube no se modifican. No ejecutar dos workflows simultáneamente. La originalidad y monetización dependen de Meta y de tener permisos de uso de los clips.

## Encuadre panorámico
El panel del avatar usa 720 × 384, recorte superior sin bandas laterales ni estiramiento. Se mantienen los retratos originales y la rotación diaria. El recorte prioriza cabeza y hombros; no añade contenido fuera de la fotografía.

Actualización v3: introducción opcional antes del clip, diálogo en un único tramo continuo y opinión final. No se inserta comentario intermedio. Se comprueban límites de frases con Whisper y se descartan candidatos que no caben completos.
