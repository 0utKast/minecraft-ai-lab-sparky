#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Proyecto Villa Costera — Fase 4 v2: Diseñador del Plano Urbano 2D (Barrios Oeste y Este).

Renderiza villa_costera/plan_urbano_barrios_v2.png sobre el relieve real de
terrain_plan.json antes de reconstruir en 3D, priorizando calles anchas (4-5b),
plazuelas de barrio y parques costeros (~75% espacio abierto / ~25% edificios).
NO toca Minecraft.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont

VILLA_DIR = Path(__file__).resolve().parent
PLAN_PATH = VILLA_DIR / "terrain_plan.json"
OUT_PNG = VILLA_DIR / "plan_urbano_barrios_v2.png"


def load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        [r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\arialbd.ttf"]
        if bold
        else [r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\arial.ttf"]
    )
    for fp in candidates:
        if Path(fp).is_file():
            try:
                return ImageFont.truetype(fp, size=size)
            except Exception:
                pass
    return ImageFont.load_default()


def main() -> None:
    plan = json.loads(PLAN_PATH.read_text(encoding="utf-8"))
    ox, oz, size = int(plan["origin_x"]), int(plan["origin_z"]), int(plan["size"])
    sea = int(plan["sea_level"])
    heights = plan["heights"]

    def h_at(x: int, z: int) -> int:
        ix, iz = x - ox, z - oz
        if 0 <= ix < size and 0 <= iz < size:
            return int(heights[iz][ix])
        return 56

    # Encuadre del plano urbano: X=142..224 (83), Z=-136..-58 (79)
    x0, x1 = 142, 224
    z0, z1 = -136, -58
    mw, mh = x1 - x0 + 1, z1 - z0 + 1
    sc = 11  # 83*11 = 913 px ancho x 79*11 = 869 px alto

    base = np.zeros((mh, mw, 3), dtype=np.uint8)
    # 1. Terreno base y agua
    for z in range(z0, z1 + 1):
        for x in range(x0, x1 + 1):
            h = h_at(x, z)
            if h < sea:
                base[z - z0, x - x0] = (30, 88, 166)
            elif h == sea:
                base[z - z0, x - x0] = (224, 206, 146)
            else:
                k = min(1.0, (h - sea) / 18.0)
                base[z - z0, x - x0] = (int(78 + k * 46), int(126 + k * 28), int(68 + k * 24))

    # 2. Contexto existente intacto (Fase 2 Puerto/Faro/Baliza + Fase 3 v2 Gran Plaza)
    def fill_rect(rx0: int, rz0: int, rx1: int, rz1: int, rgb: tuple[int, int, int]) -> None:
        for z in range(max(z0, rz0), min(z1, rz1) + 1):
            for x in range(max(x0, rx0), min(x1, rx1) + 1):
                base[z - z0, x - x0] = rgb

    def fill_circle(cx: int, cz: int, r: float, rgb: tuple[int, int, int]) -> None:
        for z in range(max(z0, int(cz - r - 1)), min(z1, int(cz + r + 1)) + 1):
            for x in range(max(x0, int(cx - r - 1)), min(x1, int(cx + r + 1)) + 1):
                if math.hypot(x - cx, z - cz) <= r:
                    base[z - z0, x - x0] = rgb

    # Gran Plaza Mayor v2 (contexto existente)
    fill_rect(153, -133, 209, -105, (148, 152, 160))
    fill_rect(153, -123, 169, -109, (145, 86, 62))   # Iglesia
    fill_rect(174, -133, 188, -121, (90, 126, 118))  # Ayuntamiento
    fill_rect(199, -123, 207, -109, (156, 98, 72))   # Lonja
    fill_circle(181, -113, 3.0, (92, 186, 224))      # Fuente
    fill_rect(177, -105, 185, -91, (132, 136, 144))  # Gran Escalinata
    fill_rect(160, -105, 162, -99, (162, 166, 174))  # Rampa Oeste
    fill_rect(200, -105, 202, -99, (162, 166, 174))  # Rampa Este

    # Puerto y Faro Fase 2 (contexto existente)
    fill_rect(175, -90, 203, -84, (136, 140, 148))   # Paseo Marítimo
    fill_rect(197, -90, 202, -86, (72, 152, 126))    # Caseta Capitán
    fill_rect(186, -84, 190, -74, (138, 102, 62))    # Muelle principal
    fill_rect(178, -84, 180, -77, (138, 102, 62))    # Pantalán oeste
    fill_rect(166, -84, 175, -82, (148, 112, 70))    # Pasarela playa
    fill_circle(153, -73, 6.0, (112, 118, 122))      # Cabo del Faro
    fill_circle(153, -73, 3.5, (72, 168, 138))
    fill_circle(207, -76, 3.2, (72, 168, 138))      # Baliza Espigón

    # 3. Zonificación exacta de los 2 Barrios (Fase 4 v2) para calcular áreas reales (m² / bloques)
    # Códigos: 0 = fuera barrio, 1 = parque / zona verde, 2 = plazuela / calle ancha, 3 = edificio nuevo
    zone_grid = np.zeros((mh, mw), dtype=np.uint8)

    def paint_zone_rect(rx0: int, rz0: int, rx1: int, rz1: int, zcode: int, rgb: tuple[int, int, int]) -> None:
        for z in range(max(z0, rz0), min(z1, rz1) + 1):
            for x in range(max(x0, rx0), min(x1, rx1) + 1):
                if h_at(x, z) >= sea:
                    zone_grid[z - z0, x - x0] = zcode
                    base[z - z0, x - x0] = rgb

    # --- BARRIO OESTE (X=146..175, Z=-104..-84) ---
    # Parque del Faro (Oeste bajo): zona verde costera con césped + caminos curvos
    paint_zone_rect(146, -95, 160, -85, 1, (76, 178, 92))
    # Jardín mirador entre rampa Oeste y Casa Marinera / Plaza Mayor
    paint_zone_rect(155, -104, 159, -98, 1, (76, 178, 92))
    paint_zone_rect(163, -104, 175, -99, 1, (76, 178, 92))
    # Plazuela de la Brisa (plaza abierta alta + avenida de bajada de 4 bloques al parque y puerto)
    paint_zone_rect(156, -98, 175, -93, 2, (214, 198, 158))   # Plazuela 20x6 abierta!
    paint_zone_rect(160, -98, 163, -84, 2, (214, 198, 158))   # Bajada ancha 4b sin zanjas!
    paint_zone_rect(164, -85, 174, -84, 2, (214, 198, 158))   # Paseo costero conexión cala -> puerto
    # Sendero curvo dentro del Parque del Faro hacia la Playa y escalera del Faro
    for cx, cz in ((159, -90), (158, -90), (156, -89), (154, -89), (152, -89), (154, -87), (154, -86)):
        paint_zone_rect(cx - 1, cz - 1, cx + 1, cz + 1, 2, (206, 190, 152))
    # 2 Edificios Barrio Oeste bien espaciados
    paint_zone_rect(148, -103, 154, -97, 3, (46, 98, 192))    # Casa Marinera Azul (7x7)
    paint_zone_rect(165, -92, 172, -86, 3, (176, 86, 52))     # Taberna Ancla Dorada (8x7, baja!)

    # --- BARRIO ESTE (X=187..218, Z=-104..-79) ---
    # Parque Mirador del Espigón (Este promontorio ajardinado 14x15)
    paint_zone_rect(205, -95, 218, -79, 1, (76, 178, 92))
    # Jardín mirador bajo la Plaza Mayor lado Este
    paint_zone_rect(187, -104, 188, -98, 1, (76, 178, 92))
    paint_zone_rect(196, -104, 199, -99, 1, (76, 178, 92))
    # Plazuela del Horno (19x7) + bajada ancha 4b al Paseo Marítimo + sendero parque al Espigón
    paint_zone_rect(187, -97, 205, -91, 2, (214, 198, 158))   # Plazuela del Horno
    paint_zone_rect(188, -91, 193, -90, 2, (214, 198, 158))   # Conexión ancha 6b al Paseo Marítimo!
    paint_zone_rect(208, -92, 211, -80, 2, (206, 190, 152))   # Sendero 4b dentro del Parque Mirador
    paint_zone_rect(205, -83, 208, -79, 2, (206, 190, 152))   # Enlace suave a la Baliza
    # 2 Edificios Barrio Este bien espaciados
    paint_zone_rect(189, -103, 195, -98, 3, (226, 156, 62))   # Panadería Artesanal (7x6, baja!)
    paint_zone_rect(207, -103, 213, -97, 3, (192, 96, 60))    # Casa Torreón Terracota (7x7)

    # Cálculos exactos de área en los 2 barrios
    area_park = int(np.sum(zone_grid == 1))
    area_street = int(np.sum(zone_grid == 2))
    area_bldg = int(np.sum(zone_grid == 3))
    area_total = max(1, area_park + area_street + area_bldg)
    pct_open = 100.0 * (area_park + area_street) / area_total
    pct_park = 100.0 * area_park / area_total
    pct_street = 100.0 * area_street / area_total
    pct_bldg = 100.0 * area_bldg / area_total

    map_img = Image.fromarray(base, mode="RGB").resize((mw * sc, mh * sc), Image.Resampling.NEAREST)
    canvas = Image.new("RGB", (1420, 960), (15, 19, 27))
    mx0, my0 = 24, 62
    canvas.paste(map_img, (mx0, my0))
    draw = ImageDraw.Draw(canvas)

    f_title = load_font(22, bold=True)
    f_sub = load_font(14, bold=False)
    f_h2 = load_font(16, bold=True)
    f_lbl = load_font(13, bold=True)
    f_sm = load_font(12, bold=False)

    def to_px(wx: float, wz: float) -> tuple[int, int]:
        return mx0 + int((wx - x0 + 0.5) * sc), my0 + int((wz - z0 + 0.5) * sc)

    def draw_tag(wx: float, wz: float, text: str, bg: tuple[int, int, int] = (18, 22, 30), fg: tuple[int, int, int] = (255, 255, 255)) -> None:
        px, pz = to_px(wx, wz)
        bbox = draw.textbbox((0, 0), text, font=f_lbl)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        draw.rectangle([(px - tw // 2 - 5, pz - th // 2 - 3), (px + tw // 2 + 5, pz + th // 2 + 3)], fill=bg, outline=(220, 226, 235))
        draw.text((px - tw // 2, pz - th // 2 - 1), text, fill=fg, font=f_lbl)

    def draw_arrow(wx0: float, wz0: float, wx1: float, wz1: float, col: tuple[int, int, int] = (255, 236, 110)) -> None:
        p0, p1 = to_px(wx0, wz0), to_px(wx1, wz1)
        draw.line([p0, p1], fill=col, width=3)
        ang = math.atan2(p1[1] - p0[1], p1[0] - p0[0])
        for s in (-0.45, 0.45):
            hx = p1[0] - 11 * math.cos(ang + s)
            hy = p1[1] - 11 * math.sin(ang + s)
            draw.line([p1, (hx, hy)], fill=col, width=3)

    # Rejilla suave cada 10 bloques para leer distancias exactas
    for gx in range(150, 221, 10):
        px, _ = to_px(gx - 0.5, z0)
        draw.line([(px, my0), (px, my0 + map_img.height)], fill=(255, 255, 255, 35), width=1)
    for gz in range(-130, -59, 10):
        _, pz = to_px(x0, gz - 0.5)
        draw.line([(mx0, pz), (mx0 + map_img.width, pz)], fill=(255, 255, 255, 35), width=1)

    # Iconos de árboles, bancos, pérgola y pozo en parques
    tree_pts = [
        (147, -93), (147, -86), (156, -86), (157, -101), (166, -102),
        (197, -101), (206, -93), (216, -93), (216, -86), (214, -80), (207, -84),
    ]
    for tx, tz in tree_pts:
        px, pz = to_px(tx, tz)
        draw.ellipse([(px - 7, pz - 7), (px + 7, pz + 7)], fill=(34, 112, 46), outline=(210, 245, 200))

    # Pozo/fuente del Parque del Faro y Pérgola del Mirador Este
    px, pz = to_px(153, -90)
    draw.ellipse([(px - 9, pz - 9), (px + 9, pz + 9)], fill=(70, 195, 245), outline=(255, 255, 255), width=2)
    px2, pz2 = to_px(213, -86)
    draw.rectangle([(px2 - 12, pz2 - 8), (px2 + 12, pz2 + 8)], fill=(154, 108, 60), outline=(255, 240, 190), width=2)

    # Flechas de flujo peatonal continuo (cero callejones sin salida)
    draw_arrow(161, -104, 161, -96)
    draw_arrow(161, -95, 161, -85)
    draw_arrow(163, -95, 173, -95)
    draw_arrow(158, -90, 150, -88)
    draw_arrow(163, -84, 174, -84)
    draw_arrow(201, -104, 201, -95)
    draw_arrow(199, -94, 190, -94)
    draw_arrow(190, -93, 190, -88)
    draw_arrow(202, -94, 210, -90)
    draw_arrow(210, -89, 207, -80)

    # Etiquetas de zonas existentes y propuestas
    draw_tag(181, -118, "GRAN PLAZA MAYOR (57x29)", bg=(42, 48, 62))
    draw_tag(189, -87, "PASEO MARITIMO", bg=(42, 48, 62))
    draw_tag(153, -73, "FARO", bg=(34, 92, 82))
    draw_tag(207, -76, "BALIZA", bg=(34, 92, 82))

    # Etiquetas Barrio Oeste
    draw_tag(151, -100, "Casa Marinera (7x7)", bg=(26, 62, 134))
    draw_tag(168.5, -89, "Taberna (8x7, baja)", bg=(128, 56, 32))
    draw_tag(166, -95.5, "PLAZUELA DE LA BRISA", bg=(130, 112, 68), fg=(255, 250, 225))
    draw_tag(153, -91, "PARQUE DEL FARO (Pozo + Arboles)", bg=(32, 112, 52), fg=(235, 255, 235))

    # Etiquetas Barrio Este
    draw_tag(192, -100.5, "Panaderia (7x6, baja)", bg=(156, 98, 28))
    draw_tag(210, -100, "Casa Torreon (7x7)", bg=(138, 62, 34))
    draw_tag(196, -94, "PLAZUELA DEL HORNO", bg=(130, 112, 68), fg=(255, 250, 225))
    draw_tag(212, -86, "PARQUE MIRADOR ESPIGON", bg=(32, 112, 52), fg=(235, 255, 235))

    # Título superior y panel lateral derecho con leyenda y métricas reales
    draw.text((24, 14), "VILLA COSTERA — PLANO URBANO 2D PARA REDISEÑO DE BARRIOS (FASE 4 v2)", fill=(130, 238, 220), font=f_title)
    draw.text((24, 41), "Prioridad: calles anchas (4-5 bloques), 2 plazuelas de barrio, 2 parques costeros y vistas abiertas al mar desde la Plaza Mayor", fill=(205, 215, 225), font=f_sub)

    px0 = mx0 + map_img.width + 26
    draw.rectangle([(px0, my0), (1396, my0 + map_img.height)], fill=(22, 28, 38), outline=(64, 82, 108), width=2)
    cy = my0 + 20
    draw.text((px0 + 18, cy), "BALANCE DE SUPERFICIE (BARRIOS)", fill=(248, 214, 118), font=f_h2)
    cy += 34

    metrics = [
        ((76, 178, 92), f"Parques y Zonas Verdes: {area_park} m² ({pct_park:.1f}%)"),
        ((214, 198, 158), f"Plazuelas y Calles (4-6b): {area_street} m² ({pct_street:.1f}%)"),
        ((176, 86, 52), f"Edificios (4 casas clave): {area_bldg} m² ({pct_bldg:.1f}%)"),
    ]
    for col, txt in metrics:
        draw.rectangle([(px0 + 18, cy + 3), (px0 + 38, cy + 21)], fill=col, outline=(230, 230, 230))
        draw.text((px0 + 48, cy), txt, fill=(235, 240, 245), font=f_sub)
        cy += 30

    cy += 8
    draw.text((px0 + 18, cy), f"ESPACIO ABIERTO TOTAL: {pct_open:.1f}% ({area_park + area_street} m²)", fill=(115, 238, 145), font=f_h2)
    cy += 38

    draw.text((px0 + 18, cy), "CLAVES DEL REDISEÑO", fill=(130, 238, 220), font=f_h2)
    cy += 28
    notes = [
        "1. De 8 casas apelotonadas pasamos a 4",
        "   edificios emblematicos bien separados",
        "   (>= 6-10 bloques libres frente a cada uno).",
        "",
        "2. Alturas controladas junto a la Plaza Mayor:",
        "   Panaderia y Taberna quedan bajas para no",
        "   tapar nunca la vista del puerto ni barcos.",
        "",
        "3. Parque del Faro (Oeste): cesped, arboles,",
        "   sendero curvo y pozo de piedra frente a",
        "   la Playa de la Cala.",
        "",
        "4. Parque Mirador Espigon (Este): pergola,",
        "   bancos mirando a la bahia y cipreses.",
        "",
        "5. Circulacion continua (flechas amarillas):",
        "   calles de 4 a 6 bloques de ancho que",
        "   invitan a aldeanos y jugadores a pasear",
        "   por todos los barrios, sin zanjas.",
        "",
        "6. Alternativa opcional (si quisieras 6 casas):",
        "   podemos ensanchar 12 bloques la peninsula",
        "   al Oeste y Este manteniendo este ~75% libre.",
    ]
    for line in notes:
        draw.text((px0 + 18, cy), line, fill=(208, 216, 226), font=f_sm)
        cy += 21

    canvas.save(OUT_PNG, format="PNG")
    print(f"[Plano 2D OK] {OUT_PNG}")
    print(f"  Parques={area_park}m2 ({pct_park:.1f}%), Calles/Plazuelas={area_street}m2 ({pct_street:.1f}%), Edificios={area_bldg}m2 ({pct_bldg:.1f}%), Abierto={pct_open:.1f}%")


if __name__ == "__main__":
    main()
