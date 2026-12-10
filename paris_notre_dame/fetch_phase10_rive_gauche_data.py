#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Descarga datos geoespaciales reales (OSM + IGN BD TOPO v3 + Open Data Paris) para la Fase 10 (Rive Gauche):
  - 10A: Pont de la Concorde Sur, Palais Bourbon (Assemblée Nationale), Hôtel de Lassay, Quai d'Orsay.
  - 10B: Passerelle Léopold-Sédar-Senghor, Légion d'Honneur, Musée d'Orsay, Pont Royal, Quai Anatole France.
  - 10C: Quai Voltaire, Pont du Carrousel, Quai Malaquais, École des Beaux-Arts, Pont des Arts, Institut de France, Quai de Conti Oeste.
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

UA_HEADERS = {"User-Agent": "MinecraftAILab-ParisMonumental/1.0"}

ZONES = [
    {
        "tag": "phase10a_bourbon",
        "bbox": (2.3155, 48.8590, 2.3245, 48.8648),
        "center": (2.3195, 48.8618),
        "radius_m": 450,
        "osm_out": "osm_phase10a_bourbon.json",
        "ign_out": "ign_bdtopo_phase10a_bourbon.geojson",
        "trees_out": "paris_trees_phase10a.json",
        "lights_out": "paris_lights_phase10a.json",
    },
    {
        "tag": "phase10b_orsay",
        "bbox": (2.3235, 48.8575, 2.3315, 48.8628),
        "center": (2.3270, 48.8600),
        "radius_m": 450,
        "osm_out": "osm_phase10b_orsay.json",
        "ign_out": "ign_bdtopo_phase10b_orsay.geojson",
        "trees_out": "paris_trees_phase10b.json",
        "lights_out": "paris_lights_phase10b.json",
    },
    {
        "tag": "phase10c_institut",
        "bbox": (2.3305, 48.8555, 2.3405, 48.8608),
        "center": (2.3355, 48.8580),
        "radius_m": 480,
        "osm_out": "osm_phase10c_institut.json",
        "ign_out": "ign_bdtopo_phase10c_institut.geojson",
        "trees_out": "paris_trees_phase10c.json",
        "lights_out": "paris_lights_phase10c.json",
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
    if r.status_code == 400:
        if (e - w) > (n - s) and (e - w) > 0.0015:
            mid = 0.5 * (w + e)
            return _fetch_osm_tile((w, s, mid + 0.0002, n)) + _fetch_osm_tile((mid - 0.0002, s, e, n))
        if (n - s) > 0.0015:
            mid = 0.5 * (s + n)
            return _fetch_osm_tile((w, s, e, mid + 0.0002)) + _fetch_osm_tile((w, mid - 0.0002, e, n))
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
    print("\n=== RESUMEN FASE 10 COMPLETADA ===")
    for s in summary:
        print(" ", s)


if __name__ == "__main__":
    main()
