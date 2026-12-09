# Diario Episódico — `prism_deploy` (Mods_Minecraft (S.P.A.R.K.Y.))

Descubrimientos técnicos verificados y trampas semánticas del ámbito `prism_deploy`.

---

## [MC-EP-012] Desbloqueo de Entrada/Foco en Controlify 3.5.3 + inactivityFpsLimit en Minecraft 26.3
- **Estado:** `PROVISIONAL`
- **Fecha:** `2026-12-09`
- **Ámbito:** `prism_deploy`
- **Entorno / Herramientas:** `Minecraft Java 26.3 + Fabric 0.20.1 + Controlify 3.5.3 + Prism Launcher (Windows)`
- **Ocurrencias:** `1`
- **Regla Promovida:** `Ninguna`
- **Síntoma / Log Exacto:** Minecraft 26.3 parece congelarse al volver desde otra ventana: la pantalla sigue viva (jstack y /mcp/screenshot responden al instante), pero el jugador no puede mover ni girar la camara.
- **Trampa Semántica (Hipótesis Descartadas):** No confundir este bloqueo de entrada/foco con un cuelgue real de JVM o falta de RAM, ni editar options.txt mientras Minecraft esta abierto porque el juego lo sobrescribe al cerrarse.
- **Causa Raíz:** Controlify 3.5.3 detectaba a la vez SDL-1 (Xbox Wireless Adapter via gdk/GameInput) y SDL-2 (Xbox Controller via windows/XInput) con mixed_input=false, bloqueando la entrada de raton/teclado al recuperar foco; ademas inactivityFpsLimit="afk" en MC 26.3 reducia FPS/polling en segundo plano.
- **Solución Determinista:** Con Minecraft cerrado, establecer "mixed_input": true en config/controlify/controlify.json para permitir raton/teclado simultaneos sin bloqueo del mando, y cambiar inactivityFpsLimit:"afk" a inactivityFpsLimit:"minimized" en options.txt para evitar recorte de FPS/polling en segundo plano. Si tras Alt+Tab el cursor queda suelto con F3+P activo, pulsar Esc dos veces recaptura el puntero.
- **Evidencia de Verificación (Provenance):** jstack (Render thread +281ms y Server thread +156ms vivos en 2s), latest.log (SDL-1 gdk/GameInput + SDL-2 XInput duplicados), diag_freeze.png (7.8 MB vivo), y validacion JSON/options tras editar con javaw cerrado.

---

## [MC-EP-019] Deadlock Controlify SDL3 GameInput (AppHangB1) + tuning JVM ZGC 8GB y SparkyMcpBridge v0.11.1
- **Estado:** `PROVISIONAL`
- **Fecha:** `2026-12-09`
- **Ámbito:** `prism_deploy`
- **Entorno / Herramientas:** `Windows 11, Prism Launcher, Minecraft 26.3 Fabric, Controlify 3.5.3 + SDL3 (3.4.12 vs 3.4.14), JDK 25, sparky-mc v0.11.1`
- **Ocurrencias:** `1`
- **Regla Promovida:** `Ninguna`
- **Síntoma / Log Exacto:** Minecraft 26.3 deja de responder en Windows (AppHangB1 en javaw.exe 25.0.1.0) tras unos minutos de sesión aun sin grabación de Bandicam ni cargas MCP activas, obligando a reiniciar.
- **Trampa Semántica (Hipótesis Descartadas):** Atribuir los congelamientos actuales a Bandicam o exclusivamente a las inyecciones MCP, cuando ocurrieron cuelgues AppHangB1 en sesiones sin grabación y sin llamadas MCP activas (22:47 -> 22:50).
- **Causa Raíz:** 1) Deadlock nativo AppHangB1 (HangType 134217728) entre Controlify SDL3 (3.4.12 vs 3.4.14) y backend Windows gdk/GameInput en modo ventana al perder foco, incluso sin actividad MCP. 2) Heap limitado a 4096 MiB sin GC ZGC sobre mundo masivo de París. 3) Retención hasta 20x32768 SavedBlock en SparkyMcpBridge.undoStack + Block.UPDATE_ALL en lotes masivos.
- **Solución Determinista:** 1) En Prism instance.cfg activar OverrideEnv=true con Env={"SDL_JOYSTICK_GAMEINPUT":"0"} para forzar solo windows/XInput y eliminar el deadlock AppHangB1 + en controlify.json poner use_enhanced_steam_deck_driver=false. 2) Subir heap JVM a MinMemAlloc=2048 / MaxMemAlloc=8192 con JvmArgs=-XX:+UseZGC en Java 25. 3) En SparkyMcpBridge.java v0.11.1 limitar MAX_UNDO_BATCHES=6, omitir undo en lotes >4096 bloques (record_undo=false por defecto) y usar UPDATE_CLIENTS | UPDATE_KNOWN_SHAPE en lotes >2048 bloques para evitar tormenta de neighbor updates.
- **Evidencia de Verificación (Provenance):** Windows Event Log AppHangB1 (22:28:15, 22:47:02, 22:50:04 sig 99f0/7340), latest.log (SDL3 version mismatch + gdk/GameInput + XInput duplicado + Server thread standing on air), y compilación limpia gradlew.bat build (8s) + despliegue sparky-mc-0.11.1.jar.
