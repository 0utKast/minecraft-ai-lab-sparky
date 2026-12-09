# Minecraft AI Lab — Orquestador MCP, Blender 5.3, Villa Costera y Sociedad Viva (`S.P.A.R.K.Y. v0.11.0`)

Portal central de lanzamientos, guías y noticias: **[videotutoriales.com](https://videotutoriales.com/)**

Videotutorial 4K (ES): **[Mirar por el Telescopio: Minecraft como Laboratorio de IA con MCP, Blender y Sociedad Viva](https://www.youtube.com/watch?v=BHITWy0SF4w)**

> **Open Modding & Open Lab (MIT):** Todo el código, modelos esculpidos en Blender, scripts de voxelización, verificación peatonal BFS 3D y sistema de ciudadanos vivos se distribuye sin dependencias privativas para que cualquiera pueda replicar, estudiar y ampliar este laboratorio sobre **Minecraft Java 26.3 (Fabric)**.

---

## Arquitectura "Orquestador del Orquestador"

```text
Antigravity / Agente Externo + Memoria Persistente 4 Capas (L0-L3)
        │
        ├── Blender 5.3 (.obj / .mtl mc_*) ──► Voxelizador Python + BFS 3D (--dry-run)
        │
        └── Servidor MCP (`minecraft_sparky`, 17 herramientas stdio)
                   │
                   ▼ HTTP Local 127.0.0.1:8766
         SparkyMod v0.11.0 (Fabric Minecraft Java 26.3)
           ├── Flota interna de Drones + Orquestador + Terraformador
           ├── Sociedad Viva (`SparkyVillageSociety`: 7 ciudadanos + Display.TextDisplay)
           └── Puente Neuronal Async ──► `sparky_brain` (:8765) · Qwen 4 / Ollama + Kokoro TTS ES
```

---

## Qué incluye este repositorio

1. **[`sparky-mc/`](sparky-mc/):** Mod Fabric nativo para **Minecraft Java 26.3** (`v0.11.0`) con puente HTTP `:8766`, sistema híbrido de drones, asistente con mando (`Controlify`) y **Sociedad Viva de Villa Costera**:
   - **7 ciudadanos persistentes** (`Capitán Mateo`, `Elena`, `Don Aurelio`, `Marta`, `Lucas`, `Sofía`, `Padre Tomás`) con Brain vanilla desactivado y grafo peatonal de 25 waypoints.
   - **Bocadillos 3D (`Display.TextDisplay`)**, cadenas productivas, encuentros espontáneos con memoria episódica, obsequios artesanales con **`LT`** (sin menú vanilla), comandos `/villa iniciar`, `/villa mercado`, `/villa reunion`, `/villa hablar`, `/villa chat on|off` y puente abierto hacia modelos generativos locales.
2. **[`minecraft_mcp/`](minecraft_mcp/):** Servidor MCP (*Model Context Protocol*) en Python con **17 herramientas** (`mc_health`, `mc_get_state`, `mc_scan_terrain`, `mc_read_blocks`, `mc_set_blocks`, `mc_build_primitives`, `mc_voxelize_obj`, `mc_society_state`, `mc_society_action`, etc.).
3. **[`sparky_brain/`](sparky_brain/):** Servidor FastAPI (`:8765`) conectado a **Qwen 4** (`llama-server :8080`) u **Ollama**, síntesis de voz española **Kokoro ONNX** y ruta generativa `POST /npc/chat` con respaldo local instantáneo.
4. **[`villa_costera/`](villa_costera/):** Scripts completos de construcción por fases desde **Blender 5.3** (`generate_phase*.py` + `build_phase*.py`) con validación previa `--dry-run` (cero colisiones + BFS 3D peatonal `15/15` destinos y presupuesto urbano `81 %` abierto en Barrios-Jardín) e inyección en directo `--live`.
5. **[`blueprints/`](blueprints/):** Planos voxelizados JSON listos para colocar con `mc_place_blueprint`.
6. **[`video_minecraft_ia_villa_costera/`](video_minecraft_ia_villa_costera/)** y **[`scripts/youtube_upload.py`](scripts/youtube_upload.py):** Guiones, prompts de NotebookLM, auditoría fonética, constructor Camtasia 4K y utilidad de subida resumible vía YouTube Data API v3.
7. **[`memoria/`](memoria/):** Sistema de memoria persistente técnica en Markdown + índice FTS5 (`MC-EP-001` a `MC-EP-017`).

---

## Cómo replicar y probar paso a paso

### 1. Instalar el mod en Minecraft Java 26.3 (Fabric)
- Descarga `sparky-mc-0.11.0.jar` desde la [Release `v0.11.0`](https://github.com/0utKast/minecraft-ai-lab-sparky/releases) (o compílalo con JDK 25 en `sparky-mc/`: `.\gradlew.bat build`) y colócalo en la carpeta `mods/` junto a **Fabric API**.
- Al abrir tu mundo quedará activo el puente local en `http://127.0.0.1:8766/mcp/health`.

### 2. Reconstruir Villa Costera (Simulación Offline -> En Vivo)
```bash
python villa_costera/build_phase2_harbor.py --dry-run
python villa_costera/build_phase3_plaza_v2.py --dry-run
python villa_costera/build_phase4_v2_village.py --dry-run
```
Para construir en directo sobre tu mundo abierto (asegúrate de situarte cerca o despejar la zona de `(180, -90)`):
```bash
python villa_costera/build_phase2_harbor.py --live
python villa_costera/build_phase2_fleet.py --live
python villa_costera/build_phase3_plaza_v2.py --live
python villa_costera/build_phase4_v2_village.py --live
```

### 3. Activar la Sociedad Viva y el Cerebro IA Local
- En el juego, abre el chat y ejecuta `/villa iniciar`.
- Prueba a acercarte a los vecinos, pulsar **`LT` / clic derecho**, lanzar `/villa mercado` o convocar la asamblea con `/villa reunion`.
- Para conectar diálogo generativo con Qwen 4 / Ollama y voz en español, ejecuta `iniciar_sparky_mc.bat` (ajusta las rutas de tus modelos locales en `scripts/start_sparky_brain.ps1`).

---

## Licencia y Portal Central

Publicado bajo licencia **MIT**. Todo el seguimiento de experimentos con IA (`Dream-Cubed`, `Voyager`, `GDMC`, `TRELLIS.2`, `Project Sid`), cómics y videotutoriales en 4K está centralizado en **[https://videotutoriales.com/](https://videotutoriales.com/)**.
