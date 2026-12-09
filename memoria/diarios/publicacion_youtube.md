# Diario Episódico — `publicacion_youtube` (Mods_Minecraft (S.P.A.R.K.Y.))

Descubrimientos técnicos verificados y trampas semánticas del ámbito `publicacion_youtube`.

---

## [MC-EP-018] YouTube Data API v3: cuello de botella httplib2 -> libcurl/Schannel y flujo de monetización/Borrador
- **Estado:** `VERIFIED`
- **Fecha:** `2026-12-09`
- **Ámbito:** `publicacion_youtube`
- **Entorno / Herramientas:** `Windows 11, Python 3.13, curl 8.22.0 (Schannel), YouTube Data API v3, C:\Users\educa\.gemini\tools\youtube_cli.py`
- **Ocurrencias:** `1`
- **Regla Promovida:** `Ninguna`
- **Síntoma / Log Exacto:** Subida de 1.31 GB a YouTube por google-api-python-client estancada a ~1.5 MB/s (~15 min) con log stdout vacío, y asistente de monetización/autoevaluación oculto al abrir YouTube Studio tras la subida API.
- **Trampa Semántica (Hipótesis Descartadas):** Asumir que la subida API estaba colgada porque el log de consola estaba vacío y que podía dejarse el vídeo en estado Borrador o configurar la publicidad/idoneidad mediante un parámetro de videos.insert.
- **Causa Raíz:** httplib2 + OpenSSL en Python sobre Windows limita la transferencia HTTPS en bloques secuenciales (~1.5 MB/s) y deja stdout bufferizado; además, YouTube Data API v3 videos.insert carece de estado Borrador (Draft) y de campos de monetización/idoneidad, cerrando el asistente inicial al crear el vídeo como unlisted/private.
- **Solución Determinista:** 1) Reemplazar MediaFileUpload (httplib2) en scripts/youtube_upload.py y ~/.gemini/tools/youtube_cli.py por sesión resumible en 2 fases (POST Location con requests + PUT streaming nativo con curl.exe -K - usando libcurl/Schannel y respaldo Content-Range). 2) Añadir subcomando --status <VIDEO_ID> para consultar processingStatus/definition antes de publicar. 3) Cuando se requiera el asistente de Borrador (monetización + autoevaluación), subir el MP4 por Studio en modo oculto y rellenar metadatos con youtube_cli.py update-video, o bien activar monetización tras subir API en https://studio.youtube.com/video/<ID>/monetization/ads.
- **Evidencia de Verificación (Provenance):** Subida verificada BHITWy0SF4w (1310.2 MB, PT21M23S, public/processed) y verificación exit_code=0 de youtube_upload.py --dry-run, --check-auth, --status BHITWy0SF4w y youtube_cli.py status --id BHITWy0SF4w.
