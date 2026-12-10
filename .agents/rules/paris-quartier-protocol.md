---
trigger: model_decision
description: "Protocolo obligatorio de desarrollo, control, auditoría y verificación barrio a barrio (quartiers) para París Monumental en Minecraft: Fase A (cobertura espacial del quartier), Fase B por placa (documentación y multimedia abierta -> reconstrucción 3D detallada -> anclaje Pelle Starck + NPC -> auditoría automática con audit_quartier.py y validación visual)."
---

# Protocolo de Desarrollo, Control y Auditoría Barrio a Barrio (`Quartiers` de París)

Norma operativa obligatoria para todo desarrollo y mejora de zonas históricas de **París Monumental** en Minecraft (`Paris_monumental`), priorizando la **calidad arquitectónica, fidelidad histórica y verificación automática** por encima de la velocidad.

## 1. Principios Rectores
- **Open Modding Policy estricta:** Toda fuente cartográfica, fotografía, vídeo, código y texto debe proceder de licencias abiertas verificadas (`ODbL 1.0`, `Etalab Licence Ouverte 2.0`, `CC BY` / `CC BY-SA`, `Dominio Público`) o modelado propio `MIT`, quedando todo acreditado en `paris_notre_dame/ATTRIBUTION_LICENSES.md`.
- **Calidad y orden por barrio (*quartier*):** Se avanza *quartier* a *quartier* (según los polígonos oficiales de `paris_notre_dame/data/paris_quartiers_mc.json`), sin pasar al siguiente hasta cerrar y auditar las placas previstas del barrio activo.
- **No tocar sistemas validados sin orden expresa:** En particular, no modificar el flujo de micrófono/STT (`SparkyClientMod.java` captura de voz, `voice_stt.py` o Controlify) salvo petición explícita del usuario.

## 2. Fase A — Cierre y Auditoría Espacial del *Quartier* (1 vez por barrio)
Antes de trabajar las placas individuales de un barrio:
1. **Auditoría automática del polígono completo:**
   Ejecutar `python paris_notre_dame/audit_quartier.py --quartier <N> --save-dossier --render-map` sobre el mundo real `Paris_monumental`.
2. **Comprobación de cobertura 100 %:**
   Verificar calles, plazas, riberas del Sena, puentes, manzanas base edificadas y rótulos de calle dentro del polígono oficial del *quartier*.
3. **Cierre de huecos previos:**
   Si `audit_quartier.py` detecta subzonas `unbuilt` dentro del polígono, deben planificarse, generarse (con fuentes OSM/IGN/Ville de Paris) y validarse antes de dar paso a la Fase B.

## 3. Fase B — Ciclo Completo por Placa (una a una, o en pareja si `< 20` bloques)
El orden es estricto para evitar que remodelaciones 3D posteriores entierren, tapen o descuelguen las placas *Pelle Starck* o al NPC:

1. **B.1 — Documentación histórica + Multimedia abierta:**
   - Estudiar a fondo la placa, su localización exacta, los edificios citados y los objetos históricos protagonistas (p. ej. puestos *bouquinistes*, farolas Oudry, estatuaria).
   - Recopilar fotografías HD actuales (referencia arquitectónica real) e imágenes/vídeos históricos o actuales con licencia abierta en `paris_notre_dame/build_paris_media_catalog.py`.
   - Registrar todas las fuentes y licencias en `paris_notre_dame/ATTRIBUTION_LICENSES.md`.
2. **B.2 — Reconstrucción 3D detallada del entorno y objetos de la placa:**
   - Modelar fachadas fieles, monumentos y mobiliario urbano específico basándose en las referencias recopiladas.
   - Generar vista previa (`--dry-run`, alzados y vista 3D isométrica cuando aplique) antes de inyectar bloques en el mundo.
   - Aprovechar cada intervención local para alinear cualquier rótulo de calle o cartel cercano que el auditor marque como `FLOATING` o `EMBEDDED`.
3. **B.3 — Anclaje definitivo de *Pelle Starck* + NPC guía:**
   - Colocar la placa *Pelle Starck* y el guía **después** de terminar la obra 3D, sobre pavimento sólido verificado y con espacio libre delante (`>= 2` bloques) para leerla y pulsar `LT`.
   - Si dos placas del *quartier* quedan a `< 20` bloques entre sí, diseñar conjuntamente sus puntos de anclaje y sus guías para que no se solapen.
   - Completar la ficha histórica en `paris_notre_dame/chronicles/placas_historia.json` (conocimiento profundo del lugar y su arquitectura, voz asignada y reglas limpias de respuesta) y enlazar la galería en `paris_notre_dame/media/media_catalog.json`.
4. **B.4 — Compuerta obligatoria de auditoría + validación visual del usuario:**
   - Ejecutar `python paris_notre_dame/audit_quartier.py --quartier <N> --save-dossier --render-map`.
   - Ninguna placa puede pasar a `aprobada_usuario: true` hasta que:
     - Todas las *Pelle Starck* y NPCs del alcance tengan apoyo sólido y acceso despejado.
     - No queden carteles con defectos 3D (`CLIPPED`, `FRONT_OCCLUDED`, `NO_BACKING`, `CORNER_OVERHANG` = `0`) en el entorno intervenido ni en el barrio.
     - Todas las fotos existan y cada clip `video_frames` tenga `>= 40` fotogramas verificados con crédito registrado.
     - El usuario pruebe la escena en Minecraft y la dé por válida.

## 4. Norma de Colocación Realista de Placas de Calles y Edificios
- **Fidelidad parisiense a ras de fachada (`wall`):** Siempre que exista un edificio de esquina o fachada continua, las placas esmaltadas de calles van **adosadas a ras sobre el paño plano de piedra** (`+0,06` bloques fuera de la cara exterior en aire despejado, centradas a `~4–5` bloques de altura equivalente sobre zócalo/planta baja), **nunca** sobresaliendo al vacío en chaflanes (`CORNER_OVERHANG`), incrustadas en cristaleras/pilastras (`CLIPPED`) ni tapadas en los `1,5` bloques frontales (`FRONT_OCCLUDED`).
- **Postes en puentes, muelles y plazas abiertas (`post`):** Cuando no haya fachada adyacente, los postes `dark_prismarine` se colocan en acera libre (radio despejado sin farolas, árboles ni salientes colindantes) asegurando visibilidad completa en ambas caras.
- **Verificación obligatoria tras cualquier obra o reubicación:** Ejecutar `python paris_notre_dame/audit_quartier.py --all-paris-signs` (y `fix_paris_street_signs.py --dry-run` si procede) hasta confirmar **`0` defectos 3D**.

## 5. Higiene Técnica del World Save y GitHub
- **Lectura Anvil en Minecraft 26.3:** Los datos de región y entidades residen en `dimensions/minecraft/overworld/region/` y `dimensions/minecraft/overworld/entities/`. En `sections[*].block_states.palette`, Minecraft 26.3 utiliza listas heterogéneas NBT con tres posibles formatos: `str` (p. ej. `'minecraft:stone'`), `dict` con clave vacía `""` (`{'': 'minecraft:air'}`) y `dict` con clave `"id"` y `"properties"` (`{'id': 'minecraft:lantern', 'properties': {...}}`, o `"Name"` en formatos clásicos), por lo que cualquier lector debe soportar los tres (`entry.get("id") or entry.get("Name") or entry.get("")`).
- **Estado del juego:** Ejecutar escrituras e inspecciones consistentes de `.mca` con `javaw.exe` cerrado.
- **Sincronización GitHub obligatoria:** Todo avance verificado de protocolo, scripts, catálogos, expedientes `paris_notre_dame/quartiers/q*.json` y `sparky-mc` debe quedar confirmado con `HEAD == origin/main`.
