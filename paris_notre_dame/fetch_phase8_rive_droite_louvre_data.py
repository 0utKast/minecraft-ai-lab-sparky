#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Descarga datos geoespaciales reales (OSM + IGN BD TOPO v3 + Open Data Paris) para la Fase 8:
  - Orilla Derecha del Sena desde Pont Neuf hasta Châtelet (`Quai du Louvre`, `Quai de la Mégisserie`).
  - Barrio de `La Samaritaine` (Magasin 1 triangular + Magasin 2 Art Déco) y `Rue des Bourdonnais` (curva en S).
  - `Rue de Rivoli` continua hasta `Rue de l'Amiral-de-Coligny / Rue du Louvre`.
  - `Place du Louvre`: `Église Saint-Germain-l'Auxerrois`, `Le Beffroi (1er Arr.)` y `Mairie du 1er`.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import requests

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(BASE_DIR))

from paris_coords import latlon_to_mc  # noqa: E402

UA_HEADERS = {"User-Agent": "MinecraftAILab-ParisMonumental/1.0"}

# BBox global Fase 8: lon=[2.3375, 2.3485], lat=[48.8565, 48.8628] (cubre MC X~-1400..-580, Z~-960..-380)
BBOX_FULL = (2.3375, 48.8565, 2.3485, 48.8628)
# Sub-cajas para garantizar < 50,000 nodos por petición OSM API v0.6
OSM_TILES = [
    (2.3375, 48.8565, 2.3432, 48.8628),
    (2.3428, 48.8565, 2.3485, 48.8628),
]


def fetch_osm_merged() -> dict[str, int]:
    merged: dict[tuple[str, int], dict[str, Any]] = {}
    for idx, (w, s, e, n) in enumerate(OSM_TILES, start=1):
        print(f"[OSM Tile {idx}/{len(OSM_TILES)}] bbox={w},{s},{e},{n}...", flush=True)
        r = requests.get(
            "https://api.openstreetmap.org/api/0.6/map.json",
            params={"bbox": f"{w},{s},{e},{n}"},
            headers=UA_HEADERS,
            timeout=60,
        )
        r.raise_for_status()
        els = (r.json().get("elements") or [])
        for el in els:
            merged[(el["type"], int(el["id"]))] = el
        print(f"  [Tile {idx}] {len(els)} elementos", flush=True)

    elements = list(merged.values())
    out_path = DATA_DIR / "osm_phase8_rive_droite.json"
    out_path.write_text(json.dumps({"elements": elements}, ensure_ascii=False), encoding="utf-8")
    ways = sum(1 for el in elements if el.get("type") == "way")
    nodes = sum(1 for el in elements if el.get("type") == "node")
    print(f"  [OK] {out_path.name}: {len(elements)} elementos únicos ({nodes} nodes, {ways} ways)")
    return {"elements": len(elements), "ways": ways}


def fetch_ign() -> int:
    w, s, e, n = BBOX_FULL
    print(f"[IGN BD TOPO v3] bbox={w},{s},{e},{n}...", flush=True)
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
            "COUNT": 2000,
        },
        headers=UA_HEADERS,
        timeout=60,
    )
    r.raise_for_status()
    data = r.json()
    feats = data.get("features") or []
    out_path = DATA_DIR / "ign_bdtopo_phase8_rive_droite.geojson"
    out_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    print(f"  [OK] {out_path.name}: {len(feats)} polígonos IGN BD TOPO v3")
    return len(feats)


def fetch_paris_opendata(dataset: str, center: tuple[float, float], radius_m: int, out_name: str) -> int:
    clon, clat = center
    base_url = f"https://opendata.paris.fr/api/explore/v2.1/catalog/datasets/{dataset}/records"
    where_clause = f"within_distance(geo_point_2d, geom'POINT({clon} {clat})', {radius_m}m)"
    all_records: list[dict[str, Any]] = []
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


def main() -> None:
    osm_stats = fetch_osm_merged()
    ign_cnt = fetch_ign()
    trees_cnt = fetch_paris_opendata("les-arbres", (2.3430, 48.8595), 480, "paris_trees_phase8.json")
    lights_cnt = fetch_paris_opendata("eclairage-public", (2.3430, 48.8595), 480, "paris_lights_phase8.json")

    osm = json.loads((DATA_DIR / "osm_phase8_rive_droite.json").read_text(encoding="utf-8"))
    nodes = {e["id"]: (e["lat"], e["lon"]) for e in osm["elements"] if e["type"] == "node"}
    named_streets = set()
    for el in osm["elements"]:
        if el.get("type") == "way":
            tags = el.get("tags") or {}
            if tags.get("highway") and tags.get("name"):
                pts = [latlon_to_mc(*nodes[n]) for n in el.get("nodes", []) if n in nodes]
                if pts:
                    named_streets.add(tags["name"])
    print(
        f"\n=== RESUMEN FASE 8 OK | OSM={osm_stats['elements']} els ({len(named_streets)} calles con nombre) | "
        f"IGN={ign_cnt} | Trees={trees_cnt} | Lights={lights_cnt} ==="
    )


if __name__ == "__main__":
    main()
