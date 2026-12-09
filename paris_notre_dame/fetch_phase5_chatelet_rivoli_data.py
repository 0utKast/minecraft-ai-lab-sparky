#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Descarga los datos geoespaciales reales de la Fase 5 de París Monumental:
Rue de Rivoli (este->oeste), Tour Saint-Jacques, Place du Châtelet,
Théâtre du Châtelet, Théâtre de la Ville, Fontaine du Palmier y Pont au Change.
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
sys.path.insert(0, str(BASE_DIR))

from paris_coords import latlon_to_mc  # noqa: E402

BBOX_LONLAT = (2.3435, 48.8548, 2.3520, 48.8608)
CENTER_LON, CENTER_LAT = 2.3474, 48.8576
UA_HEADERS = {"User-Agent": "MinecraftAILab-ParisMonumental/1.0"}


def fetch_osm() -> dict:
    w, s, e, n = BBOX_LONLAT
    print(f"[OSM Fase 5] Descargando bbox={w},{s},{e},{n}...", flush=True)
    r = requests.get(
        "https://api.openstreetmap.org/api/0.6/map.json",
        params={"bbox": f"{w},{s},{e},{n}"},
        headers=UA_HEADERS,
        timeout=60,
    )
    r.raise_for_status()
    data = r.json()
    out_path = DATA_DIR / "osm_chatelet_rivoli.json"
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
            "COUNT": 2000,
        },
        headers=UA_HEADERS,
        timeout=60,
    )
    r.raise_for_status()
    data = r.json()
    feats = data.get("features") or []
    out_path = DATA_DIR / "ign_bdtopo_chatelet_rivoli.geojson"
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
    marker = "## Extensión Oeste (Fase 5 — Rue de Rivoli, Tour Saint-Jacques y Place du Châtelet)"
    section = f"""
{marker}
- **OpenStreetMap API v0.6 (`ODbL 1.0`):** `{osm_stats['elements']}` elementos (`{osm_stats['ways']}` ways) en el corredor Rue de Rivoli -> Tour Saint-Jacques -> Place du Châtelet y Pont au Change.
- **IGN France BD TOPO® v3 (`Licence Ouverte Etalab 2.0`):** `{ign_count}` polígonos edificados con cotas métricas reales.
- **Ville de Paris Open Data (`ODbL 1.0`):** `{trees}` árboles (`les-arbres`) y `{lights}` farolas (`eclairage-public`) en un radio de `340 m` alrededor de Place du Châtelet.
"""
    if marker in txt:
        txt = txt.split(marker)[0].rstrip() + "\n" + section
    else:
        txt = txt.rstrip() + "\n" + section
    att_path.write_text(txt, encoding="utf-8")
    print("[OK] Actualizado ATTRIBUTION_LICENSES.md")


def summarize_landmarks() -> None:
    ign = json.loads((DATA_DIR / "ign_bdtopo_chatelet_rivoli.geojson").read_text(encoding="utf-8"))
    feats = ign.get("features") or []
    print("\n=== MONUMENTOS IGN CANDIDATOS (>18m o cercanos a Châtelet / Saint-Jacques) ===")
    for idx, feat in enumerate(feats):
        props = feat.get("properties") or {}
        h = float(props.get("hauteur") or 0.0)
        geom = feat.get("geometry") or {}
        coords = geom.get("coordinates") or []
        ring = coords[0] if geom.get("type") == "Polygon" else (coords[0][0] if coords else [])
        if not ring:
            continue
        pts = [latlon_to_mc(c[1], c[0]) for c in ring if len(c) >= 2]
        xs = [p[0] for p in pts]
        zs = [p[1] for p in pts]
        cx, cz = sum(xs) / len(xs), sum(zs) / len(zs)
        w, d = max(xs) - min(xs), max(zs) - min(zs)
        near_stj = abs(cx - (-307)) < 35 and abs(cz - (-704)) < 35
        near_chatelet = -610 <= cx <= -330 and -620 <= cz <= -490 and w > 30
        if h >= 35.0 or near_stj or near_chatelet:
            print(f"  IGN[{idx:3d}] h={h:5.1f}m | X=[{min(xs):6.1f},{max(xs):6.1f}] (w={w:5.1f}) Z=[{min(zs):6.1f},{max(zs):6.1f}] (d={d:5.1f}) ctr=({cx:6.1f},{cz:6.1f})")


def main() -> None:
    osm_stats = fetch_osm()
    ign_count = fetch_ign_bdtopo()
    trees = fetch_paris_opendata_paged("les-arbres", 340, "paris_trees_chatelet.json")
    lights = fetch_paris_opendata_paged("eclairage-public", 340, "paris_lights_chatelet.json")
    append_attribution(osm_stats, ign_count, trees, lights)
    summarize_landmarks()
    print("[FASE 5 DATOS OK]")


if __name__ == "__main__":
    main()
