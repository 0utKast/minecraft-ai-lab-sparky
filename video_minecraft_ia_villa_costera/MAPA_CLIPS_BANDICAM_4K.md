# Mapa de Grabaciones Reales de Bandicam y Preproducción 4K — `Villa Costera + Sociedad Viva`

> **Resolución de proyecto obligatoria (`camtasia-produccion.md`):** `3840×2160` (4K UHD).  
> **Pre-normalización automatizada:** Todos los clips clave se normalizan en [`clips_4k/`](file:///c:/proyectos_python/Mods_Minecraft/video_minecraft_ia_villa_costera/clips_4k) exactamente a `3840×2160` (`force_original_aspect_ratio=increase,crop=3840:2160` en los `javaw` de `3840×2092` para obtener 16:9 a pantalla completa sin barras negras).

---

## Inventario de Clips Reales en `C:\Users\educa\Documents\Bandicam`

| # | Archivo real (`C:\Users\educa\Documents\Bandicam\`) | Resolución y FPS originales | Duración (`ffprobe`) | Contenido verificado visualmente (`contact_sheet`) | Dónde usar en el Guion |
| :--- | :--- | :--- | :---: | :--- | :--- |
| **`#01`** | `bandicam 2026-12-09 16-21-54-255.mp4` | `3840×2160`, `30 fps` | `33.7 s` | Recorrido inicial por el relieve costero natural de **Fase 1** (`112×112`) junto a la bahía y colina verde. | **Bloque 1 / Bloque 5** (Introducción visual y Fase 1) |
| **`#02`** | `bandicam 2026-12-09 16-25-23-441.mp4` | `3840×2160`, `30 fps` | `54.3 s` | Vista de **Antigravity IDE** en tiempo real orquestando los cambios del proyecto Villa Costera. | **Bloque 4** (Orquestador del Orquestador en Antigravity) |
| **`#03`** | `bandicam 2026-12-09 16-36-32-947.mp4` | `3840×2160`, `30 fps` | `94.8 s` | Construcción en vivo por oleadas del **Puerto, Faro Costero, Baliza, Grúa y primeros barcos**. | **Bloque 5** (Fase 2: Faro y Puerto desde Blender) |
| **`#04`** | `bandicam 2026-12-09 16-55-52-945.mp4` | `3840×2160`, `30 fps` | `6.8 s` | Plano corto sobre los barcos en el agua del puerto. | **Bloque 5** (B-roll rápido de barcos en la bahía) |
| **`#05`** | `bandicam 2026-12-09 17-01-36-675.mp4` | `3840×2092`, `30 fps` | `18.3 s` | **Flota completa de 7 barcos multi-escala** ya fondeados (`Mercante Grande`, `Velero Bergantín`, `Bonitero`, `Pesquero`, `Balandro`, `Falucho`, `Chalupa`). | **Bloque 5** (Cierre de Fase 2: Flota ampliada de 7 embarcaciones) |
| **`#06`** | `javaw 2026-12-09 17-10-29-304.mp4` | `3840×2092`, `30 fps` | `113.5 s` | Escalinata monumental y primera versión de la Plaza Mayor (`v1`, más cerrada/apelotonada). | **Bloque 6** (Antes: diagnóstico honesto de la Plaza v1) |
| **`#07`** | `javaw 2026-12-09 17-24-47-067.mp4` | `3840×2092`, `30 fps` | `87.0 s` | **Gran Plaza Mayor v2 en U (`57×29`)**: vistas amplias hacia puerto, Iglesia, Ayuntamiento, Lonja Porticada y fuente baja. | **Bloque 6** (Después: rediseño abierto verificado por BFS) |
| **`#08`** | `javaw 2026-12-09 17-34-29-133.mp4` | `3840×2092`, `30 fps` | `135.1 s` | Primera prueba de barrios residenciales (`v1` densa con 8 casas cercanas). | **Bloque 7** (Antes: por qué apelotonaba el paso y hacía huir a los aldeanos) |
| **`#09`** | `javaw 2026-12-09 18-15-34-528.mp4` | `3840×2092`, `30 fps` | `179.8 s` | **Barrios-Jardín Costeros (`v2`)**: construcción en vivo de Plazuelas de la Brisa y del Horno, Parque del Faro, Parque del Espigón y 4 edificios bajos. | **Bloque 7** (Después: Plano 2D + 81% espacio abierto + BFS 3D) |
| **`#10`** | `javaw 2026-12-09 18-34-28-613.mp4` | `3840×2092`, `30 fps` | `169.1 s` | **Sociedad Viva (`v0.11.0`) Parte 1:** bocadillos 3D flotantes (`Display.TextDisplay`), diálogo autónomo entre **Don Aurelio** y **Lucas [Farero]**, entregas de **Elena**, paseo por barrios e interacción con `LT`. | **Bloque 8** (Fase 5 en vivo: 7 ciudadanos, tareas e interacción) |
| **`#11`** | `javaw 2026-12-09 18-37-38-902.mp4` | `3840×2092`, `30 fps` | `250.2 s` | **Sociedad Viva (`v0.11.0`) Parte 2:** diálogos cruzados en vivo (**Sofía**, **Lucas**, **Capitán Mateo**, **Marta**), ola de mercado y **Asamblea Municipal** en la Plaza Mayor. | **Bloque 8 y 9** (Comunidad viva, asamblea y camino hacia IA generativa) |

---

## Diapositivas 4K Necesarias (`[SLIDE 01]` a `[SLIDE 10]`)

Cuando generes las **4 presentaciones en Gemini NotebookLM** con [`PROMPTS_4_PRESENTACIONES_NOTEBOOKLM.md`](file:///c:/proyectos_python/Mods_Minecraft/video_minecraft_ia_villa_costera/PROMPTS_4_PRESENTACIONES_NOTEBOOKLM.md) y guardes los 4 PDFs en esta carpeta, seleccionaremos las mejores láminas para cubrir estos 10 tramos visuales:
1. `[SLIDE 01]` — Portada: *Mirar por el Telescopio: De Unreal Engine a Minecraft como Laboratorio de IA con MCP* + Tecnooligarcas vs. Retrooligarcas.
2. `[SLIDE 02]` — Galileo y los aristotélicos frente al telescopio + Unreal Engine y los gorriones digitales.
3. `[SLIDE 03]` — Evolución en el canal: de Drones Reactivos dentro del juego al Laboratorio IA + MCP.
4. `[SLIDE 04]` — Radar de los 5 proyectos de investigación (2024–2026) y cómo probar cada uno en PC local.
5. `[SLIDE 05]` — Arquitectura *Orquestador del Orquestador* (`Antigravity + Memoria L0–L3 + MCP 17 herramientas + SparkyMod v0.11.0 :8766 + Blender 5.3 + Qwen 4/Ollama`).
6. `[SLIDE 06]` — Comparativa *Plaza v1 vs. Plaza Mayor v2 en U (`57×29`)* + verificación BFS (`1.229` celdas).
7. `[SLIDE 07]` — Plano Urbano 2D de *Barrios-Jardín v2* (`81% abierto` / `19% edificios`).
8. `[SLIDE 08]` — Ficha de *Sociedad Viva (`v0.11.0`)*: los 7 ciudadanos, grafo de 25 waypoints, bocadillos 3D y memoria episódica.
9. `[SLIDE 09]` — Puente generativo (`POST /npc/chat`) y hoja de ruta de los próximos 4 laboratorios experimentales.
10. `[SLIDE 10]` — Tarjeta final con acceso a `https://videotutoriales.com/`.
