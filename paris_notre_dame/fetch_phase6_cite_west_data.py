#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Descarga los datos geoespaciales reales de la Fase 6 de París Monumental:
Île de la Cité Oeste — La Conciergerie, Tour de l'Horloge, Tours César/Argent/Bonbec,
Tribunal de Commerce, Boulevard du Palais, Palais de Justice, Cour de Mai,
La Sainte-Chapelle, Quai des Orfèvres y Pont Saint-Michel.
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

BBOX_LONLAT = (2.3418, 48.8528, 2.3488, 48.8576)
CENTER_LON, CENTER_LAT = 2.3452, 48.8554
UA_HEADERS = {"User-Agent": "MinecraftAILab-ParisMonumental/1.0"}


def fetch_osm() -> dict:
    w, s, e, n = BBOX_LONLAT
    print(f"[OSM Fase 6] Descargando bbox={w},{s},{e},{n}...", flush=True)
    r = requests.get(
        "https://api.openstreetmap.org/api/0.6/map.json",
        params={"bbox": f"{w},{s},{e},{n}"},
        headers=UA_HEADERS,
        timeout=60,
    )
    r.raise_for_status()
    data = r.json()
    out_path = DATA_DIR / "osm_cite_west.json"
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
    out_path = DATA_DIR / "ign_bdtopo_cite_west.geojson"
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
    marker = "## Extensión Île de la Cité Oeste (Fase 6 — Conciergerie, Sainte-Chapelle y Palais de Justice)"
    section = f"""
{marker}
- **OpenStreetMap API v0.6 (`ODbL 1.0`):** `{osm_stats['elements']}` elementos (`{osm_stats['ways']}` ways) en el corredor Boulevard du Palais -> Conciergerie -> Sainte-Chapelle -> Pont Saint-Michel.
- **IGN France BD TOPO® v3 (`Licence Ouverte Etalab 2.0`):** `{ign_count}` polígonos edificados con cotas métricas reales.
- **Ville de Paris Open Data (`ODbL 1.0`):** `{trees}` árboles (`les-arbres`) y `{lights}` farolas (`eclairage-public`) en un radio de `320 m` sobre la Île de la Cité Oeste.
"""
    if marker in txt:
        txt = txt.split(marker)[0].rstrip() + "\n" + section
    else:
        txt = txt.rstrip() + "\n" + section
    att_path.write_text(txt, encoding="utf-8")
    print("[OK] Actualizado ATTRIBUTION_LICENSES.md")


def summarize_landmarks() -> None:
    ign = json.loads((DATA_DIR / "ign_bdtopo_cite_west.geojson").read_text(encoding="utf-8"))
    feats = ign.get("features") or []
    print("\n=== MONUMENTOS IGN EN ÎLE DE LA CITÉ OESTE ===")
    for idx, feat in enumerate(feats):
        props = feat.get("properties") or {}
        h = float(props.get("hauteur") or 0.0)
        geom = feat.get("geometry") or {}
        coords = geom.get("coordinates") or []
        ring = coords[0] if geom.get("type") == "Polygon" else (coords[0][0] if coords else [])
        if not ring:
            continue
        pts = [latlon_to_mc(c[1], c[0]) for c in ring if len(c) >= 2]
        xs = [p[0] for p in pts]; zs = [p[1] for p in pts]
        w, d = max(xs) - min(xs), max(zs) - min(zs)
        cx, cz = sum(xs) / len(xs), sum(zs) / len(zs)
        if -730 <= cx <= -230 and -330 <= cz <= 70 and (w > 25 or d > 25 or h >= 20.0):
            print(f"  IGN[{idx:3d}] h={h:5.1f}m | X=[{min(xs):6.1f},{max(xs):6.1f}] (w={w:5.1f}) Z=[{min(zs):6.1f},{max(zs):6.1f}] (d={d:5.1f}) ctr=({cx:6.1f},{cz:6.1f})")

    osm = json.loads((DATA_DIR / "osm_cite_west.json").read_text(encoding="utf-8"))
    nodes = {e["id"]: (e["lat"], e["lon"]) for e in osm["elements"] if e["type"] == "node"}
    print("\n=== WAYS OSM CLAVE FASE 6 ===")
    for e in osm["elements"]:
        if e["type"] != "way":
            continue
        tags = e.get("tags", {})
        nm = tags.get("name", "")
        if any(k in nm for k in ("Conciergerie", "Horloge", "César", "Argent", "Bonbec", "Sainte-Chapelle", "Palais", "Tribunal", "Orfèvres", "Saint-Michel", "Cour de Mai", "Corse", "Conti", "Grands Augustins")) or tags.get("building:part"):
            pts = [latlon_to_mc(*nodes[nid]) for nid in e.get("nodes", []) if nid in nodes]
            if not pts:
                continue
            xs = [p[0] for p in pts]; zs = [p[1] for p in pts]
            if min(xs) > -750 and max(xs) < -200 and min(zs) > -340 and max(zs) < 210:
                print(f"  Way {e['id']:10d} | {nm[:32]:32s} | X=[{min(xs):6.1f},{max(xs):6.1f}] Z=[{min(zs):6.1f},{max(zs):6.1f}] tags={dict(list(tags.items())[:5])}")


def main() -> None:
    osm_stats = fetch_osm()
    ign_count = fetch_ign_bdtopo()
    trees = fetch_paris_opendata_paged("les-arbres", 320, "paris_trees_cite_west.json")
    lights = fetch_paris_opendata_paged("eclairage-public", 320, "paris_lights_cite_west.json")
    append_attribution(osm_stats, ign_count, trees, lights)
    summarize_landmarks()
    print("[FASE 6 DATOS OK]")


if __name__ == "__main__":
    main()
