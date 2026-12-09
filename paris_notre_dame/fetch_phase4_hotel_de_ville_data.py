#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Descarga los datos geoespaciales reales de la extensión Norte de París Monumental:
Rue d'Arcole -> Gran Brazo del Sena -> Pont d'Arcole / Pont Notre-Dame ->
Place de l'Hôtel de Ville y Rive Droite.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import requests

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

BBOX_LONLAT = (2.3460, 48.8534, 2.3550, 48.8586)
CENTER_LON, CENTER_LAT = 2.3510, 48.8562
UA_HEADERS = {"User-Agent": "MinecraftAILab-ParisMonumental/1.0"}


def fetch_osm() -> dict:
    w, s, e, n = BBOX_LONLAT
    print(f"[OSM Norte] Descargando bbox={w},{s},{e},{n}...", flush=True)
    r = requests.get(
        "https://api.openstreetmap.org/api/0.6/map.json",
        params={"bbox": f"{w},{s},{e},{n}"},
        headers=UA_HEADERS,
        timeout=60,
    )
    r.raise_for_status()
    data = r.json()
    out_path = DATA_DIR / "osm_hotel_de_ville.json"
    out_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    els = data.get("elements") or []
    ways = [x for x in els if x.get("type") == "way"]
    print(f"  [OK] {out_path.name}: {len(els)} elementos, {len(ways)} ways")
    return {"elements": len(els), "ways": len(ways)}


def fetch_ign_bdtopo() -> int:
    w, s, e, n = BBOX_LONLAT
    r = requests.get(
        "https://data.geopf.fr/wfs/ows",
        params={
            "SERVICE": "WFS",
            "VERSION": "2.0.0",
            "REQUEST": "GetFeature",
            "TYPENAMES": "BDTOPO_V3:batiment",
            "OUTPUTFORMAT": "application/json",
            "SRSNAME": "EPSG:4326",
            "BBOX": f"{w},{s},{e},{n},urn:ogc:def:crs:OGC:1.3:CRS84",
            "COUNT": 1500,
        },
        headers=UA_HEADERS,
        timeout=45,
    )
    r.raise_for_status()
    data = r.json()
    feats = data.get("features") or []
    out_path = DATA_DIR / "ign_bdtopo_hotel_de_ville.geojson"
    out_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    print(f"  [OK] {out_path.name}: {len(feats)} polígonos IGN BD TOPO v3")
    return len(feats)


def fetch_paris_opendata_paged(dataset: str, radius_m: int, out_name: str) -> int:
    base_url = f"https://opendata.paris.fr/api/explore/v2.1/catalog/datasets/{dataset}/records"
    where_clause = f"within_distance(geo_point_2d, geom'POINT({CENTER_LON} {CENTER_LAT})', {radius_m}m)"
    all_records: list[dict] = []
    offset = 0
    total = None
    while True:
        r = requests.get(base_url, params={"where": where_clause, "limit": 100, "offset": offset}, headers=UA_HEADERS, timeout=30)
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
    print(f"  [OK] {out_path.name}: {len(all_records)} registros ({dataset})")
    return len(all_records)


def append_attribution(osm_stats: dict, ign_count: int, trees: int, lights: int) -> None:
    att_path = BASE_DIR / "ATTRIBUTION_LICENSES.md"
    txt = att_path.read_text(encoding="utf-8")
    marker = "## Extensión Norte (Fase 4 — Pont d'Arcole y Hôtel de Ville)"
    section = f"""
{marker}
- **OpenStreetMap API v0.6 (`ODbL 1.0`):** `{osm_stats['elements']}` elementos (`{osm_stats['ways']}` ways) en el corredor Rue d'Arcole -> Place & Palais de l'Hôtel de Ville.
- **IGN France BD TOPO® v3 (`Licence Ouverte Etalab 2.0`):** `{ign_count}` polígonos edificados con cotas métricas reales.
- **Ville de Paris Open Data (`ODbL 1.0`):** `{trees}` árboles (`les-arbres`) y `{lights}` farolas (`eclairage-public`) en un radio de `280 m` sobre la Place de l'Hôtel de Ville.
"""
    if marker in txt:
        txt = txt.split(marker)[0].rstrip() + "\n" + section
    else:
        txt = txt.rstrip() + "\n" + section
    att_path.write_text(txt, encoding="utf-8")
    print("[OK] Actualizado ATTRIBUTION_LICENSES.md")


def main() -> None:
    osm_stats = fetch_osm()
    ign_count = fetch_ign_bdtopo()
    trees = fetch_paris_opendata_paged("les-arbres", 280, "paris_trees_hdv.json")
    lights = fetch_paris_opendata_paged("eclairage-public", 280, "paris_lights_hdv.json")
    append_attribution(osm_stats, ign_count, trees, lights)
    print("[FASE 4 DATOS OK]")


if __name__ == "__main__":
    main()
