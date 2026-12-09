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
- **Estado:** `VERIFIED`
- **Fecha:** `2026-12-09`
- **Ámbito:** `prism_deploy`
- **Entorno / Herramientas:** `Windows 11, Prism Launcher, Minecraft 26.3 Fabric, Controlify 3.5.3 + SDL3 (3.4.12 vs 3.4.14), JDK 25, sparky-mc v0.11.1`
- **Ocurrencias:** `1`
- **Regla Promovida:** `Ninguna`
- **Síntoma / Log Exacto:** Minecraft 26.3 deja de responder en Windows (AppHangB1 en javaw.exe 25.0.1.0) tras unos minutos de sesión aun sin grabación de Bandicam ni cargas MCP activas, obligando a reiniciar.
- **Trampa Semántica (Hipótesis Descartadas):** Atribuir los congelamientos actuales a Bandicam o exclusivamente a las inyecciones MCP, cuando ocurrieron cuelgues AppHangB1 en sesiones sin grabación y sin llamadas MCP activas (22:47 -> 22:50).
- **Causa Raíz:** 1) Deadlock nativo AppHangB1 (HangType 134217728) entre Controlify SDL3 (3.4.12 vs 3.4.14) y backend Windows gdk/GameInput en modo ventana al perder foco, incluso sin actividad MCP. 2) Heap limitado a 4096 MiB sin GC ZGC sobre mundo masivo de París. 3) Retención hasta 20x32768 SavedBlock en SparkyMcpBridge.undoStack + Block.UPDATE_ALL en lotes masivos.
- **Solución Determinista:** 1) En Prism instance.cfg activar OverrideEnv=true con Env={"SDL_JOYSTICK_GAMEINPUT":"0"} para forzar solo windows/XInput y eliminar el deadlock AppHangB1 + en controlify.json poner use_enhanced_steam_deck_driver=false. 2) Subir heap JVM a MinMemAlloc=2048 / MaxMemAlloc=8192 con JvmArgs=-XX:+UseZGC en Java 25. 3) En SparkyMcpBridge.java v0.11.1 limitar MAX_UNDO_BATCHES=6, omitir undo en lotes >4096 bloques (record_undo=false por defecto) y usar UPDATE_CLIENTS | UPDATE_KNOWN_SHAPE en lotes >2048 bloques para evitar tormenta de neighbor updates.
- **Evidencia de Verificación (Provenance):** Windows Event Log AppHangB1 (22:28:15, 22:47:02, 22:50:04 sig 99f0/7340), latest.log (SDL3 version mismatch + gdk/GameInput + XInput duplicado + Server thread standing on air), y compilación limpia gradlew.bat build (8s) + despliegue sparky-mc-0.11.1.jar. | Verificado (2026-12-10): Arranque 23:56 en latest.log confirmo SDL_JOYSTICK_GAMEINPUT=0 activo: unicamente Controller #SDL-1 windows/XInput conectado, cero gdk/GameInput, cero #SDL-2 duplicado, -Xmx8192m -XX:+UseZGC y cierre limpio a las 23:58:30.

---

## [MC-EP-020] Palais Hôtel de Ville 1.5:1 Fase 4B + ZGC 8GB verificado en vivo y trampa Qt QSettings Env en Prism
- **Estado:** `VERIFIED`
- **Fecha:** `2026-12-09`
- **Ámbito:** `prism_deploy`
- **Entorno / Herramientas:** `Windows 11, Prism Launcher, Minecraft 26.3 Fabric, sparky-mc v0.11.1, Java 25 ZGC 8192m, Python 3.13`
- **Ocurrencias:** `1`
- **Regla Promovida:** `Ninguna`
- **Síntoma / Log Exacto:** Tras reiniciar Prism con instance.cfg editado cerrado, Java 25 aplico -Xmx8192m y -XX:+UseZGC correctamente pero latest.log mantuvo SDL-1 gdk/GameInput; ademas en Fase 4B las caras Sur de pabellones de esquina mostraban bandas anchas al usar modulo sobre v en lugar de u.
- **Trampa Semántica (Hipótesis Descartadas):** Suponer que escribir Env={"SDL_JOYSTICK_GAMEINPUT":"0"} en instance.cfg equivale a variable de entorno activa en la JVM sin revisar latest.log, o que la coordenada de repeticion de fachada es constante por pabellon sin distinguir caras N/S vs E/W.
- **Causa Raíz:** Prism Launcher (Qt QSettings) no exporta Env={"KEY":"VAL"} sin comillas de objeto serializado Qt a la JVM hija, dejando gdk/GameInput activo pese a aplicar correctamente -Xmx8192m y -XX:+UseZGC; en geometria rotada (+4.56 deg), decidir el eje de vanos solo por u vs v rompia el ritmo en caras N/S de los pabellones de esquina.
- **Solución Determinista:** 1) Fijar SDL_JOYSTICK_GAMEINPUT=0 en variable de entorno de Usuario Windows ([Environment]::SetEnvironmentVariable) para herencia garantizada por Prism/SDL3 desde el siguiente arranque. 2) En build_phase4b_hotel_de_ville.py, usar un marco local UV rotado +4.56 deg sobre IGN[20], clasificar orientacion NS vs EW por cara exacta en cada pabellon/esquina (is_ns_face) para ritmo homogeneo de pilastras/hornacinas, validar 8/8 destinos con BFS 3D e inyectar en franjas X<=80 + save-all flush.
- **Evidencia de Verificación (Provenance):** Verificado en vivo: javaw.exe PID 468 con -XX:+UseZGC -Xms2048m -Xmx8192m; build_phase4b_hotel_de_ville.py --live envio 210,211 bloques + save-all flush OK; /mcp/read_blocks confirmo 5 hitos reales y screenshots/mcp_20261209_231442.png confirmo fachada, Beffroi y Horloge sin congelamientos.

---

## [MC-EP-022] Stall OpenGL RenderPearl (GlBuffer$Direct.map) y Ghost Window en MC 26.3 tras cargas masivas
- **Estado:** `PROVISIONAL`
- **Fecha:** `2026-12-10`
- **Ámbito:** `prism_deploy`
- **Entorno / Herramientas:** `Windows 11, NVIDIA RTX 5070 Ti, Minecraft 26.3 (RenderPearl OpenGL), Prism Launcher, mundo Paris_Monumental (~5M+ bloques inyectados)`
- **Ocurrencias:** `1`
- **Regla Promovida:** `Ninguna`
- **Síntoma / Log Exacto:** La ventana de Minecraft 26.3 aparece en blanco con reloj de arena y "No responde" en Windows tras inyectar Fases 5-6 y moverse por París, mientras HTTP /mcp/state y Server thread siguen vivos.
- **Trampa Semántica (Hipótesis Descartadas):** Confundir el Ghost Window blanco de Windows tras reconstruccion de chunks con el deadlock Controlify gdk/GameInput (ya eliminado en 23:56) o con caida del IntegratedServer (que respondia en HTTP y /mcp/state con normalidad).
- **Causa Raíz:** El motor grafico OpenGL de Minecraft 26.3 (com.mojang.renderpearl) combinando enableVsync:true, renderDistance:16 y reconstruccion masiva de chunks tras inyecciones MCP (>1.3M bloques) satura Render thread en mapeos sincronos GlBuffer$Direct.map + GL11C.glGetError; al tardar >5s por ciclo, Windows sustituye el HWND por Ghost Window blanca (No responde).
- **Solución Determinista:** Con Minecraft y Prism Launcher cerrados, ajustar en options.txt: enableVsync:false, maxFps:60, renderDistance:12 y simulationDistance:8 para eliminar stalls sincronos de OpenGL/VSync y reducir ~44% el volumen de reconstruccion de chunks tras inyecciones MCP masivas.
- **Evidencia de Verificación (Provenance):** Dos jstack en vivo sobre PID 17120 (00:41 y 00:45) mostraron Render thread consumiendo ~96% CPU atascado en GlBuffer$Direct.map -> clearGlErrors -> GL11C.glGetError con Server thread sano y options.txt en enableVsync:true, maxFps:120, renderDistance:16, simulationDistance:12. Fix aplicado con procesos cerrados; pendiente confirmar estabilidad en sesion de juego continua.
