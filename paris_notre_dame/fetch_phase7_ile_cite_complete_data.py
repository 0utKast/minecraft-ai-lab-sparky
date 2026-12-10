#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Descarga los datos geoespaciales reales completos para finalizar toda la Île de la Cité:
  - Fase 7B (Punta Oeste): Place Dauphine, Rue de Harlay, Pont Neuf, Henri IV y Square du Vert-Galant.
  - Fase 7C (Punta Este): Square Jean-XXIII, Square de l'Île-de-France, Pont de l'Archevêché y Pont Saint-Louis.
(Fase 7A — Marché aux Fleurs — reutiliza `ign_bdtopo_cite_west.geojson` y `osm_cite_west.json`).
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

UA_HEADERS = {"User-Agent": "MinecraftAILab-ParisMonumental/1.0"}

ZONES = [
    {
        "tag": "west_tip",
        "bbox": (2.3385, 48.8548, 2.3442, 48.8588),
        "center": (2.3413, 48.8569),
        "radius_m": 320,
        "osm_out": "osm_cite_west_tip.json",
        "ign_out": "ign_bdtopo_cite_west_tip.geojson",
        "trees_out": "paris_trees_pont_neuf.json",
        "lights_out": "paris_lights_pont_neuf.json",
    },
    {
        "tag": "east_tip",
        "bbox": (2.3495, 48.8505, 2.3548, 48.8546),
        "center": (2.3520, 48.8524),
        "radius_m": 280,
        "osm_out": "osm_cite_east_tip.json",
        "ign_out": "ign_bdtopo_cite_east_tip.geojson",
        "trees_out": "paris_trees_cite_east.json",
        "lights_out": "paris_lights_cite_east.json",
    },
]


def fetch_osm(bbox: tuple[float, float, float, float], out_name: str) -> dict:
    w, s, e, n = bbox
    print(f"[OSM {out_name}] bbox={w},{s},{e},{n}...", flush=True)
    r = requests.get(
        "https://api.openstreetmap.org/api/0.6/map.json",
        params={"bbox": f"{w},{s},{e},{n}"},
        headers=UA_HEADERS,
        timeout=60,
    )
    r.raise_for_status()
    data = r.json()
    out_path = DATA_DIR / out_name
    out_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    els = data.get("elements") or []
    ways = [x for x in els if x.get("type") == "way"]
    print(f"  [OK] {out_path.name}: {len(els)} elementos, {len(ways)} ways")
    return {"elements": len(els), "ways": len(ways)}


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
    print(f"  [OK] {out_path.name}: {len(feats)} polígonos IGN BD TOPO v3")
    return len(feats)


def fetch_paris_opendata(dataset: str, center: tuple[float, float], radius_m: int, out_name: str) -> int:
    clon, clat = center
    base_url = f"https://opendata.paris.fr/api/explore/v2.1/catalog/datasets/{dataset}/records"
    where_clause = f"within_distance(geo_point_2d, geom'POINT({clon} {clat})', {radius_m}m)"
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


def summarize_zone(tag: str, osm_name: str, ign_name: str, keywords: tuple[str, ...]) -> None:
    osm = json.loads((DATA_DIR / osm_name).read_text(encoding="utf-8"))
    nodes = {e["id"]: (e["lat"], e["lon"]) for e in osm["elements"] if e["type"] == "node"}
    print(f"\n=== RESUMEN OSM {tag.upper()} ===")
    for e in osm["elements"]:
        if e["type"] != "way":
            continue
        tags = e.get("tags", {})
        nm = tags.get("name", "")
        if any(k in nm for k in keywords) or tags.get("leisure") in ("park", "garden"):
            pts = [latlon_to_mc(*nodes[nid]) for nid in e.get("nodes", []) if nid in nodes]
            if not pts:
                continue
            xs = [p[0] for p in pts]; zs = [p[1] for p in pts]
            print(f"  Way {e['id']:10d} | {nm[:34]:34s} | X=[{min(xs):7.1f},{max(xs):7.1f}] Z=[{min(zs):7.1f},{max(zs):7.1f}] pts={len(pts)} tags={ {k:tags[k] for k in tags if k in ('highway','bridge','leisure','natural','building')} }")

    ign = json.loads((DATA_DIR / ign_name).read_text(encoding="utf-8"))
    feats = ign.get("features") or []
    print(f"=== IGN EDIFICIOS GRANDES {tag.upper()} ({len(feats)} total) ===")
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
        if w > 18 or d > 18 or h >= 18.0:
            print(f"  IGN[{idx:3d}] h={h:5.1f}m | X=[{min(xs):7.1f},{max(xs):7.1f}] Z=[{min(zs):7.1f},{max(zs):7.1f}]")


def append_attribution(stats: dict[str, dict[str, int]]) -> None:
    att_path = BASE_DIR / "ATTRIBUTION_LICENSES.md"
    txt = att_path.read_text(encoding="utf-8")
    marker = "## Île de la Cité Completa (Fases 7A/7B/7C — Marché aux Fleurs, Pont Neuf, Dauphine, Vert-Galant y Punta Este)"
    w = stats["west_tip"]
    e = stats["east_tip"]
    section = f"""
{marker}
- **OpenStreetMap API v0.6 (`ODbL 1.0`):** Punta Oeste `{w['elements']}` elementos (`{w['ways']}` ways) + Punta Este `{e['elements']}` elementos (`{e['ways']}` ways).
- **IGN France BD TOPO® v3 (`Licence Ouverte Etalab 2.0`):** `{w['ign']}` polígonos en Punta Oeste + `{e['ign']}` en Punta Este con cotas reales.
- **Ville de Paris Open Data (`ODbL 1.0`):** `{w['trees'] + e['trees']}` árboles (`les-arbres`) y `{w['lights'] + e['lights']}` farolas (`eclairage-public`) en las dos puntas de la isla.
"""
    if marker in txt:
        txt = txt.split(marker)[0].rstrip() + "\n" + section
    else:
        txt = txt.rstrip() + "\n" + section
    att_path.write_text(txt, encoding="utf-8")
    print("[OK] Actualizado ATTRIBUTION_LICENSES.md")


def main() -> None:
    stats: dict[str, dict[str, int]] = {}
    for z in ZONES:
        o = fetch_osm(z["bbox"], z["osm_out"])
        i = fetch_ign(z["bbox"], z["ign_out"])
        t = fetch_paris_opendata("les-arbres", z["center"], z["radius_m"], z["trees_out"])
        l = fetch_paris_opendata("eclairage-public", z["center"], z["radius_m"], z["lights_out"])
        stats[z["tag"]] = {"elements": o["elements"], "ways": o["ways"], "ign": i, "trees": t, "lights": l}
    append_attribution(stats)

    summarize_zone(
        "west_tip",
        "osm_cite_west_tip.json",
        "ign_bdtopo_cite_west_tip.geojson",
        ("Pont Neuf", "Vert-Galant", "Dauphine", "Henri IV", "Harlay", "Horloge", "Orfèvres", "Conti", "Louvre", "Mégisserie"),
    )
    summarize_zone(
        "east_tip",
        "osm_cite_east_tip.json",
        "ign_bdtopo_cite_east_tip.geojson",
        ("Jean-XXIII", "Jean XXIII", "Île-de-France", "Archevêché", "Saint-Louis", "Tournelle", "Fleurs", "Chanoinesse", "Mémorial", "Déportation"),
    )
    print("[FASE 7 DATOS OK]")


if __name__ == "__main__":
    main()
