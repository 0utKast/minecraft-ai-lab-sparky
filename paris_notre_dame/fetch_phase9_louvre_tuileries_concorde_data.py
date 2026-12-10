#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Descarga datos geoespaciales reales (OSM + IGN BD TOPO v3 + Open Data Paris) para la Fase 9:
  - 9A: Palais du Louvre, La Pyramide, Cour Carrée, Cour Napoléon, Arc du Carrousel y Rivoli.
  - 9B: Jardin des Tuileries (Grand Bassin Rond & Octogonal, Orangerie, Jeu de Paume) y Rue de Rivoli.
  - 9C: Place de la Concorde (Obélisque de Louxor, 2 Fontaines, Hôtel de la Marine, Hôtel de Crillon).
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

ZONES = [
    {
        "tag": "phase9a_louvre",
        "bbox": (2.3315, 48.8580, 2.3412, 48.8648),
        "center": (2.3364, 48.8614),
        "radius_m": 450,
        "osm_out": "osm_phase9a_louvre.json",
        "ign_out": "ign_bdtopo_phase9a_louvre.geojson",
        "trees_out": "paris_trees_phase9a.json",
        "lights_out": "paris_lights_phase9a.json",
    },
    {
        "tag": "phase9b_tuileries",
        "bbox": (2.3228, 48.8600, 2.3322, 48.8672),
        "center": (2.3275, 48.8638),
        "radius_m": 480,
        "osm_out": "osm_phase9b_tuileries.json",
        "ign_out": "ign_bdtopo_phase9b_tuileries.geojson",
        "trees_out": "paris_trees_phase9b.json",
        "lights_out": "paris_lights_phase9b.json",
    },
    {
        "tag": "phase9c_concorde",
        "bbox": (2.3175, 48.8625, 2.3242, 48.8685),
        "center": (2.3212, 48.8656),
        "radius_m": 420,
        "osm_out": "osm_phase9c_concorde.json",
        "ign_out": "ign_bdtopo_phase9c_concorde.geojson",
        "trees_out": "paris_trees_phase9c.json",
        "lights_out": "paris_lights_phase9c.json",
    },
]


def _fetch_osm_tile(bbox: tuple[float, float, float, float]) -> list[dict[str, Any]]:
    w, s, e, n = bbox
    r = requests.get(
        "https://api.openstreetmap.org/api/0.6/map.json",
        params={"bbox": f"{w:.6f},{s:.6f},{e:.6f},{n:.6f}"},
        headers=UA_HEADERS,
        timeout=60,
    )
    if r.status_code == 400 and (e - w) > 0.002:
        mid = 0.5 * (w + e)
        return _fetch_osm_tile((w, s, mid + 0.0002, n)) + _fetch_osm_tile((mid - 0.0002, s, e, n))
    r.raise_for_status()
    return r.json().get("elements") or []


def fetch_osm(bbox: tuple[float, float, float, float], out_name: str) -> dict[str, int]:
    print(f"[OSM {out_name}] bbox={bbox}...", flush=True)
    raw = _fetch_osm_tile(bbox)
    merged = {(el["type"], int(el["id"])): el for el in raw}
    els = list(merged.values())
    out_path = DATA_DIR / out_name
    out_path.write_text(json.dumps({"elements": els}, ensure_ascii=False), encoding="utf-8")
    ways = sum(1 for x in els if x.get("type") == "way")
    print(f"  [OK] {out_path.name}: {len(els)} elementos, {ways} ways", flush=True)
    return {"elements": len(els), "ways": ways}


def fetch_ign(bbox: tuple[float, float, float, float], out_name: str) -> int:
    w, s, e, n = bbox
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
    out_path = DATA_DIR / out_name
    out_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    print(f"  [OK] {out_path.name}: {len(feats)} polígonos IGN BD TOPO v3", flush=True)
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
    print(f"  [OK] {out_path.name}: {len(all_records)} registros ({dataset})", flush=True)
    return len(all_records)


def main() -> None:
    summary = []
    for z in ZONES:
        o = fetch_osm(z["bbox"], z["osm_out"])
        g = fetch_ign(z["bbox"], z["ign_out"])
        t = fetch_paris_opendata("les-arbres", z["center"], z["radius_m"], z["trees_out"])
        l = fetch_paris_opendata("eclairage-public", z["center"], z["radius_m"], z["lights_out"])
        summary.append(f"{z['tag']}: OSM={o['elements']} ({o['ways']} ways) IGN={g} Trees={t} Lights={l}")
    print("\n=== RESUMEN FASE 9 COMPLETADA ===")
    for s in summary:
        print(" ", s)


if __name__ == "__main__":
    main()
