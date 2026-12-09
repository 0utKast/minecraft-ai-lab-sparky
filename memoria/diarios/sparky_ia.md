# Diario Episódico — `sparky_ia` (Mods_Minecraft (S.P.A.R.K.Y.))

Descubrimientos técnicos verificados y trampas semánticas del ámbito `sparky_ia`.

---

## [MC-EP-002] Arquitectura hibrida S.P.A.R.K.Y. v0.3.0 (Chat NLU + Ollama + Kokoro ONNX)
- **Estado:** `VERIFIED`
- **Fecha:** `2026-12-08`
- **Ámbito:** `sparky_ia`
- **Entorno / Herramientas:** `Minecraft 26.3 Fabric (Java 25), Ollama qwen2.5:7b, Kokoro ONNX (ef_dora), FastAPI/Uvicorn en NMS_Chispa .venv`
- **Ocurrencias:** `1`
- **Regla Promovida:** `Ninguna`
- **Síntoma / Log Exacto:** Integrar chat en lenguaje natural sin comandos /sparky con voz dinamica en espanol y ejecucion de acciones dentro de Minecraft.
- **Trampa Semántica (Hipótesis Descartadas):** Bloquear el hilo principal del servidor de Minecraft con HTTP sincrono o usar un timeout <= 15s para Ollama en frio provoca tirones o falsos fallos hacia el fallback.
- **Causa Raíz:** El arranque en frio de qwen2.5:7b puede superar 15s y un timeout corto hacia saltar el fallback; ademas sin regla explicita el LLM tendia a lanzar build_shelter ante simples preguntas sobre recursos.
- **Solución Determinista:** Usar arquitectura hibrida: ServerMessageEvents.CHAT_MESSAGE envia telemetria JSON por HttpClient asincrono a sparky_brain (FastAPI 127.0.0.1:8765 -> Ollama qwen2.5:7b con timeout >= 30s + warmup al iniciar -> Kokoro ONNX ef_dora via sounddevice) y vuelve al hilo del servidor con server.execute(...). Si el servidor Python no esta activo (connectTimeout 1200ms), cae al instante en SparkyLocalNlu con los 14 clips .ogg empaquetados en el JAR.
- **Evidencia de Verificación (Provenance):** Compilado sparky-mc-0.3.0.jar con exit_code 0 (775759 bytes), verificado jar tf con 14 .ogg + clases NLU/BrainClient, y pasado smoke test contra Kokoro (sr=24000, 72704 samples) y Ollama qwen2.5:7b en los 3 prompts de prueba. | Verificado (2026-12-08): Verificado en partida en vivo Prueba_Sparsky con Controlify Xbox y entrada de lenguaje natural; actualizada la arquitectura a v0.4.0 con SparkyWorldScanner, 5 construcciones, Undo, iluminacion y waypoints.

---

## [MC-EP-004] Ortografía española UTF-8 extrema a extremo y guardia TTS Kokoro (_restore_tts_spanish)
- **Estado:** `VERIFIED`
- **Fecha:** `2026-12-09`
- **Ámbito:** `sparky_ia`
- **Entorno / Herramientas:** `Windows PowerShell, Python FastAPI + Kokoro ONNX (:8765), Qwen4-35B-A3B llama-server (:8080), Java 25 UTF-8`
- **Ocurrencias:** `1`
- **Regla Promovida:** `Ninguna`
- **Síntoma / Log Exacto:** Kokoro TTS pronunciaba mal palabras en futuro o con ñ/tilde ("continuara", "lenador", "almacen") y el chat mostraba textos sin acentos.
- **Trampa Semántica (Hipótesis Descartadas):** Confiar únicamente en instrucciones del prompt o olvidar que las tablas normalizadas en SparkyLocalNlu/Brigadier deben permanecer en ASCII mientras los textos al usuario van en UTF-8 con tildes.
- **Causa Raíz:** El LLM local y cadenas históricas del mod emitían español sin tildes ni ñ; Kokoro ONNX lee exactamente la ortografía recibida desplazando sílabas tónicas ("continuara" en vez de "continuará"). Además faltaba encoding UTF-8 explícito en JavaCompile.
- **Solución Determinista:** 1) Forzar UTF-8 en JavaCompile (build.gradle), BodyPublishers/Handlers (SparkyBrainClient.java) y JSON/FastAPI (sparky_brain/server.py). 2) Incluir regla ortográfica estricta en SYSTEM_PROMPT para voz TTS y diccionario curado _TTS_ACCENT_MAP/_restore_tts_spanish dentro de _clean_speech_text() sobre /chat y /speak. 3) Reemplazar literales visibles Java con tildes/ñ conservando ASCII en comandos Brigadier, roleKeys y SparkyLocalNlu.
- **Evidencia de Verificación (Provenance):** Verificado con py_compile en server.py, prueba de _clean_speech_text y respuesta en vivo de Qwen 4 (:8080) generando tildes/ñ reales, más Gradle BUILD SUCCESSFUL v0.9.3.
