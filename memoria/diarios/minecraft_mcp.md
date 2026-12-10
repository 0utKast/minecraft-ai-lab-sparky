# Diario Episódico — `minecraft_mcp` (Mods_Minecraft (S.P.A.R.K.Y.))

Descubrimientos técnicos verificados y trampas semánticas del ámbito `minecraft_mcp`.

---

## [MC-EP-006] Infraestructura Minecraft MCP v0.10.0: Puente HTTP nativo (:8766) + Servidor minecraft_sparky (15 tools) + motor auxiliar 3D
- **Estado:** `VERIFIED`
- **Fecha:** `2026-12-09`
- **Ámbito:** `minecraft_mcp`
- **Entorno / Herramientas:** `Minecraft Java 26.3 + Fabric 0.20.1 + Java 25 + Python 3.13 + Antigravity MCP Stdio`
- **Ocurrencias:** `1`
- **Regla Promovida:** `Ninguna`
- **Síntoma / Log Exacto:** Antigravity solo podía operar sobre el código fuente pero no leer topografía, construir geometría, capturar vista ni dirigir a S.P.A.R.K.Y. en vivo vía MCP.
- **Trampa Semántica (Hipótesis Descartadas):** Depender de RCON externo (sin telemetría rica ni capturas de cámara) o usar MinecraftClient/Player con métodos obsoletos de 1.21 en lugar de HttpServer nativo de Java 25 + BlockStateParser + SignText + Screenshot.takeScreenshot.
- **Causa Raíz:** Faltaba un servidor HTTP local embebido en SparkyMod y un servidor MCP Python con herramientas auxiliares de geometría, topografía y voxelización para cerrar el bucle de observación-diseño-captura desde Antigravity.
- **Solución Determinista:** 1) SparkyMcpBridge (com.sun.net.httpserver.HttpServer en 127.0.0.1:8766) con 11 endpoints HTTP/JSON (/mcp/health, /mcp/state, /mcp/heightmap, /mcp/read_blocks, /mcp/set_blocks, /mcp/undo, /mcp/command, /mcp/teleport, /mcp/sign, /mcp/sparky_order, /mcp/screenshot) + SparkyClientMod.registerScreenshotHandler. 2) Servidor MCP Stdio Python 3.13 (minecraft_mcp/server.py + mc_bridge.py + geometry.py) registrado como 'minecraft_sparky' en C:\Users\educa\.gemini\config\mcp_config.json con 15 herramientas (incluyendo primitivas arquitectónicas, mapa PNG topográfico, blueprints rotables y voxelizador .obj).
- **Evidencia de Verificación (Provenance):** BUILD SUCCESSFUL (sparky-mc-0.10.0.jar, 957551 bytes desplegado en Prism mods/), py_compile + protocolo Stdio JSON-RPC (15 tools mc_*) + tests de geometry.py (expand_primitives 432 bloques, render_heightmap_png, build_terrain_path 214, voxelize_obj 264) en verde. Pendiente prueba en vivo tras recargar MCP y entrar al mundo.

---

## [MC-EP-007] Pipeline Blender 5.3 OBJ+MTL -> Voxelizador Multicolor -> Minecraft MCP en vivo
- **Estado:** `VERIFIED`
- **Fecha:** `2026-12-09`
- **Ámbito:** `minecraft_mcp`
- **Entorno / Herramientas:** `Blender 5.3.0 + Python 3.13 + Minecraft 26.3 MCP (:8766)`
- **Ocurrencias:** `1`
- **Regla Promovida:** `Ninguna`
- **Síntoma / Log Exacto:** Al querer importar modelos 3D vistosos desde Blender 5.3 hacia Minecraft hacía falta conservar múltiples materiales/colores y centrar la base del modelo sobre su plataforma.
- **Trampa Semántica (Hipótesis Descartadas):** Asumir que hull_obj.data.materials soporta list.extend() en Blender 5.3 o asumir que un .obj exportado viene centrado en XZ y con su base colocada en el origen del solar sin center_xz=True.
- **Causa Raíz:** La versión inicial de voxelize_obj aplicaba un único bloque monocromo ignorando .mtl, y los vértices OBJ sin centrar XZ quedaban desplazados de su base respecto al ancla.
- **Solución Determinista:** 1) Ampliado voxelize_obj en minecraft_mcp/geometry.py con _parse_mtl_colors (soporte de materiales mc_<bloque> directos y mapeo RGB/emissive contra _MC_COLOR_PALETTE de 29 bloques), center_xz y rotación Y. 2) Script scripts/generate_demo_objs_blender.py ejecutado en Blender 5.3.0 headless exportando .obj+.mtl triangulado con up_axis='Y' (recordatorio: bpy_prop_collection no tiene .extend, usar append). 3) Plataforma 19x19 + Cohete Retro 3D de 28 bloques (1034 vóxeles multicolor) + blueprint cohete_retro.json colocados en vivo vía MCP.
- **Evidencia de Verificación (Provenance):** Blender 5.3 exportó cohete_retro.obj + suzanne_dorada.obj; voxelize_obj generó 1034 bloques en 6 materiales; /mcp/set_blocks colocó los 1034 bloques en vivo (undo_depth=5), mc_save_blueprint guardó cohete_retro.json y mc_capture_view capturó mcp_20261209_155729.png.

---

## [MC-EP-008] Pipeline Fallout 4 NIF + DDS -> Blender PyNifly -> Voxelizador UV -> Minecraft MCP (Catedral V13)
- **Estado:** `VERIFIED`
- **Fecha:** `2026-12-09`
- **Ámbito:** `minecraft_mcp`
- **Entorno / Herramientas:** `Fallout 4 NIF + Blender 5.3 + PyNifly 30.2.0 + Pillow DDS + Minecraft 26.3 MCP (:8766)`
- **Ocurrencias:** `1`
- **Regla Promovida:** `Ninguna`
- **Síntoma / Log Exacto:** Necesidad de importar monumentos reales de Fallout 4 (.nif + .dds) creados en Blender hacia Minecraft preservando mallas limpias y detalles de textura UV.
- **Trampa Semántica (Hipótesis Descartadas):** Llamar bpy.ops.wm.read_factory_settings(use_empty=True) antes de importar NIF (descargaría PyNifly) o intentar image.save() sobre un .dds recién cargado en Blender sin evaluar píxeles antes; convertir .dds->.png previamente con Pillow evita el fallo. También dividir mc_build_primitives si clear + relleno supera 32768 bloques.
- **Causa Raíz:** Los activos reales de Mods_Fallout están en formato .nif con texturas .dds y nodos físicos bhkPhysicsSystem; sin limpieza de colisiones ni muestreo UV de map_Kd se perdían el rosetón policromado y las proporciones limpias.
- **Solución Determinista:** 1) Ampliado minecraft_mcp/geometry.py (_parse_mtl_full + voxelize_obj) para leer coordenadas UV (vt) y texturas map_Kd con Pillow/NumPy mapeando cada píxel al bloque más cercano de _MC_COLOR_PALETTE. 2) Script scripts/import_fo4_nif_to_obj.py ejecutado en Blender 5.3 + PyNifly 30.2.0: convierte DDS->PNG vía Pillow (evita image without data en Blender sin evaluar), elimina colisiones bhkPhysicsSystem, asigna materiales mc_* + textura UV del rosetón y exporta v13_cathedral.obj+.mtl (up_axis='Y', forward_axis='NEGATIVE_Z'). 3) Desplegada Catedral Gótica de 36 bloques (6055 bloques + acrópolis escalonada + escalinata + cartel + blueprint v13_cathedral.json) en (46, 70, -312).
- **Evidencia de Verificación (Provenance):** Importación exitosa de V13CathedralMonument.nif + cathedralstone_d.dds -> v13_cathedral.obj (6053/6055 vóxeles), basamento 20439 + escalinata 99 + balizas 22 colocados en vivo, blueprint guardado en blueprints/v13_cathedral.json y captura verificada visualmente en mcp_20261209_160912.png.

---

## [MC-EP-009] Proyecto Villa Costera Fase 1: Esculpido 3D en Blender 5.3 + Inyección geológica multiestrato en Minecraft
- **Estado:** `VERIFIED`
- **Fecha:** `2026-12-09`
- **Ámbito:** `minecraft_mcp`
- **Entorno / Herramientas:** `Blender 5.3 + Python 3.13 + Minecraft 26.3 MCP (:8766)`
- **Ocurrencias:** `1`
- **Regla Promovida:** `Ninguna`
- **Síntoma / Log Exacto:** Necesidad de crear una isla/península costera coherente en una zona virgen frente al mar con relieve 3D personalizado, puerto protegido, terrazas y plaza elevada.
- **Trampa Semántica (Hipótesis Descartadas):** Usar métricas L-infinity cuadradas para terrazas urbanas (produce pads rectangulares antinaturales en el mapa) o inyectar columnas hasta Y=45 (excede lotes innecesarios); usar superelipses + sello sólido hasta min(58, min_vecino-2) da curvas orgánicas y cero huecos en 7 lotes.
- **Causa Raíz:** Construir sobre terrenos aleatorios dispersos genera incoherencia espacial; esculpir primero el relieve costero en Blender 5.3 permite diseñar barrios, puerto, faro y edificios en contexto real sobre un maestro 3D compartido.
- **Solución Determinista:** 1) Elegida zona oceánica virgen en (180, -90) tras asegurar al jugador con balsa y mc_scan_terrain (9384/9409 agua). 2) Creado villa_costera/generate_coastal_terrain.py para Blender 5.3 (exporta villa_costera_terrain.blend, .obj/.mtl y terrain_plan.json de 112x112 con bahía en media luna, Cabo del Faro, Espigón, Cala de Arena, Paseo del Puerto, 2 barrios en anfiteatro con superelipses orgánicas, Plaza Mayor Y=75 y cresta norte con fBM). 3) villa_costera/inject_terrain.py renderiza zoning_map.png e inyecta 128.909 bloques en 7 lotes de 20k con geología estratificada (arena/grava submarina, acantilados andesita/piedra/musgo, sellado sólido anti-huecos y pinos costeros).
- **Evidencia de Verificación (Provenance):** Inyección completa 7/7 lotes (128.909 bloques), mapa zoning_map.png generado e inspeccionado, y 2 capturas en vivo verificadas visualmente: villa_costera_aerea.png y villa_costera_plaza.png con transición orgánica al océano.

---

## [MC-EP-010] Pipeline Blender 5.3 -> Voxelizacion Exacta mc_* y Construccion Progresiva en Oleadas (Villa Costera Fase 2)
- **Estado:** `VERIFIED`
- **Fecha:** `2026-12-09`
- **Ámbito:** `minecraft_mcp`
- **Entorno / Herramientas:** `Blender 5.3.0 headless + Python 3.13 + Minecraft 26.3 (SparkyMcpBridge 127.0.0.1:8766)`
- **Ocurrencias:** `1`
- **Regla Promovida:** `Ninguna`
- **Síntoma / Log Exacto:** Necesidad de construir el puerto, faro y barcos de Villa Costera (Fase 2) en Blender 5.3 con estetica escultorica no cubica, sin colisiones y por oleadas en directo mientras el usuario graba en 4K.
- **Trampa Semántica (Hipótesis Descartadas):** No asumir que hollow=True respeta luces interiores detras de cristal cerrado ni que los barcos quedan naturales alineados a los ejes X/Z de Minecraft; tampoco usar request_json(..., method='GET') porque mc_bridge.request_json usa payload=None para GET.
- **Causa Raíz:** En Blender 5.3 Matrix carece de .Euler() (usar Euler(r,'XYZ').to_matrix().to_4x4()); ademas hollow=True borra nucleos luminosos interiores (fresnel) rodeados por cristal cerrado y cubiertas anchas sobrescriben bandas laterales de borda si se exportan despues.
- **Solución Determinista:** Usar materiales Blender nombrados exactamente mc_<block_id> (resueltos sin aproximacion RGB en geometry.py), ordenar mallas base antes que detalles en OBJ, aplicar rotacion diagonal organica en Blender (Euler(...).to_matrix().to_4x4()), usar hollow=False en velas/barcos estancos (o reinyectar nucleo sea_lantern/glowstone si hollow=True en el faro), validar colisiones y siluetas con phase2_preview.png en --dry-run, y transmitir en directo por franjas Y ascendentes en modo --live.
- **Evidencia de Verificación (Provenance):** villa_costera/generate_phase2_maritime_blender.py (5 .obj/.mtl sin errores) + villa_costera/build_phase2_harbor.py --dry-run (colisiones=0, phase2_preview.png validado) + --live --wave-delay 1.0 (exit_code=0, 7428 bloques en 18s sobre MC 26.3).

---

## [MC-EP-011] Ampliacion Multi-Escala de Flota Naval (Villa Costera: 7 Barcos Coherentes sin Colisiones)
- **Estado:** `VERIFIED`
- **Fecha:** `2026-12-09`
- **Ámbito:** `minecraft_mcp`
- **Entorno / Herramientas:** `Blender 5.3.0 headless + Python 3.13 + Minecraft 26.3 (SparkyMcpBridge 127.0.0.1:8766)`
- **Ocurrencias:** `1`
- **Regla Promovida:** `Ninguna`
- **Síntoma / Log Exacto:** Ampliacion de la flota de Villa Costera con 5 embarcaciones nuevas de 4 escalas (chalupa, falucho, balandro, bonitero y gran mercante costero) flotando a Y=62 sin colisiones con los 2 barcos previos ni con muelles o arrecifes.
- **Trampa Semántica (Hipótesis Descartadas):** No asumir espacio libre cerca de la cala norte/arrecife sur sin comprobar todos los bloques voxelizados contra el terrain_plan y los blueprints existentes; recordar que voxelize_obj escala segun (target_height - 1)/mesh_height.
- **Causa Raíz:** Un casco grande o embarcacion cercana a cala poco profunda puede rozar arrecifes o muelles si no se valida cada bloque contra el mapa de alturas y los barcos ya construidos; al ajustar anclas tras la primera comprobacion offline se garantiza 0 solapamientos.
- **Solución Determinista:** Escalar la altura exacta del modelo Blender a (target_height - 1) para obtener factor 1.0 exacto en voxelize_obj y clavar las lineas de flotacion (Y=62); validar siempre colisiones contra terrain_plan.json extendido a mar abierto, muelles y barcos previos antes de enviar en directo por oleadas sin mover la camara.
- **Evidencia de Verificación (Provenance):** villa_costera/generate_phase2_fleet_blender.py (5 .obj/.mtl exportados) + villa_costera/build_phase2_fleet.py --dry-run (colisiones=0, phase2_fleet_preview.png verificado) + --live --wave-delay 0.8 (exit_code=0, 4017 bloques en 15s).

---

## [MC-EP-013] Arquitectura Civica Escultorica en Blender 5.3 + Plaza Mayor Monumental (Villa Costera Fase 3)
- **Estado:** `VERIFIED`
- **Fecha:** `2026-12-09`
- **Ámbito:** `minecraft_mcp`
- **Entorno / Herramientas:** `Blender 5.3.0 headless + Python 3.13 + Minecraft 26.3 (SparkyMcpBridge 127.0.0.1:8766)`
- **Ocurrencias:** `1`
- **Regla Promovida:** `Ninguna`
- **Síntoma / Log Exacto:** Construccion en directo por oleadas de la Fase 3 de Villa Costera (Explanada Plaza Mayor, Gran Escalinata Monumental, Arco-Mirador, Fuente Rosa de los Vientos, Ayuntamiento Costero e Iglesia Santa Maria del Mar).
- **Trampa Semántica (Hipótesis Descartadas):** No construir soportales en el mismo material que el muro trasero ni colocar un arco sobre escalera sin validar qué columnas quedan despejadas entre los antepechos.
- **Causa Raíz:** Sin contraste entre pilares frontales y muro trasero del soportal los arcos se funden al voxelizar, y una anchura justa del arco-mirador puede invadir los laterales transitables de la escalera si no se valida el hueco central en --dry-run.
- **Solución Determinista:** Separar contraste cromático de soportales (pilares/arcos en stone_bricks delante de muro retranqueado en smooth_sandstone), verificar luz interior mínima de paso bajo el Arco-Mirador sobre la escalinata (X=179..183 despejados), mantener toda la urbanización estrictamente en Z<=-91 para no alterar el Paseo Marítimo de Fase 2, y consolidar con save-all tras terminar el modo --live.
- **Evidencia de Verificación (Provenance):** villa_costera/generate_phase3_plaza_blender.py (4 .obj/.mtl sin errores) + villa_costera/build_phase3_plaza.py --dry-run (0 solapamientos, phase3_preview.png validado) + --live --wave-delay 0.9 (17220 bloques en 18s) + save-all {"ok":true}.

---

## [MC-EP-014] Gran Plaza Mayor Abierta en U Verificada por BFS Peatonal (Villa Costera Fase 3 v2)
- **Estado:** `VERIFIED`
- **Fecha:** `2026-12-09`
- **Ámbito:** `minecraft_mcp`
- **Entorno / Herramientas:** `Blender 5.3.0 headless + Python 3.13 + Minecraft 26.3 (SparkyMcpBridge 127.0.0.1:8766)`
- **Ocurrencias:** `1`
- **Regla Promovida:** `Ninguna`
- **Síntoma / Log Exacto:** Rediseño completo de la Plaza Mayor de Villa Costera (Fase 3 v2) tras analizar el video de Bandicam: sustituye la explanada estrecha previa por una Gran Plaza Abierta en U de 57x29 (1229 bloques transitables) con Iglesia, Ayuntamiento y Lonja porticados y Fuente ligera.
- **Trampa Semántica (Hipótesis Descartadas):** No validar solo colisiones entre bounding boxes: es imprescindible ejecutar un BFS peatonal 3D sobre Y=75..77 en --dry-run para garantizar plazas amplias realmente recorribles e interiores accesibles a pie.
- **Causa Raíz:** Una explanada estrecha (37x21) con edificio + fuente de muro de 2 bloques + cartel en el eje central de la escalera apelotonaba el espacio y bloqueaba la circulacion a pie del jugador.
- **Solución Determinista:** Disenar plazas civicas con arquitectura abierta en U alrededor de gran explanada (>=57x29), portadas y soportales sin losa de suelo en z=0 para acceso plano sin escalones, fuente ligera con bordillo de 1 bloque, cartel lateral fuera de la escalera y verificacion automatica BFS peatonal en --dry-run exigiendo >=450 bloques conectados y acceso directo a todos los interiores.
- **Evidencia de Verificación (Provenance):** villa_costera/generate_phase3_plaza_v2_blender.py + villa_costera/build_phase3_plaza_v2.py --dry-run (BFS 1229 celdas libres, 14/14 puntos accesibles, phase3_v2_preview.png) + --live --wave-delay 0.8 (exit_code=0, 104973 bloques procesados) + save-all {"ok":true}.

---

## [MC-EP-015] Urbanizacion Completa de Barrios, Casas Accesibles y Poblacion Viva (Villa Costera Fase 4)
- **Estado:** `VERIFIED`
- **Fecha:** `2026-12-09`
- **Ámbito:** `minecraft_mcp`
- **Entorno / Herramientas:** `Blender 5.3.0 headless + Python 3.13 + Minecraft 26.3 (SparkyMcpBridge 127.0.0.1:8766)`
- **Ocurrencias:** `1`
- **Regla Promovida:** `Ninguna`
- **Síntoma / Log Exacto:** Finalizacion de Proyecto Villa Costera con Fase 4 (calles empedradas en ambos barrios, plintos, 8 casas de 5 tipologias Blender 5.3, cipreses, mesas de oficio y 26 habitantes/fauna vivos).
- **Trampa Semántica (Hipótesis Descartadas):** Nunca invocar NPCs sin comprobar programaticamente en --dry-run que las coordenadas de pies y cabeza estan libres tras fusionar todas las fases previas; ademas los golems invocados con summon necesitan PlayerCreated:1b para ser aliados pacificos.
- **Causa Raíz:** Sin validar previamente pies/cabeza de cada coordenada de summon contra el mundo combinado final de todas las fases, algun animal o aldeano puede aparecer dentro de un escalon o fachada al subir la calle o desplazar una casa.
- **Solución Determinista:** Mantener los bloques de Fases anteriores en un conjunto protegido al generar calles y plintos, comprobar que cada casa tenga puerta abierta al ras con suelo interior de madera/piedra sobre plinto nivelado y verificar previamente en --dry-run los 2 bloques (pies y cabeza) de cada spawn de aldeano/golem/gato antes de invocar con {PersistenceRequired:1b} y mesas de oficio reales (barrel, smoker, lectern, cartography_table, composter) y ejecutar save-all al finalizar.
- **Evidencia de Verificación (Provenance):** villa_costera/generate_phase4_village_blender.py + villa_costera/build_phase4_village.py --dry-run (0 colisiones, Bad land spawns: [], phase4_preview.png) + --live --wave-delay 0.8 (11619 bloques + 26 entidades en 31s) + save-all {"ok":true}.

---

## [MC-EP-016] Proyecto Villa Costera Fase 4 v2: Barrios-Jardin Costeros verificados en vivo con plano 2D y BFS 3D
- **Estado:** `VERIFIED`
- **Fecha:** `2026-12-09`
- **Ámbito:** `minecraft_mcp`
- **Entorno / Herramientas:** `Minecraft Java 26.3, SparkyMCP Bridge v0.10.0 (http://127.0.0.1:8766), Blender 5.3, Python 3.13`
- **Ocurrencias:** `1`
- **Regla Promovida:** `Ninguna`
- **Síntoma / Log Exacto:** Barrio v1 entre la Plaza Mayor y el Puerto visualmente apelotonado, con poco espacio libre para caminar y aldeanos agrupandose en la Plaza Mayor.
- **Trampa Semántica (Hipótesis Descartadas):** Creer que anadir calles estrechas entre muchas casas pequenas resuelve el apinamiento sin planificar un plano 2D previo con mayoria de espacio abierto (parques y plazuelas) ni comprobar conectividad real en 3D con BFS hasta los interiores y el paseo maritimo.
- **Causa Raíz:** Colocar 8 edificios densos de mayor altura en la franja intermedia entre la Plaza Mayor y el Puerto redujo los corredores peatonales y provoco apinamiento visual y desplazamiento masivo de los aldeanos hacia la plaza.
- **Solución Determinista:** Disenar primero un plano urbano 2D con presupuesto de suelo abierto (81.0% abierto: Parques=417m2 [40.5%], Calles/Plazuelas=417m2 [40.5%], Edificios=196m2 [19.0%]), limitar la altura de las 4 edificaciones a 8-12 bloques (Casa Marinera 9b, Taberna 10b, Panaderia 8b, Casa Torreon 12b) dejando amplios pasillos visuales hacia el mar y Puerto, incorporar 2 parques costeros con Pozo y Pergola, validar navegabilidad a pie mediante BFS 3D completo (15/15 destinos alcanzables, 1593 celdas transitables en Barrios+Puerto) y desplegar en vivo tras limpiar Oleada 0 respetando celdas protegidas de Fase 2 y Fase 3 v2, cerrando con save-all.
- **Evidencia de Verificación (Provenance):** task-1869 (exit_code=0, duration 1m5s): C:\Python313\python.exe c:\proyectos_python\Mods_Minecraft\villa_costera\build_phase4_v2_village.py --live --wave-delay 0.8 -> 49672 bloques enviados (Oleada 0 limpieza 38459 + Oleada 1 Plazuelas 5797 + Oleada 2 Parques 3622 + 6 modelos voxelizados en 2 tramos + Oleada 4 mobiliario 7) + 6 habitantes invocados, BFS 3D 15/15 destinos, save-all OK.

---

## [MC-EP-021] save-all no existe en IntegratedServer y /mcp/command silenciaba errores -> /mcp/save v0.11.2
- **Estado:** `VERIFIED`
- **Fecha:** `2026-12-10`
- **Ámbito:** `minecraft_mcp`
- **Entorno / Herramientas:** `Minecraft 26.3 Fabric IntegratedServer, sparky-mc v0.11.2, JDK 25, Gradle 9.8.2 + Fabric Loom 1.19.7`
- **Ocurrencias:** `1`
- **Regla Promovida:** `Ninguna`
- **Síntoma / Log Exacto:** Las 57 placas parisinas (text_display + postes dark_prismarine) colocadas en la sesion de las 23:12 desaparecieron por completo tras el bloqueo y reinicio de las 23:56, verificandose 0 text_display y 0 dark_prismarine guardados en los .mca de Paris_monumental.
- **Trampa Semántica (Hipótesis Descartadas):** Suponer que /mcp/command {"command": "save-all flush"} guarda el mundo en singleplayer solo porque SparkyMcpBridge devolvio {"ok": true}, sin verificar si performPrefixedCommand silencio un Unknown command.
- **Causa Raíz:** save-all solo existe en servidores dedicados y NO esta registrado en IntegratedServer (singleplayer), por lo que performPrefixedCommand(withSuppressedOutput(), "save-all flush") fallaba silenciosamente devolviendo ok=true sin volcar las entidades/chunks recien creados a disco antes del cuelgue AppHangB1 de las 23:32.
- **Solución Determinista:** 1) Implementar endpoint POST /mcp/save en SparkyMcpBridge v0.11.2 invocando server.saveEverything(false, true, true) dentro de runOnServer para volcado real a .mca en Singleplayer. 2) Reemplazar performPrefixedCommand(withSuppressedOutput()) por dispatcher.execute(cmd, server.createCommandSourceStack().withSource(captureSource)) capturando mensajes y lanzando error HTTP 400 ante CommandSyntaxException. 3) Usar /mcp/save en scripts en lugar de /mcp/command save-all flush.
- **Evidencia de Verificación (Provenance):** Verificado en disco Paris_monumental (entities/*.mca = 0 y chunk (5,-40) sin dark_prismarine tras AppHang 23:32) y compilacion limpia gradlew.bat build (6s) de sparky-mc-0.11.2.jar desplegado en mods/. Pendiente de verificar /mcp/save en sesion viva. | Verificado (2026-12-10): Verificado en vivo con sparky-mc v0.11.2: 57 ubicaciones (107 entidades text_display) volcadas a disco inmediatamente por /mcp/save; confirmado fisicamente en dimensions/minecraft/overworld/entities/*.mca (minecraft:text_display=107, paris_plaque=107) y region/r.0.-2.mca (dark_prismarine=True) sin cerrar el juego.

---

## [MC-EP-023] Componentes SNBT nativos en MC 26.3 (`text` de `text_display` y `CustomName` como Compound NBT, nunca JSON string)
- **Estado:** `VERIFIED`
- **Fecha:** `2026-12-11`
- **Ámbito:** `minecraft_mcp`
- **Entorno / Herramientas:** `Minecraft 26.3 (Java Edition, IntegratedServer, Paris_monumental) + Python SNBT generators`
- **Ocurrencias:** `1`
- **Regla Promovida:** `Ninguna`
- **Síntoma / Log Exacto:** Los carteles `minecraft:text_display` muestran literalmente el JSON crudo (`{"text": "", "extra": [{"text": "1er ARR.\n", ...}]}`) dentro del juego en lugar de texto formateado y coloreado; los `CustomName` de aldeanos afectados almacenan JSON crudo como `str`.
- **Trampa Semántica (Hipótesis Descartadas):** Se podría pensar en un fallo de escape en `_snbt_str` o de codificación UTF-8, pero `_snbt_str` escapaba correctamente un string válido; el error real era enviar un tipo STRING (`"{...}"`) en lugar de un COMPOUND SNBT (`{...}`).
- **Causa Raíz:** Desde Minecraft 1.21.5+ / 26.3 los componentes de texto en entidades (`text` de `text_display` y `CustomName` de aldeanos/entidades) se almacenan y parsean como compuestos NBT/SNBT directos (`{text:"",extra:[...]}`), no como cadenas JSON serializadas (`"{...}"`), por lo que pasar `json.dumps()` envuelto entre comillas hace que el juego lo imprima literalmente como texto plano.
- **Solución Determinista:** Emitir siempre compuestos SNBT nativos sin json.dumps ni comillas envolventes (`text:{text:"",extra:[{text:...,color:...,bold:1b}]}`, `CustomName:{text:...,color:"gold",bold:1b}`) e incluir `brightness:{block:15,sky:15}`. Blindar `audit_quartier.py` con flag `RAW_JSON_TEXT`, flag `raw_json_name` en aldeanos y ampliar `WORLD_BBOX` de `--all-paris-signs` a `z=-2500..400`.
- **Evidencia de Verificación (Provenance):** audit_quartier.py --all-paris-signs detectó 52/535 [RAW_JSON_TEXT] en AnvilWorld; fix_snbt_and_q2_plaques.py --dry-run validado con exit=0, Q1=4 (+2 NPCs) 0 defectos y Q2=100 placas azul París SNBT (48 postes + 52 fachadas) con 0 defectos 3D/SNBT simulados. | Verificado (2026-12-11): Live fix_snbt_and_q2_plaques.py --live + post-live audit_quartier.py --quartier 1, --quartier 2, --all-paris-signs: Q1 197/197 OK (8/8 NPC=OK), Q2 114/114 OK (0 defects), Global 587/587 text_display OK (0 RAW_JSON_TEXT).
