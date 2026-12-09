#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Descarga los conjuntos geoespaciales abiertos reales del entorno del Parvis
de Notre-Dame (Île de la Cité, París) y genera ATTRIBUTION_LICENSES.md.

Fuentes 100 % abiertas:
  - OpenStreetMap API v0.6 (`map.json`, ODbL 1.0)
  - IGN France Géoplateforme `BDTOPO_V3:batiment` (Licence Ouverte Etalab 2.0)
  - Ville de Paris Open Data `les-arbres`, `eclairage-public`, `fontaines-a-boire` (ODbL)
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import requests

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

# BBox amplio cubriendo Parvis, Notre-Dame, Hôtel-Dieu, Préfecture, Square Jean-XXIII,
# el Sena (ambos brazos), Pont au Double, Petit-Pont y primeras fachadas Rive Gauche
BBOX_LONLAT = (2.3462, 48.8512, 2.3526, 48.8550)
CENTER_LON, CENTER_LAT = 2.3495, 48.8530
UA_HEADERS = {"User-Agent": "MinecraftAILab-ParisMonumental/1.0"}


def fetch_osm() -> dict:
    w, s, e, n = BBOX_LONLAT
    url = "https://api.openstreetmap.org/api/0.6/map.json"
    print(f"[OSM] Descargando bbox={w},{s},{e},{n}...", flush=True)
    r = requests.get(url, params={"bbox": f"{w},{s},{e},{n}"}, headers=UA_HEADERS, timeout=60)
    r.raise_for_status()
    data = r.json()
    out_path = DATA_DIR / "osm_notre_dame.json"
    out_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    els = data.get("elements") or []
    ways = [x for x in els if x.get("type") == "way"]
    bldgs = [x for x in ways if "building" in (x.get("tags") or {})]
    parts = [x for x in ways if "building:part" in (x.get("tags") or {})]
    print(f"  [OK] {out_path.name}: {len(els)} elementos ({len(bldgs)} edificios, {len(parts)} building:part)")
    return {"elements": len(els), "buildings": len(bldgs), "building_parts": len(parts)}


def fetch_ign_bdtopo() -> dict:
    w, s, e, n = BBOX_LONLAT
    url = "https://data.geopf.fr/wfs/ows"
    candidates = [
        ("EPSG:4326 (lat,lon)", f"{s},{w},{n},{e},EPSG:4326"),
        ("CRS:84 (lon,lat)", f"{w},{s},{e},{n},urn:ogc:def:crs:OGC:1.3:CRS84"),
    ]
    best_data = {"type": "FeatureCollection", "features": []}
    for label, bbox_param in candidates:
        try:
            r = requests.get(
                url,
                params={
                    "SERVICE": "WFS",
                    "VERSION": "2.0.0",
                    "REQUEST": "GetFeature",
                    "TYPENAMES": "BDTOPO_V3:batiment",
                    "OUTPUTFORMAT": "application/json",
                    "SRSNAME": "EPSG:4326",
                    "BBOX": bbox_param,
                    "COUNT": 1000,
                },
                headers=UA_HEADERS,
                timeout=45,
            )
            if r.status_code == 200:
                data = r.json()
                feats = data.get("features") or []
                print(f"[IGN BDTOPO] {label} -> {len(feats)} edificios")
                if len(feats) > len(best_data["features"]):
                    best_data = data
                    if feats:
                        break
            else:
                print(f"[IGN BDTOPO] {label} -> HTTP {r.status_code}")
        except Exception as exc:
            print(f"[IGN BDTOPO] {label} error: {exc}")

    out_path = DATA_DIR / "ign_bdtopo_buildings.geojson"
    out_path.write_text(json.dumps(best_data, ensure_ascii=False), encoding="utf-8")
    print(f"  [OK] {out_path.name}: {len(best_data.get('features') or [])} polígonos con alturas IGN")
    return {"ign_features": len(best_data.get("features") or [])}


def fetch_paris_opendata_paged(dataset: str, radius_m: int, out_name: str) -> int:
    base_url = f"https://opendata.paris.fr/api/explore/v2.1/catalog/datasets/{dataset}/records"
    where_clause = f"within_distance(geo_point_2d, geom'POINT({CENTER_LON} {CENTER_LAT})', {radius_m}m)"
    all_records: list[dict] = []
    offset = 0
    limit = 100
    total = None

    while True:
        r = requests.get(
            base_url,
            params={"where": where_clause, "limit": limit, "offset": offset},
            headers=UA_HEADERS,
            timeout=30,
        )
        r.raise_for_status()
        payload = r.json()
        if total is None:
            total = int(payload.get("total_count") or 0)
        batch = payload.get("results") or []
        all_records.extend(batch)
        if not batch or len(all_records) >= total:
            break
        offset += len(batch)

    out_path = DATA_DIR / out_name
    out_path.write_text(
        json.dumps({"dataset": dataset, "radius_m": radius_m, "total_count": len(all_records), "results": all_records}, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"  [OK] {out_path.name}: {len(all_records)} registros ({dataset}, radio {radius_m}m)")
    return len(all_records)


def write_attribution(stats: dict) -> None:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    md = f"""# Atribución y Licencias Abiertas — París Monumental (Parvis de Notre-Dame)

Cumpliendo la **Open Modding Policy** del proyecto, todos los conjuntos de datos reales, referencias y scripts generados en `paris_notre_dame/` proceden de fuentes abiertas verificadas o modelado propio bajo licencia **MIT**.

| Fuente / Recurso | Licencia Oficial | Cobertura Descargada ({now}) | Crédito Obligatorio |
| :--- | :--- | :--- | :--- |
| **OpenStreetMap API v0.6** (`api.openstreetmap.org`) | **ODbL 1.0** | `{stats['elements']}` elementos (`{stats['buildings']}` edificios, `{stats['building_parts']}` `building:part`) | © OpenStreetMap contributors (`ODbL`) |
| **IGN France — BD TOPO® v3 (`BDTOPO_V3:batiment`)** | **Licence Ouverte / Etalab 2.0** | `{stats['ign_features']}` polígonos edificados con cotas métricas reales | Source : IGN France — BD TOPO® v3 (Licence Ouverte 2.0) |
| **Ville de Paris — Open Data (`les-arbres`)** | **ODbL 1.0** | `{stats['trees']}` árboles geolocalizados (especie y altura en m) | Ville de Paris — Open Data (`opendata.paris.fr`, ODbL) |
| **Ville de Paris — Open Data (`eclairage-public`)** | **ODbL 1.0** | `{stats['lights']}` farolas públicas geolocalizadas | Ville de Paris — Open Data (`opendata.paris.fr`, ODbL) |
| **Ville de Paris — Open Data (`fontaines-a-boire`)** | **ODbL 1.0** | `{stats['fountains']}` fuentes públicas geolocalizadas | Ville de Paris — Open Data (`opendata.paris.fr`, ODbL) |
| **Geometría Blender 5.3 + Voxelización + Scripts Python** | **MIT** | Código y mallas propias en `Mods_Minecraft` | 0utKast — Minecraft AI Lab (`videotutoriales.com`) |

## Referencias Visuales Analizadas (Solo Consulta / Referencia Arquitectónica)
- **Exterior del Parvis (2025):** YouTube `rhdqdWVaiyg` (*Hayashi & Co.* — Walking around Parvis Notre-Dame – place Jean-Paul-II, 2025/01/29)
- **Interior Post-Restauración (2025):** YouTube `RFGl-R1LEHc` (y respaldos `Fi4I0qXFRsg` / `InrnlYoHZK4`)
"""
    (BASE_DIR / "ATTRIBUTION_LICENSES.md").write_text(md, encoding="utf-8")
    print("[OK] Generado ATTRIBUTION_LICENSES.md")


def main() -> None:
    stats = {}
    stats.update(fetch_osm())
    stats.update(fetch_ign_bdtopo())
    stats["trees"] = fetch_paris_opendata_paged("les-arbres", 240, "paris_trees.json")
    stats["lights"] = fetch_paris_opendata_paged("eclairage-public", 220, "paris_lights.json")
    stats["fountains"] = fetch_paris_opendata_paged("fontaines-a-boire", 240, "paris_fountains.json")
    write_attribution(stats)
    print("[FASE 0 DATOS OK]", json.dumps(stats, ensure_ascii=False))


if __name__ == "__main__":
    main()
