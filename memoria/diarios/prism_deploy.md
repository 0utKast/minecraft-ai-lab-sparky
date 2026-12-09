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
