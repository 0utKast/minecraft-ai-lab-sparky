# Diario Episódico — `fabric_mod` (Mods_Minecraft (S.P.A.R.K.Y.))

Descubrimientos técnicos verificados y trampas semánticas del ámbito `fabric_mod`.

---

## [MC-EP-003] APIs Cliente GUI, InputConstants, Screenshot, SignText y orden UseItemCallback en MC 26.3
- **Estado:** `VERIFIED`
- **Fecha:** `2026-12-09`
- **Ámbito:** `fabric_mod`
- **Entorno / Herramientas:** `Minecraft Java 26.3, Fabric Loader 0.20.1, Fabric API 0.169.0+26.3, Java 25 Temurin`
- **Ocurrencias:** `1`
- **Regla Promovida:** `Ninguna`
- **Síntoma / Log Exacto:** Errores de compilación Gradle en SparkyClientMod/SparkyCommandScreen y fallo silencioso al pulsar LT con el Comunicador en mano aunque /panel funcionaba.
- **Trampa Semántica (Hipótesis Descartadas):** Asumir nombres de Fabric 1.21.x (Screen.render, setScreen, GLFW.GLFW_KEY_K, ClientCommandManager) o devolver SUCCESS en el callback de servidor antes que el callback cliente.
- **Causa Raíz:** Minecraft 26.3 cambió firmas cliente (GuiGraphicsExtractor, setScreenAndShow, ClientCommands, GameRenderer.mainRenderTarget) y omitió org.lwjgl.glfw.GLFW del compile classpath; además un Listener de servidor registrado antes en UseItemCallback devolvía SUCCESS en cliente bloqueando la propagación.
- **Solución Determinista:** 1) Usar extractRenderState(GuiGraphicsExtractor, int, int, float), setScreenAndShow(Screen), KeyMappingHelper.registerKeyMapping(..., InputConstants.KEY_K, KeyMapping.Category.MISC), y ClientCommands.literal("panel"). 2) En KeyEvent usar InputConstants en lugar de org.lwjgl.glfw.GLFW. 3) En SparkyMod.UseItemCallback devolver InteractionResult.PASS en lado cliente (level.isClientSide()) para no cortar el evento antes que SparkyClientMod. 4) Captura de pantalla con mc.gameRenderer.mainRenderTarget() y Screenshot.takeScreenshot(RenderTarget, Consumer<NativeImage>); SignText con constructor de 4 args.
- **Evidencia de Verificación (Provenance):** Verificado con javap sobre minecraft-merged-7a85c54fc6-26.3.jar, compilación Gradle BUILD SUCCESSFUL (v0.9.0–v0.9.3) y prueba en vivo abriendo Panel de Mando con LT y /panel en Prism Launcher.

---

## [MC-EP-005] Terraformador v0.9.3: relleno estructural de simas y hundimientos (flatten_plot 24m + fill_chasm 32m)
- **Estado:** `VERIFIED`
- **Fecha:** `2026-12-09`
- **Ámbito:** `fabric_mod`
- **Entorno / Herramientas:** `SparkyShelterBuilder v0.9.3, Minecraft Java 26.3`
- **Ocurrencias:** `1`
- **Regla Promovida:** `Ninguna`
- **Síntoma / Log Exacto:** El [Dron Terraformador] aplanaba superficie pero dejaba abiertas o huecas las simas y hundimientos profundos del terreno.
- **Trampa Semántica (Hipótesis Descartadas):** Limitar el relleno a depth <= 4 para evitar colas infinitas sobre cuevas en lugar de sellar con un forjado estructural acotado (24–32 bloques) de piedra/tierra/césped que no cae por gravedad.
- **Causa Raíz:** La cola de nivelado anterior bajaba solo 4 bloques, se detenía al encontrar vegetación no sólida (hojas/kelp) y empezaba a radius+2 dejando grietas profundas huecas por debajo.
- **Solución Determinista:** 1) Crear isFillableVoid() que considera huecos aire, reemplazables, no sólidos y BlockTags.LEAVES (respetando bloques del jugador). 2) En buildFlattenQueue limpiar hasta dy=16..1 y rellenar de abajo arriba hasta 24 bloques (STONE bajo -2, DIRT en -1..-2, GRASS_BLOCK en 0) con anclaje radius+1. 3) Añadir modo dedicado fill_chasm / tryStartFillChasm hasta 32 bloques sin cortar colinas ni árboles, accesible en Panel/chat y /sparky rellenar.
- **Evidencia de Verificación (Provenance):** Compilado en sparky-mc-0.9.3.jar (BUILD SUCCESSFUL 7s), desplegado en Prism mods y verificado enrutamiento end-to-end con Qwen 4 (:8080 -> action='fill_chasm', amount=25).

---

## [MC-EP-017] Sociedad Viva de Villa Costera v0.11.0 (7 ciudadanos autonomos, TextDisplay 3D y puente /npc/chat)
- **Estado:** `VERIFIED`
- **Fecha:** `2026-12-09`
- **Ámbito:** `fabric_mod`
- **Entorno / Herramientas:** `Minecraft Java 26.3, Fabric Loader 0.20.1, Fabric API 0.169.0+26.3, JDK 25.0.5.1, Gradle 9.8.2, Loom 1.19.7`
- **Ocurrencias:** `1`
- **Regla Promovida:** `Ninguna`
- **Síntoma / Log Exacto:** Implementacion de Sociedad Viva de Villa Costera (v0.11.0) y fallo inicial de configuracion Gradle con Java 21 JVM.
- **Trampa Semántica (Hipótesis Descartadas):** Dejar activo el Brain vanilla de Villager hace que ignoren rutas custom entre barrios o cambien de profesion; ademas gradlew.bat falla con Fabric Loom 1.19.7 si JAVA_HOME apunta a Java 21 o si en PowerShell 5.1 se pasa -Dorg.gradle.java.home sin comillas.
- **Causa Raíz:** Los aldeanos vanilla no tienen agenda social coordinada entre barrios ni memoria episodica/dialogo; ademas, el shell por defecto invoca Java 21 si no se apunta JAVA_HOME a JDK 25 antes de ejecutar gradlew.bat.
- **Solución Determinista:** Crear SparkyVillageSociety.java con 7 ciudadanos persistentes con nombres/alias, Brain vanilla detenido (stopAll/removeAllBehaviors/clearMemories), grafo BFS de 25 waypoints verificados, bocadillos 3D (Display.TextDisplay), cadenas productivas, dialogos multi-turno con memoria episodica, asamblea /villa reunion, oleada /villa mercado, interaccion LT/proximidad/chat y puente generativo POST /npc/chat en sparky_brain + /mcp/society/* en SparkyMcpBridge y minecraft_mcp. Compilar Gradle especificando JAVA_HOME/PATH de JDK 25 (C:\Program Files\Eclipse Adoptium\jdk-25.0.5.10002-hotspot).
- **Evidencia de Verificación (Provenance):** .\gradlew.bat build --no-daemon (JAVA_HOME=jdk-25.0.5.10002-hotspot) -> BUILD SUCCESSFUL in 6s, generado sparky-mc-0.11.0.jar (1003167 bytes); py_compile + decide_npc_reply OK; pendientes pruebas en vivo tras cerrar MC 26.3 y sustituir sparky-mc-0.10.0.jar. | Verificado (2026-12-09): Verificado en ejecucion real en vivo sobre Minecraft Java 26.3 con sparky-mc-0.11.0.jar y confirmado en grabaciones Bandicam 4K (javaw 2026-12-09 18-34-28-613.mp4 y 18-37-38-902.mp4): bocadillos 3D Display.TextDisplay, dialogos autonomos de Elena, Don Aurelio, Lucas, Mateo, Sofia y Marta, interaccion LT/proximidad y asamblea en la Plaza Mayor funcionando correctamente.
