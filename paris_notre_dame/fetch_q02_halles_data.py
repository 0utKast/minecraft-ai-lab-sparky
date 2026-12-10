#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Descarga datos geoespaciales reales (OSM + IGN BD TOPO v3 + Open Data Paris) para el
Quartier 02 — Halles (1er ARR.), cubriendo de Oratoire du Louvre y Galerie Véro-Dodat
hasta Bourse de Commerce, Saint-Eustache, Canopée, Fontaine des Innocents,
Boulevard de Sébastopol y Saint-Leu-Saint-Gilles.

Uso:
  python paris_notre_dame/fetch_q02_halles_data.py
"""

from __future__ import annotations

import json
import sys
import time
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
        "tag": "q02_halles_west",
        "bbox": (2.3370, 48.8575, 2.3454, 48.8675),
        "center": (2.3412, 48.8625),
        "radius_m": 680,
        "osm_out": "osm_q02_halles_west.json",
        "ign_out": "ign_bdtopo_q02_halles_west.geojson",
        "trees_out": "paris_trees_q02_halles_west.json",
        "lights_out": "paris_lights_q02_halles_west.json",
    },
    {
        "tag": "q02_halles_east",
        "bbox": (2.3446, 48.8575, 2.3530, 48.8675),
        "center": (2.3488, 48.8625),
        "radius_m": 680,
        "osm_out": "osm_q02_halles_east.json",
        "ign_out": "ign_bdtopo_q02_halles_east.geojson",
        "trees_out": "paris_trees_q02_halles_east.json",
        "lights_out": "paris_lights_q02_halles_east.json",
    },
]


def _get_with_retry(url: str, params: dict[str, Any], timeout: int = 60) -> requests.Response:
    for attempt in range(4):
        try:
            r = requests.get(url, params=params, headers=UA_HEADERS, timeout=timeout)
            if r.status_code in (429, 500, 502, 503, 504):
                if attempt < 3:
                    wait = 2.0 * (attempt + 1)
                    time.sleep(wait)
                    continue
            return r
        except requests.RequestException:
            if attempt == 3:
                raise
            time.sleep(2.0 * (attempt + 1))
    raise RuntimeError(f"Reintentos agotados para {url}")


def _fetch_osm_tile(bbox: tuple[float, float, float, float]) -> list[dict[str, Any]]:
    w, s, e, n = bbox
    r = _get_with_retry(
        "https://api.openstreetmap.org/api/0.6/map.json",
        params={"bbox": f"{w:.6f},{s:.6f},{e:.6f},{n:.6f}"},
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


def _fetch_ign_tile(bbox: tuple[float, float, float, float]) -> list[dict[str, Any]]:
    w, s, e, n = bbox
    r = _get_with_retry(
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
        timeout=60,
    )
    r.raise_for_status()
    feats = r.json().get("features") or []
    # Si alcanza COUNT=2000 y la caja aún admite subdivisión, dividir en dos para cero truncamiento
    if len(feats) >= 2000 and max(e - w, n - s) > 0.0012:
        if (e - w) >= (n - s):
            mid = 0.5 * (w + e)
            return _fetch_ign_tile((w, s, mid + 0.0001, n)) + _fetch_ign_tile((mid - 0.0001, s, e, n))
        mid = 0.5 * (s + n)
        return _fetch_ign_tile((w, s, e, mid + 0.0001)) + _fetch_ign_tile((w, mid - 0.0001, e, n))
    return feats


def fetch_ign(bbox: tuple[float, float, float, float], out_name: str) -> int:
    raw_feats = _fetch_ign_tile(bbox)
    dedup: dict[str, dict[str, Any]] = {}
    for idx, f in enumerate(raw_feats):
        fid = str(f.get("id") or (f.get("properties") or {}).get("cleabs") or f"idx_{idx}")
        dedup[fid] = f
    feats = list(dedup.values())
    out_path = DATA_DIR / out_name
    out_path.write_text(json.dumps({"type": "FeatureCollection", "features": feats}, ensure_ascii=False), encoding="utf-8")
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
        r = _get_with_retry(base_url, params={"where": where_clause, "limit": 100, "offset": offset}, timeout=30)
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
    print("\n=== RESUMEN DESCARGA QUARTIER 2 (HALLES) ===")
    for s in summary:
        print(" ", s)


if __name__ == "__main__":
    main()
