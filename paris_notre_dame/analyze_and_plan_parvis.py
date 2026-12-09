#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Analiza los datos descargados (OSM, IGN BD TOPO v3, Open Data Paris) sobre el
sistema de coordenadas 1.5:1 centrado en Point Zéro `(0, 0)` y genera:
  - `data/parvis_master_metrics.json` con dimensiones exactas en metros y bloques.
  - `plano_maestro_notre_dame_1_5x.png` (2400x1800) con edificios, alturas IGN,
    Sena, puentes, árboles reales, farolas, Point Zéro y cajas de las 5 fases.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from paris_coords import (
    ORIGIN_LAT,
    ORIGIN_LON,
    ROTATION_DEG,
    SCALE,
    Y_PARVIS,
    Y_QUAI_BAS,
    Y_SEINE_BED,
    Y_SEINE_WATER,
    latlon_to_mc,
)

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"


def load_json(name: str) -> dict:
    return json.loads((DATA_DIR / name).read_text(encoding="utf-8"))


def bbox_mc(pts: list[tuple[float, float]]) -> dict:
    xs = [p[0] for p in pts]
    zs = [p[1] for p in pts]
    return {
        "xmin": round(min(xs), 1),
        "xmax": round(max(xs), 1),
        "zmin": round(min(zs), 1),
        "zmax": round(max(zs), 1),
        "w_blocks": round(max(xs) - min(xs), 1),
        "d_blocks": round(max(zs) - min(zs), 1),
    }


def main() -> None:
    osm = load_json("osm_notre_dame.json")
    ign = load_json("ign_bdtopo_buildings.geojson")
    trees_ds = load_json("paris_trees.json")
    lights_ds = load_json("paris_lights.json")
    fountains_ds = load_json("paris_fountains.json")

    els = osm.get("elements") or []
    nodes = {e["id"]: (e["lat"], e["lon"]) for e in els if e.get("type") == "node"}
    ways = {e["id"]: e for e in els if e.get("type") == "way"}

    # Transformar polígonos IGN BD TOPO con alturas reales
    ign_polys: list[tuple[list[tuple[float, float]], float, str]] = []
    for feat in ign.get("features") or []:
        props = feat.get("properties") or {}
        h_m = float(props.get("hauteur") or 12.0)
        usage = str(props.get("usage_1") or "")
        geom = feat.get("geometry") or {}
        gtype = geom.get("type")
        coords = geom.get("coordinates") or []
        rings = []
        if gtype == "Polygon" and coords:
            rings = [coords[0]]
        elif gtype == "MultiPolygon" and coords:
            rings = [poly[0] for poly in coords if poly]
        for ring in rings:
            pts = [latlon_to_mc(c[1], c[0]) for c in ring if len(c) >= 2]
            if len(pts) >= 3:
                ign_polys.append((pts, h_m, usage))

    # Extraer sub-partes de Notre-Dame y elementos notables de OSM
    cathedral_way = ways.get(201611261)
    cathedral_pts = [latlon_to_mc(*nodes[n]) for n in cathedral_way["nodes"] if n in nodes] if cathedral_way else []
    cathedral_parts = []
    parvis_pedestrian = []
    bridges_polys = []
    rivers_lines = []
    charlemagne_pts = []
    crypt_pts = []
    key_buildings = []

    for w in ways.values():
        tags = w.get("tags") or {}
        pts = [latlon_to_mc(*nodes[n]) for n in w.get("nodes", []) if n in nodes]
        if len(pts) < 2:
            continue
        name = tags.get("name", "")
        if "building:part" in tags and w["id"] != 201611261:
            xs = [p[0] for p in pts]
            zs = [p[1] for p in pts]
            cx = sum(xs) / len(xs)
            cz = sum(zs) / len(zs)
            if 25 <= cx <= 260 and -50 <= cz <= 100:
                h_m = float(tags.get("height") or 33.0)
                cathedral_parts.append((pts, h_m, w["id"]))
        if "Parvis" in name and tags.get("highway") == "pedestrian":
            parvis_pedestrian.append(pts)
        if tags.get("man_made") == "bridge":
            bridges_polys.append((pts, name))
        if tags.get("waterway") == "river":
            rivers_lines.append((pts, name))
        if "Charlemagne" in name:
            charlemagne_pts = pts
        if "Crypte archéologique" in name:
            crypt_pts = pts
        if name in ("Hôtel-Dieu", "Cathédrale Notre-Dame de Paris") and tags.get("building"):
            key_buildings.append((name, bbox_mc(pts)))

    # Árboles, farolas y fuentes en coordenadas MC
    trees_mc = []
    for rec in trees_ds.get("results") or []:
        gp = rec.get("geo_point_2d")
        if gp:
            x, z = latlon_to_mc(gp["lat"], gp["lon"])
            trees_mc.append((x, z, float(rec.get("hauteurenm") or 10.0), rec.get("libellefrancais") or "Arbre"))

    lights_mc = []
    for rec in lights_ds.get("results") or []:
        gp = rec.get("geo_point_2d")
        if gp:
            x, z = latlon_to_mc(gp["lat"], gp["lon"])
            lights_mc.append((x, z))

    fountains_mc = []
    for rec in fountains_ds.get("results") or []:
        gp = rec.get("geo_point_2d")
        if gp:
            x, z = latlon_to_mc(gp["lat"], gp["lon"])
            fountains_mc.append((x, z))

    # Métricas consolidadas
    cat_box = bbox_mc(cathedral_pts) if cathedral_pts else {}
    metrics = {
        "scale": SCALE,
        "origin_point_zero": {"lat": ORIGIN_LAT, "lon": ORIGIN_LON, "mc": [0, 0]},
        "rotation_deg": ROTATION_DEG,
        "vertical_levels_y": {
            "parvis": Y_PARVIS,
            "quai_bas": Y_QUAI_BAS,
            "seine_water": Y_SEINE_WATER,
            "seine_bed": Y_SEINE_BED,
            "notre_dame_spire_y": round(Y_PARVIS + 96 * SCALE),
        },
        "cathedral_bbox_blocks": cat_box,
        "parvis_approx_zone_blocks": {"xmin": -155, "xmax": 40, "zmin": -70, "zmax": 95},
        "counts": {
            "ign_buildings": len(ign_polys),
            "notre_dame_osm_parts": len(cathedral_parts),
            "trees": len(trees_mc),
            "lights": len(lights_mc),
            "fountains": len(fountains_mc),
        },
        "key_buildings": dict(key_buildings),
    }
    (DATA_DIR / "parvis_master_metrics.json").write_text(json.dumps(metrics, indent=2, ensure_ascii=False), encoding="utf-8")

    # Renderizar Plano Maestro 2D (2400x1800)
    W, H = 2400, 1800
    # Ventana del plano en bloques Minecraft: X in [-260, +340] (600 bl), Z in [-200, +250] (450 bl)
    X_MIN, X_MAX = -260.0, 340.0
    Z_MIN, Z_MAX = -200.0, 250.0
    PAD_L, PAD_T, PAD_R, PAD_B = 90, 110, 90, 90
    PLOT_W = W - PAD_L - PAD_R
    PLOT_H = H - PAD_T - PAD_B
    px_per_bl = min(PLOT_W / (X_MAX - X_MIN), PLOT_H / (Z_MAX - Z_MIN))

    def to_px(x: float, z: float) -> tuple[float, float]:
        return PAD_L + (x - X_MIN) * px_per_bl, PAD_T + (z - Z_MIN) * px_per_bl

    img = Image.new("RGB", (W, H), (14, 18, 25))
    draw = ImageDraw.Draw(img, "RGBA")

    try:
        f_title = ImageFont.truetype(r"C:\Windows\Fonts\segoeuib.ttf", 34)
        f_sub = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 20)
        f_lbl = ImageFont.truetype(r"C:\Windows\Fonts\segoeuib.ttf", 19)
        f_sm = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 15)
    except Exception:
        f_title = f_sub = f_lbl = f_sm = ImageFont.load_default()

    # Rejilla cada 50 bloques
    for gx in range(-250, 351, 50):
        px, _ = to_px(gx, Z_MIN)
        col = (60, 75, 95, 160) if gx == 0 else (30, 38, 50, 140)
        draw.line([(px, PAD_T), (px, H - PAD_B)], fill=col, width=2 if gx == 0 else 1)
        draw.text((px - 18, H - PAD_B + 10), f"X={gx}", fill=(160, 175, 195), font=f_sm)
    for gz in range(-200, 251, 50):
        _, py = to_px(X_MIN, gz)
        col = (60, 75, 95, 160) if gz == 0 else (30, 38, 50, 140)
        draw.line([(PAD_L, py), (W - PAD_R, py)], fill=col, width=2 if gz == 0 else 1)
        draw.text((16, py - 8), f"Z={gz}", fill=(160, 175, 195), font=f_sm)

    # Sena (ejes de agua OSM dibujados con grosor realista de brazo del río ~55m = 82 bloques / brazo grande ~120 bl)
    for pts, rname in rivers_lines:
        px_pts = [to_px(x, z) for x, z in pts]
        width_px = int(85 * px_per_bl) if "Monnaie" in rname else int(65 * px_per_bl)
        draw.line(px_pts, fill=(22, 68, 108, 175), width=max(10, width_px), joint="curve")

    # Polígonos IGN BD TOPO coloreados por altura real
    for pts, h_m, usage in ign_polys:
        xs = [p[0] for p in pts]
        zs = [p[1] for p in pts]
        if max(xs) < X_MIN - 20 or min(xs) > X_MAX + 20 or max(zs) < Z_MIN - 20 or min(zs) > Z_MAX + 20:
            continue
        px_pts = [to_px(x, z) for x, z in pts]
        if h_m >= 50:
            fill = (212, 175, 95, 195)
        elif h_m >= 28:
            fill = (176, 152, 112, 185)
        elif h_m >= 16:
            fill = (118, 112, 104, 175)
        else:
            fill = (82, 86, 94, 165)
        draw.polygon(px_pts, fill=fill, outline=(225, 220, 205, 180))

    # Contorno exacto de Notre-Dame y sus sub-partes 3D
    if cathedral_pts:
        draw.polygon([to_px(x, z) for x, z in cathedral_pts], fill=(232, 206, 142, 160), outline=(255, 232, 165, 255))
    for pts, h_m, _ in cathedral_parts:
        alpha = 210 if h_m >= 40 else 135
        col = (255, 214, 102, alpha) if h_m >= 60 else (238, 196, 128, alpha)
        draw.polygon([to_px(x, z) for x, z in pts], fill=col, outline=(70, 50, 25, 200))

    # Puentes sobre el Sena
    for pts, bname in bridges_polys:
        draw.polygon([to_px(x, z) for x, z in pts], fill=(168, 158, 138, 220), outline=(240, 230, 205, 255))

    # Cripta arqueológica y Carlomagno
    if crypt_pts:
        draw.polygon([to_px(x, z) for x, z in crypt_pts], fill=(95, 185, 225, 70), outline=(95, 185, 225, 230))
    if charlemagne_pts:
        cx = sum(p[0] for p in charlemagne_pts) / len(charlemagne_pts)
        cz = sum(p[1] for p in charlemagne_pts) / len(charlemagne_pts)
        px, py = to_px(cx, cz)
        draw.ellipse([px - 9, py - 9, px + 9, py + 9], fill=(255, 190, 60, 255), outline=(255, 255, 255, 255))

    # Farolas públicas reales
    for x, z in lights_mc:
        if X_MIN <= x <= X_MAX and Z_MIN <= z <= Z_MAX:
            px, py = to_px(x, z)
            draw.ellipse([px - 3, py - 3, px + 3, py + 3], fill=(255, 238, 120, 220))

    # Árboles reales
    for x, z, hm, _ in trees_mc:
        if X_MIN <= x <= X_MAX and Z_MIN <= z <= Z_MAX:
            px, py = to_px(x, z)
            rad = max(5, min(14, hm * 0.55))
            draw.ellipse([px - rad, py - rad, px + rad, py + rad], fill=(64, 178, 102, 185), outline=(145, 240, 170, 220))

    # Caja del área prioritaria Fase 1..4 del Parvis + Notre-Dame
    phases = [
        ("FASE 1: Parvis, Trazas Medievales, Point Zero y Muelles/Puentes", -165, -75, 290, 160, (70, 215, 255, 230)),
        ("FASE 2: Catedral Notre-Dame (Blender 5.3 + Interior Visitable)", 32, -36, 248, 88, (255, 200, 75, 245)),
        ("FASE 3: Hotel-Dieu, Prefecture y Fachadas Haussmann", -235, -165, 248, 225, (185, 130, 255, 220)),
    ]
    for label, x0, z0, x1, z1, col in phases:
        p0 = to_px(x0, z0)
        p1 = to_px(x1, z1)
        draw.rectangle([p0[0], p0[1], p1[0], p1[1]], outline=col, width=3)

    # Point Zero marker en (0, 0)
    px0, py0 = to_px(0, 0)
    draw.ellipse([px0 - 12, py0 - 12, px0 + 12, py0 + 12], fill=(255, 70, 70, 230), outline=(255, 245, 190, 255), width=3)
    draw.text((px0 + 16, py0 - 12), "Point Zero (0, 0) | Y=64", fill=(255, 240, 170), font=f_lbl)

    # Etiquetas de zonas reales
    labels = [
        ("PARVIS NOTRE-DAME\n(Place Jean-Paul II)", -68, 12, (230, 245, 255)),
        ("CATHEDRALE NOTRE-DAME\n(~204 x 119 x 144 bl)", 140, 18, (255, 232, 165)),
        ("HOTEL-DIEU\n(Norte del Parvis)", -75, -118, (215, 210, 245)),
        ("PREFECTURE DE POLICE", -210, -82, (215, 210, 245)),
        ("Cripta Arqueologica\n(bajo Parvis Oeste)", -135, 18, (130, 225, 255)),
        ("Carlomagno", -10, 62, (255, 210, 120)),
        ("LA SEINE (Bras de la Monnaie)", -130, 118, (150, 215, 255)),
        ("Petit-Pont", -142, 148, (240, 232, 210)),
        ("Pont au Double", 22, 128, (240, 232, 210)),
        ("SQUARE JEAN-XXIII", 215, 108, (165, 245, 185)),
    ]
    for txt, lx, lz, col in labels:
        px, py = to_px(lx, lz)
        draw.rectangle([px - 6, py - 4, px + 245, py + (44 if "\n" in txt else 26)], fill=(10, 14, 20, 185))
        draw.text((px, py), txt, fill=col, font=f_lbl)

    # Cabecera y leyenda
    draw.text(
        (PAD_L, 20),
        "PARIS MONUMENTAL — PLANO MAESTRO 2D (ESCALA 1.5:1 | ROTACION +24.5° | ORIGEN POINT ZERO)",
        fill=(248, 236, 196),
        font=f_title,
    )
    draw.text(
        (PAD_L, 66),
        f"Datos Reales: OSM ({len(ways)} ways) + IGN BD TOPO ({len(ign_polys)} edificios) + Paris Arbres ({len(trees_mc)}) + Eclairage ({len(lights_mc)}) | Y_Parvis=64 | Aguja~Y=208",
        fill=(145, 215, 245),
        font=f_sub,
    )

    out_png = BASE_DIR / "plano_maestro_notre_dame_1_5x.png"
    img.save(out_png, format="PNG", optimize=True)
    print(f"[PLANO MAESTRO OK] {out_png} | Cathedral bbox blocks: {cat_box}")
    print(json.dumps(metrics, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
