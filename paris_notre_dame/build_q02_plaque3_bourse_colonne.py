#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
París Monumental (Escala 1.5:1) — Quartier 2 (Halles) Fase B · Bloque 3:
  Placas #7 «Bourse de Commerce» & #6 «Colonne Astrologique» (Colonne Médicis)

Incluye:
  1. Wave0_Clear_Bourse_Colonne:
     - Limpia la rotonda provisional de Fase A (r <= 51.5 en torno a -1246, -1156)
       y el pilar provisional de la Colonne (-1216..-1206, -1126..-1116),
       preservando todos los postes de calle exteriores y su pavimento.
  2. Wave1_Bourse_de_Commerce (centro bx=-1246, bz=-1156, R_outer=48.5):
     - Anillo exterior neoclásico de Henri Blondel (1889) con zócalo almohadillado,
       24 arcadas rítmicas, orden corintio, entablamento, cubierta abuhardillada en pizarra
       con lucarnas/crestería y 4 accesos axiales transitables (O, E, N, S).
     - Pórtico monumental Oeste (4 columnas corintias colosales, arquitrabe, frontón
       escultórico de Aristide Croisy y vestíbulo ajedrezado).
     - Cilindro central de hormigón arquitectónico de Tadao Ando (2021) con 4 portales
       axiales transitables, mosaico radial y escalera curva exterior caminable hasta la
       pasarela panorámica superior en Y=74.
     - Tambor interior con fresco panorámico circular (1889) en Y=84..91 y gran cúpula
       hemisférica acristalada de Bélanger (1811) con 16 nervaduras y linterna hasta Y=116.
     - Mantiene respaldo macizo en (-1201, 64..70, -1174..-1172) para el cartel callejero
       existente `RUE DE VIARMES` en (-1199.94, 67.15, -1172.5).
  3. Wave2_Colonne_Medicis_y_Abords (centro cx_m=-1211, cz_m=-1121, Y=64..113):
     - Reconstrucción detallada de la Colonne Médicis (Jean Bullant, 1575):
       podio escalonado, Fontaine de la Halle aux Blés (1812) en la cara sur, pedestal dórico,
       fuste de 18 estrías, capitel con balcón de hierro forjado y esfera armilar metálica.
     - Pavimento urbano, 6 farolas Oudry, 4 bancos Davioud, 2 Pelles Starck oficiales
       (-1300, 64, -1168 y -1218, 64, -1114), 2 carteles monumentales adosados y, en --live,
       los NPCs Henri Blondel (bourse_de_commerce) y Cosimo Ruggieri (colonne_astrologique).

Uso:
  python paris_notre_dame/build_q02_plaque3_bourse_colonne.py --dry-run
  python paris_notre_dame/build_q02_plaque3_bourse_colonne.py --live
"""

from __future__ import annotations

import argparse
import math
import sys
import time
from collections import deque
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw

REPO_ROOT = Path(__file__).resolve().parent.parent
PARIS_DIR = Path(__file__).resolve().parent
ELEVATIONS_PNG = PARIS_DIR / "q02_plaque3_bourse_colonne_elevations.png"
ISO_3D_PNG = PARIS_DIR / "q02_plaque3_bourse_colonne_iso_3d.png"

sys.path.insert(0, str(REPO_ROOT / "minecraft_mcp"))
sys.path.insert(0, str(PARIS_DIR))

import audit_quartier as aq  # noqa: E402
import mc_bridge  # noqa: E402
from build_chatelet_hero_upgrade import BLOCK_RGB as _HERO_RGB, NON_SOLID_SET, VALID_BASE_BLOCKS, base_block_id  # noqa: E402
from build_history_plaque_scenes import STARCK_BG, _snbt_str, add_pelle_blocks, build_pelle_starck_nbt  # noqa: E402
from fix_paris_street_signs import OverlayWorld  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

VALID_BLOCKS = VALID_BASE_BLOCKS | {
    "minecraft:stone",
    "minecraft:stone_bricks",
    "minecraft:andesite",
    "minecraft:polished_andesite",
    "minecraft:smooth_stone",
    "minecraft:smooth_stone_slab",
    "minecraft:sandstone",
    "minecraft:cut_sandstone",
    "minecraft:cut_sandstone_slab",
    "minecraft:chiseled_sandstone",
    "minecraft:smooth_sandstone",
    "minecraft:smooth_sandstone_slab",
    "minecraft:smooth_sandstone_stairs",
    "minecraft:sandstone_wall",
    "minecraft:quartz_pillar",
    "minecraft:smooth_quartz",
    "minecraft:smooth_quartz_slab",
    "minecraft:polished_deepslate",
    "minecraft:deepslate_bricks",
    "minecraft:deepslate_brick_wall",
    "minecraft:deepslate_tiles",
    "minecraft:gray_concrete",
    "minecraft:light_gray_concrete",
    "minecraft:dark_oak_stairs",
    "minecraft:iron_bars",
    "minecraft:copper_block",
    "minecraft:gold_block",
    "minecraft:waxed_oxidized_copper",
    "minecraft:white_stained_glass",
    "minecraft:light_blue_stained_glass",
    "minecraft:cyan_stained_glass",
    "minecraft:terracotta",
    "minecraft:yellow_terracotta",
    "minecraft:blue_terracotta",
    "minecraft:red_terracotta",
    "minecraft:cyan_terracotta",
    "minecraft:water",
    "minecraft:lantern",
    "minecraft:sea_lantern",
    "minecraft:glowstone",
}

BLOCK_RGB: dict[str, tuple[int, int, int]] = dict(_HERO_RGB)
BLOCK_RGB.update(
    {
        "minecraft:andesite": (132, 134, 136),
        "minecraft:polished_andesite": (146, 148, 150),
        "minecraft:cut_sandstone": (219, 206, 168),
        "minecraft:cut_sandstone_slab": (219, 206, 168),
        "minecraft:chiseled_sandstone": (212, 198, 156),
        "minecraft:smooth_sandstone": (224, 212, 174),
        "minecraft:smooth_sandstone_slab": (224, 212, 174),
        "minecraft:smooth_sandstone_stairs": (224, 212, 174),
        "minecraft:sandstone_wall": (214, 200, 160),
        "minecraft:quartz_pillar": (236, 232, 224),
        "minecraft:smooth_quartz": (240, 236, 228),
        "minecraft:smooth_quartz_slab": (240, 236, 228),
        "minecraft:polished_deepslate": (68, 72, 78),
        "minecraft:deepslate_bricks": (62, 65, 72),
        "minecraft:deepslate_brick_wall": (62, 65, 72),
        "minecraft:deepslate_tiles": (54, 57, 63),
        "minecraft:gray_concrete": (70, 74, 80),
        "minecraft:light_gray_concrete": (166, 168, 168),
        "minecraft:dark_oak_stairs": (76, 52, 34),
        "minecraft:iron_bars": (92, 98, 108),
        "minecraft:copper_block": (186, 106, 74),
        "minecraft:gold_block": (236, 196, 62),
        "minecraft:waxed_oxidized_copper": (82, 154, 132),
        "minecraft:white_stained_glass": (236, 244, 248),
        "minecraft:light_blue_stained_glass": (142, 192, 224),
        "minecraft:cyan_stained_glass": (96, 154, 172),
        "minecraft:terracotta": (152, 96, 72),
        "minecraft:yellow_terracotta": (188, 146, 54),
        "minecraft:blue_terracotta": (74, 62, 92),
        "minecraft:red_terracotta": (146, 64, 50),
        "minecraft:cyan_terracotta": (88, 92, 94),
        "minecraft:water": (62, 128, 212),
        "minecraft:lantern": (246, 214, 120),
        "minecraft:sea_lantern": (200, 234, 226),
        "minecraft:glowstone": (242, 210, 120),
    }
)


def _native_plaque_nbt(header: str, title: str, subtitle: str, yaw_deg: float, scale: float = 0.45, tag: str = "paris_bourse_colonne_hero") -> str:
    parts = [
        f'{{text:{_snbt_str(header + chr(10))},color:"#F5C85C",bold:1b}}',
        f'{{text:{_snbt_str(title)},color:"white",bold:1b}}',
    ]
    if subtitle:
        parts.append(f'{{text:{_snbt_str(chr(10) + subtitle)},color:"#D4DCE4",bold:0b}}')
    extra_snbt = ",".join(parts)
    return (
        f'{{text:{{text:"",extra:[{extra_snbt}]}},billboard:"fixed",alignment:"center",'
        f'line_width:190,background:{STARCK_BG},brightness:{{block:15,sky:15}},'
        f'shadow:0b,see_through:0b,view_range:0.80f,Rotation:[{yaw_deg:.1f}f,0.0f],'
        f'Tags:["{tag}"],transformation:{{left_rotation:[0f,0f,0f,1f],translation:[0f,0f,0f],'
        f'right_rotation:[0f,0f,0f,1f],scale:[{scale:.2f}f,{scale:.2f}f,{scale:.2f}f]}}}}'
    )


class BourseColonneBuilder:
    """Construye en detalle la Bourse de Commerce y la Colonne Astrologique (Médicis)."""

    def __init__(self, world: aq.AnvilWorld) -> None:
        self.world = world
        self.voxels: dict[tuple[int, int, int], str] = {}
        self.waves: dict[str, dict[tuple[int, int, int], str]] = {}
        self.current_wave = "Wave0_Clear_Bourse_Colonne"
        self.display_entities: list[dict[str, Any]] = []
        self.bx = -1246
        self.bz = -1156
        self.cx_m = -1211
        self.cz_m = -1121
        self.bbox = (-1322, -1188, -1216, -1096)
        # Proteger carteles exteriores y postes de calle existentes
        self.protected_signs: list[tuple[int, int]] = [
            (-1317, -1190),
            (-1299, -1208),
            (-1329, -1168),
            (-1217, -1106),
            (-1200, -1173),
        ]

    def set_block(self, x: int, y: int, z: int, blk: str, force: bool = False) -> None:
        if not force and y >= 64 and any(abs(x - sx) <= 2 and abs(z - sz) <= 2 for sx, sz in self.protected_signs):
            return
        if blk != "minecraft:air" and base_block_id(blk) not in VALID_BLOCKS:
            raise ValueError(f"Bloque no permitido: {blk}")
        pt = (int(x), int(y), int(z))
        self.voxels[pt] = blk
        self.waves.setdefault(self.current_wave, {})[pt] = blk

    def fill_box(self, x0: int, y0: int, z0: int, x1: int, y1: int, z1: int, blk: str, force: bool = False) -> None:
        for x in range(min(x0, x1), max(x0, x1) + 1):
            for y in range(min(y0, y1), max(y0, y1) + 1):
                for z in range(min(z0, z1), max(z0, z1) + 1):
                    self.set_block(x, y, z, blk, force=force)

    # ------------------------------------------------------------------
    # WAVE 0: Limpiar siluetas provisionales de Fase A respetando calles
    # ------------------------------------------------------------------
    def build_wave0_clear(self) -> None:
        self.current_wave = "Wave0_Clear_Bourse_Colonne"
        bx, bz = self.bx, self.bz
        for dx in range(-52, 53):
            for dz in range(-52, 53):
                r = math.hypot(dx, dz)
                if r > 51.5:
                    continue
                x, z = bx + dx, bz + dz
                for y in range(64, 117):
                    if self.world.get_block(x, y, z) != "minecraft:air":
                        self.set_block(x, y, z, "minecraft:air")

        # Limpiar pilar provisional de Colonne Médicis (no tocar acera exterior ni cartel z=-1105)
        for x in range(-1217, -1205):
            for z in range(-1127, -1115):
                for y in range(64, 116):
                    if self.world.get_block(x, y, z) != "minecraft:air":
                        self.set_block(x, y, z, "minecraft:air")

    # ------------------------------------------------------------------
    # WAVE 1: Bourse de Commerce (Rotonda, Pórtico, Tadao Ando, Fresco, Cúpula)
    # ------------------------------------------------------------------
    def build_wave1_bourse(self) -> None:
        self.current_wave = "Wave1_Bourse_de_Commerce"
        bx, bz = self.bx, self.bz

        # 1) Pavimento interior y deambulatorio de toda la rotonda (r <= 49)
        for dx in range(-50, 51):
            for dz in range(-50, 51):
                r = math.hypot(dx, dz)
                if r > 49.5:
                    continue
                x, z = bx + dx, bz + dz
                if r < 14.5:
                    # Mosaico radial en el núcleo central de la rotonda
                    ang = abs(math.degrees(math.atan2(dz, dx))) % 30.0
                    blk = "minecraft:polished_deepslate" if (int(r) in (5, 10, 14) or ang < 2.5) else "minecraft:smooth_quartz"
                elif r < 23.0:
                    blk = "minecraft:smooth_sandstone" if (dx + dz) % 2 == 0 else "minecraft:polished_andesite"
                elif r < 45.0:
                    blk = "minecraft:polished_andesite" if (int(r) % 5 == 0) else "minecraft:smooth_sandstone"
                else:
                    blk = "minecraft:cut_sandstone"
                self.set_block(x, 63, z, blk)

        # 2) Anillo exterior neoclásico de Henri Blondel (R=45.0..48.5, Y=64..92)
        for dx in range(-49, 50):
            for dz in range(-49, 50):
                r = math.hypot(dx, dz)
                if not (45.0 <= r <= 48.5):
                    continue
                x, z = bx + dx, bz + dz
                ang_raw = math.degrees(math.atan2(dz, dx))
                # 24 vanos cada 15 grados
                ang15 = ((ang_raw + 180.0) % 15.0)
                in_bay = 3.2 <= ang15 <= 11.8
                is_pilaster = not in_bay

                # 4 accesos axiales transitables (Oeste ancho, Este hacia Mandela, Norte y Sur)
                in_west_door = (dx < 0) and (-6 <= dz <= 6)
                in_east_door = (dx > 0) and (-3 <= dz <= 3)
                in_north_door = (dz < 0) and (-3 <= dx <= 3)
                in_south_door = (dz > 0) and (-3 <= dx <= 3)
                in_door = in_west_door or in_east_door or in_north_door or in_south_door

                for y in range(64, 89):
                    ry = y - 64
                    if in_door and ry <= (10 if in_west_door else 8):
                        self.set_block(x, y, z, "minecraft:air")
                        continue
                    if ry in (0, 6, 15, 22, 23):
                        # Zócalo, imposta, entablamento y cornisa
                        self.set_block(x, y, z, "minecraft:chiseled_sandstone" if ry in (15, 22) else "minecraft:cut_sandstone")
                    elif 1 <= ry <= 5:
                        # Planta baja: arcadas con cristal / almohadillado
                        if in_bay and r >= 46.0 and ry in (2, 3, 4):
                            self.set_block(x, y, z, "minecraft:cyan_stained_glass")
                        else:
                            self.set_block(x, y, z, "minecraft:cut_sandstone" if ry % 2 == 0 else "minecraft:smooth_sandstone")
                    elif 7 <= ry <= 14:
                        # Orden corintio monumental: pilastras acanaladas + grandes ventanales arqueados
                        if in_bay and not (ry == 14 and (ang15 < 4.5 or ang15 > 10.5)):
                            self.set_block(x, y, z, "minecraft:light_blue_stained_glass")
                        else:
                            self.set_block(x, y, z, "minecraft:quartz_pillar" if is_pilaster and 47.0 <= r <= 48.5 else "minecraft:smooth_sandstone")
                    elif 16 <= ry <= 21:
                        # Ático de mansarda neoclásica con óculos
                        if in_bay and 17 <= ry <= 19 and 5.0 <= ang15 <= 10.0:
                            self.set_block(x, y, z, "minecraft:cyan_stained_glass")
                        else:
                            self.set_block(x, y, z, "minecraft:smooth_sandstone")
                    else:
                        # Cubierta superior del anillo
                        self.set_block(x, y, z, "minecraft:deepslate_tiles")

                # Cubierta abuhardillada en pizarra + lucarnas + crestería de zinc oxidado (Y=88..92)
                self.set_block(x, 88, z, "minecraft:polished_deepslate")
                if r <= 47.5:
                    self.set_block(x, 89, z, "minecraft:deepslate_tiles")
                if r <= 46.5:
                    self.set_block(x, 90, z, "minecraft:deepslate_tiles")
                    if is_pilaster and int(round(ang_raw)) % 30 == 0:
                        self.set_block(x, 91, z, "minecraft:waxed_oxidized_copper")

        # Cubierta plana en pizarra sobre todo el deambulatorio (R=25.0..45.5, Y=88) + claraboyas
        for dx in range(-46, 47):
            for dz in range(-46, 47):
                r = math.hypot(dx, dz)
                if 25.0 <= r < 45.2:
                    x, z = bx + dx, bz + dz
                    ang = ((math.degrees(math.atan2(dz, dx)) + 180.0) % 30.0)
                    blk = "minecraft:white_stained_glass" if (33.5 <= r <= 37.0 and 10.0 <= ang <= 20.0) else "minecraft:deepslate_tiles"
                    self.set_block(x, 88, z, blk)

        # 3) Gran Pórtico Monumental Oeste y Frontón de Aristide Croisy (X=-1298..-1293, Z=-1166..-1146)
        # Mantener (-1297.5, -1165.5) despejado para Henri Blondel y abrir entrada central Z=-1161..-1151
        for px in (-1295, -1294):
            for dz in range(-10, 11):
                z = bz + dz
                # Escalón/podio bajo en zona de columnas (no bloquea el parvis norte)
                if abs(dz) <= 8:
                    self.set_block(px, 63, z, "minecraft:cut_sandstone")
        # Pilastras laterales del pórtico (dejan (-1296..-1295, -1167) macizo para placa monumental!)
        for dz_side in (-10, -9, 9, 10):
            for px in (-1295, -1294, -1293):
                for y in range(64, 87):
                    self.set_block(px, y, bz + dz_side, "minecraft:smooth_sandstone" if y not in (64, 79, 85, 86) else "minecraft:cut_sandstone")
        # 4 Columnas Corintias colosales exentas del pórtico oeste (x=-1296, z=-1163, -1159, -1153, -1149)
        for cz_off in (-7, -3, 3, 7):
            col_z = bz + cz_off
            self.set_block(-1296, 63, col_z, "minecraft:cut_sandstone")
            self.set_block(-1296, 64, col_z, "minecraft:chiseled_sandstone")
            for y in range(65, 83):
                self.set_block(-1296, y, col_z, "minecraft:quartz_pillar")
            self.set_block(-1296, 83, col_z, "minecraft:chiseled_sandstone")
            self.set_block(-1296, 84, col_z, "minecraft:cut_sandstone")
        # Entablamento + frontón triangular escultórico de Aristide Croisy (Y=85..93)
        for dz in range(-10, 11):
            z = bz + dz
            for px in (-1297, -1296, -1295, -1294, -1293):
                self.set_block(px, 85, z, "minecraft:cut_sandstone")
                self.set_block(px, 86, z, "minecraft:chiseled_sandstone")
            h_ped = max(0, 6 - int(abs(dz) * 0.60))
            for py in range(87, 87 + h_ped):
                if abs(dz) <= 3 and py >= 88 and px_check(py):
                    pass
                for px in (-1296, -1295, -1294):
                    is_tymp = (px == -1296) and (abs(dz) <= 6) and (py < 86 + h_ped)
                    blk = (
                        "minecraft:gold_block"
                        if (is_tymp and abs(dz) <= 1 and py in (89, 90))
                        else ("minecraft:smooth_quartz" if is_tymp else "minecraft:smooth_sandstone")
                    )
                    self.set_block(px, py, z, blk)
            # Cornisa inclinada del frontón
            self.set_block(-1297, 87 + h_ped, z, "minecraft:cut_sandstone")
        # Grupo alegórico coronando el vértice del frontón
        for gy in (93, 94, 95):
            self.set_block(-1296, gy, bz, "minecraft:smooth_quartz" if gy < 95 else "minecraft:gold_block")
        for dz_g in (-1, 1):
            self.set_block(-1296, 93, bz + dz_g, "minecraft:smooth_quartz")

        # 4) Tambor Monumental Interior + Fresco Panorámico de 1889 (R=23.0..25.5, Y=64..92)
        fresco_palette = [
            "minecraft:terracotta",
            "minecraft:yellow_terracotta",
            "minecraft:blue_terracotta",
            "minecraft:red_terracotta",
            "minecraft:cyan_terracotta",
            "minecraft:cut_sandstone",
        ]
        for dx in range(-26, 27):
            for dz in range(-26, 27):
                r = math.hypot(dx, dz)
                if not (23.0 <= r <= 25.5):
                    continue
                x, z = bx + dx, bz + dz
                ang_deg = math.degrees(math.atan2(dz, dx))
                ang15 = ((ang_deg + 180.0) % 15.0)
                in_arch = 3.0 <= ang15 <= 12.0
                for y in range(64, 93):
                    if in_arch and 64 <= y <= 72:
                        # Arquería abierta continua en planta baja hacia el deambulatorio
                        self.set_block(x, y, z, "minecraft:air")
                    elif in_arch and 74 <= y <= 81:
                        # Galería superior con vanos hacia el deambulatorio
                        self.set_block(x, y, z, "minecraft:air" if y <= 80 else "minecraft:cut_sandstone")
                    elif 83 <= y <= 91:
                        if y in (83, 91):
                            self.set_block(x, y, z, "minecraft:gold_block" if (int(ang_deg) % 10 == 0) else "minecraft:chiseled_sandstone")
                        else:
                            # Fresco panorámico circular interior («La France commerçante»)
                            pat_idx = (int((ang_deg + 180.0) // 12) + y * 2) % len(fresco_palette)
                            self.set_block(x, y, z, fresco_palette[pat_idx] if r <= 24.3 else "minecraft:smooth_sandstone")
                    elif y in (73, 82, 92):
                        self.set_block(x, y, z, "minecraft:cut_sandstone")
                    else:
                        self.set_block(x, y, z, "minecraft:quartz_pillar" if not in_arch and r <= 24.2 else "minecraft:smooth_sandstone")

        # 5) Gran Cúpula Hemisférica de Bélanger (1811) en hierro/cobre y vidrio (R=0..24.5, Y=92..116)
        for dx in range(-25, 26):
            for dz in range(-25, 26):
                r = math.hypot(dx, dz)
                if r > 24.5:
                    continue
                x, z = bx + dx, bz + dz
                # Límite de óculo cenital para linterna
                if r <= 3.8:
                    dome_y = 111
                else:
                    dome_y = int(round(92.0 + 19.0 * math.sqrt(max(0.0, 1.0 - (r / 24.6) ** 2))))
                ang22 = (math.degrees(math.atan2(dz, dx)) + 180.0) % 22.5
                is_rib = (ang22 < 3.6) or (int(round(r)) in (8, 15, 22))
                blk = (
                    "minecraft:waxed_oxidized_copper"
                    if is_rib
                    else ("minecraft:light_blue_stained_glass" if (dx + dz) % 3 == 0 else "minecraft:white_stained_glass")
                )
                self.set_block(x, dome_y, z, blk)
                if is_rib and r > 5.0:
                    self.set_block(x, dome_y - 1, z, "minecraft:deepslate_bricks")

        # Linterna zenital acristalada + remate dorado de la cúpula (Y=111..116)
        for dx in range(-4, 5):
            for dz in range(-4, 5):
                r = math.hypot(dx, dz)
                x, z = bx + dx, bz + dz
                if 2.6 <= r <= 3.9:
                    for y in range(111, 115):
                        self.set_block(x, y, z, "minecraft:waxed_oxidized_copper" if (dx == 0 or dz == 0) else "minecraft:white_stained_glass")
                if r <= 3.6:
                    self.set_block(x, 115, z, "minecraft:waxed_oxidized_copper")
        self.set_block(bx, 115, bz, "minecraft:gold_block")
        self.set_block(bx, 116, bz, "minecraft:gold_block")

        # 6) Cilindro Contemporáneo de Hormigón de Tadao Ando (2021) (R=14.5..16.5, Y=64..74)
        # Con 4 portales axiales abiertos y pasarela superior caminable
        for dx in range(-19, 20):
            for dz in range(-19, 20):
                r = math.hypot(dx, dz)
                x, z = bx + dx, bz + dz
                # Muro cilíndrico del núcleo Ando (R=14.5..16.3, Y=64..73)
                if 14.5 <= r <= 16.3:
                    axial_gate = (abs(dz) <= 2 and abs(dx) >= 13) or (abs(dx) <= 2 and abs(dz) >= 13)
                    for y in range(64, 74):
                        if axial_gate and y <= 69:
                            self.set_block(x, y, z, "minecraft:air")
                        else:
                            blk = "minecraft:andesite" if y in (67, 71) else ("minecraft:smooth_stone" if (dx + dz) % 4 == 0 else "minecraft:light_gray_concrete")
                            self.set_block(x, y, z, blk)
                    self.set_block(x, 74, z, "minecraft:smooth_stone")
                # Pasarela superior panorámica exterior alrededor de la coronación (R=16.3..18.5, Y=73, barandilla Y=74)
                elif 16.3 < r <= 18.6:
                    self.set_block(x, 73, z, "minecraft:smooth_sandstone")
                    if r >= 17.8:
                        self.set_block(x, 74, z, "minecraft:iron_bars")
                    else:
                        self.set_block(x, 74, z, "minecraft:air")

        # Escalera exterior curva en el cuadrante SW del cilindro (sube de Y=64 en dz=17..18 hacia la pasarela Y=73)
        # Ángulos desde +95° a +165° en pasos caminables de +1 bloque de alto
        stair_pts: list[tuple[int, int, int]] = []
        n_steps = 10
        for step in range(n_steps):
            y_step = 64 + step
            ang0 = math.radians(168.0 - step * 6.5)
            ang1 = math.radians(168.0 - (step + 1) * 6.5)
            for ssub in range(6):
                a = ang0 + (ang1 - ang0) * (ssub / 5.0)
                for rr in (17.2, 18.0, 18.7):
                    sx = int(round(bx + rr * math.cos(a)))
                    sz = int(round(bz + rr * math.sin(a)))
                    stair_pts.append((sx, y_step, sz))
        seen_stair: dict[tuple[int, int], int] = {}
        for sx, sy, sz in stair_pts:
            # Conservar el peldaño más bajo si coincide en celda para que la rampa sea continua
            cur = seen_stair.get((sx, sz))
            if cur is None or sy > cur:
                seen_stair[(sx, sz)] = sy
        for (sx, sz), sy in seen_stair.items():
            for y in range(64, sy):
                self.set_block(sx, y, sz, "minecraft:light_gray_concrete")
            self.set_block(sx, sy, sz, "minecraft:smooth_sandstone")
            for ya in range(sy + 1, sy + 5):
                self.set_block(sx, ya, sz, "minecraft:air")
        # Conexión limpia del último peldaño (Y=73) con pasarela superior (quitando barandilla justo en el desembarque)
        ang_top = math.radians(168.0 - n_steps * 6.5)
        for a_off in (-0.08, 0.0, 0.08):
            for rr in (16.8, 17.5, 18.2):
                lx = int(round(bx + rr * math.cos(ang_top + a_off)))
                lz = int(round(bz + rr * math.sin(ang_top + a_off)))
                self.set_block(lx, 73, lz, "minecraft:smooth_sandstone")
                self.set_block(lx, 74, lz, "minecraft:air")
                self.set_block(lx, 75, lz, "minecraft:air")

        # Iluminación arquitectónica suave en suelo y tambor
        for ang_deg in range(0, 360, 45):
            a = math.radians(ang_deg)
            for rr in (12.0, 29.0):
                lx = int(round(bx + rr * math.cos(a)))
                lz = int(round(bz + rr * math.sin(a)))
                self.set_block(lx, 63, lz, "minecraft:sea_lantern")

        # CRÍTICO: Garantizar respaldo macizo y frente despejado para cartel callejero existente `RUE DE VIARMES` en (-1199.94, 67.15, -1172.5)
        self.fill_box(-1201, 64, -1174, -1201, 70, -1172, "minecraft:smooth_sandstone", force=True)
        self.fill_box(-1200, 64, -1174, -1198, 70, -1172, "minecraft:air", force=True)

    # ------------------------------------------------------------------
    # WAVE 2: Colonne Astrologique (Médicis) + Mobiliario + Pelles Starck
    # ------------------------------------------------------------------
    def build_wave2_colonne_y_abords(self) -> None:
        self.current_wave = "Wave2_Colonne_Medicis_y_Abords"
        cx_m, cz_m = self.cx_m, self.cz_m

        # 1) Explanada Rue de Viarmes delante de la Bourse y alrededor de la Colonne (pavimento homogéneo)
        for x in range(-1310, -1194):
            for z in range(-1182, -1104):
                # No tocar si ya lo pavimentó la Bourse dentro de r<=49
                if math.hypot(x - self.bx, z - self.bz) <= 49.0:
                    continue
                if (-1308 <= x <= -1294 and -1180 <= z <= -1135) or (-1228 <= x <= -1200 and -1132 <= z <= -1108):
                    self.set_block(x, 63, z, "minecraft:polished_andesite" if (x + z) % 2 == 0 else "minecraft:smooth_sandstone")

        # 2) Podio y Basamento de la Colonne Médicis (cx_m=-1211, cz_m=-1121)
        for dx in range(-4, 5):
            for dz in range(-4, 5):
                x, z = cx_m + dx, cz_m + dz
                self.set_block(x, 63, z, "minecraft:polished_andesite")
                if abs(dx) <= 3 and abs(dz) <= 3 and (abs(dx) + abs(dz) <= 5):
                    self.set_block(x, 64, z, "minecraft:polished_deepslate")
        # Pedestal dórico inferior (Y=65..72) con cara sur maciza para fuente imperial & cartel
        for dx in range(-2, 3):
            for dz in range(-2, 3):
                if abs(dx) == 2 and abs(dz) == 2:
                    continue
                x, z = cx_m + dx, cz_m + dz
                for y in range(65, 73):
                    blk = "minecraft:chiseled_sandstone" if y in (65, 69, 72) else ("minecraft:cut_sandstone" if y == 66 else "minecraft:smooth_sandstone")
                    self.set_block(x, y, z, blk)

        # Fontaine de la Halle aux Blés (1812) adosada en la cara sur del pedestal (z = cz_m + 3)
        self.fill_box(cx_m - 1, 64, cz_m + 3, cx_m + 1, 64, cz_m + 3, "minecraft:cut_sandstone")
        self.set_block(cx_m, 64, cz_m + 3, "minecraft:water")
        self.set_block(cx_m, 65, cz_m + 2, "minecraft:water")
        self.set_block(cx_m - 1, 65, cz_m + 2, "minecraft:cut_sandstone")
        self.set_block(cx_m + 1, 65, cz_m + 2, "minecraft:cut_sandstone")
        self.set_block(cx_m, 66, cz_m + 2, "minecraft:smooth_sandstone")
        self.set_block(cx_m, 67, cz_m + 2, "minecraft:smooth_sandstone")
        self.set_block(cx_m, 68, cz_m + 2, "minecraft:cut_sandstone")
        self.set_block(cx_m, 69, cz_m + 2, "minecraft:smooth_sandstone_slab[type=bottom]")

        # 3) Fuste Dórico Estriado de Jean Bullant (1575) (Y=73..102)
        for y in range(73, 103):
            is_ring = y in (77, 82, 87, 92, 97, 102)
            slit_dir = ((y - 74) // 5) % 4
            for dx in range(-2, 3):
                for dz in range(-2, 3):
                    if abs(dx) + abs(dz) > 2:
                        continue
                    x, z = cx_m + dx, cz_m + dz
                    is_flute = (abs(dx) == 1 and abs(dz) == 1)
                    if is_ring:
                        blk = "minecraft:chiseled_sandstone"
                    elif is_flute:
                        blk = "minecraft:quartz_pillar" if y % 2 == 0 else "minecraft:sandstone_wall"
                    elif ((slit_dir == 0 and dz == 2 and dx == 0) or (slit_dir == 1 and dx == 2 and dz == 0) or (slit_dir == 2 and dz == -2 and dx == 0) or (slit_dir == 3 and dx == -2 and dz == 0)) and (y % 5 == 0):
                        # Saetera de luz de la escalera helicoidal de 147 peldaños
                        blk = "minecraft:iron_bars"
                    else:
                        blk = "minecraft:smooth_sandstone"
                    self.set_block(x, y, z, blk)

        # 4) Capitel Dórico, Balcón Panorámico y Esfera Armilar Astronómica (Y=103..113)
        for dx in range(-3, 4):
            for dz in range(-3, 4):
                if abs(dx) == 3 and abs(dz) == 3:
                    continue
                self.set_block(cx_m + dx, 103, cz_m + dz, "minecraft:cut_sandstone")
                if abs(dx) == 3 or abs(dz) == 3 or (abs(dx) == 2 and abs(dz) == 2):
                    self.set_block(cx_m + dx, 104, cz_m + dz, "minecraft:iron_bars")
        # Caseta / edículo superior de remate
        self.fill_box(cx_m - 1, 104, cz_m - 1, cx_m + 1, 106, cz_m + 1, "minecraft:smooth_sandstone")
        self.set_block(cx_m, 107, cz_m, "minecraft:copper_block")
        # Esfera armilar calada en hierro, cobre y oro (Y=108..113)
        for y in range(108, 113):
            for dx in range(-1, 2):
                for dz in range(-1, 2):
                    if y in (109, 110, 111) and (abs(dx) == 1 or abs(dz) == 1):
                        if not (abs(dx) == 1 and abs(dz) == 1 and y != 110):
                            self.set_block(cx_m + dx, y, cz_m + dz, "minecraft:gold_block" if (dx == 0 or dz == 0) and y == 110 else "minecraft:iron_bars")
        self.set_block(cx_m, 110, cz_m, "minecraft:glowstone")
        self.set_block(cx_m, 112, cz_m, "minecraft:gold_block")
        self.set_block(cx_m, 113, cz_m, "minecraft:gold_block")

        # 5) Farolas Oudry y Bancos Davioud en la explanada de la Rue de Viarmes
        for lx, lz in [
            (-1305, -1173),
            (-1305, -1140),
            (-1292, -1180),
            (-1226, -1122),
            (-1224, -1110),
            (-1203, -1120),
        ]:
            self.set_block(lx, 64, lz, "minecraft:polished_deepslate")
            self.set_block(lx, 65, lz, "minecraft:deepslate_brick_wall")
            self.set_block(lx, 66, lz, "minecraft:deepslate_brick_wall")
            self.set_block(lx, 67, lz, "minecraft:deepslate_brick_wall")
            self.set_block(lx, 68, lz, "minecraft:lantern")

        for bench_x, bench_z, face in [
            (-1304, -1176, "south"),
            (-1304, -1136, "north"),
            (-1225, -1117, "east"),
            (-1204, -1112, "north"),
        ]:
            for dz in (-1, 0, 1) if face in ("east", "west") else (0,):
                for dx in (-1, 0, 1) if face in ("north", "south") else (0,):
                    self.set_block(bench_x + dx, 64, bench_z + dz, f"minecraft:dark_oak_stairs[facing={face}]")

        # 6) Dos Pelles Starck oficiales + 2 carteles monumentales adosados a ras (+0.06)
        # 6a) Pelle Starck #7 «BOURSE DE COMMERCE» en (-1300, 64, -1168) mirando al oeste (yaw=90.0)
        p1x, p1y, p1z = -1300, 64, -1168
        p1_blocks: dict[tuple[int, int, int], str] = {}
        add_pelle_blocks(p1_blocks, p1x, p1y, p1z)
        for pt, blk in p1_blocks.items():
            self.set_block(pt[0], pt[1], pt[2], blk)
        self.fill_box(p1x - 1, p1y + 4, p1z - 1, p1x + 1, p1y + 5, p1z + 1, "minecraft:air")
        self.set_block(p1x, p1y + 3, p1z, "minecraft:gray_concrete")
        self.set_block(p1x, p1y + 4, p1z, "minecraft:smooth_stone_slab")
        self.display_entities.append(
            {
                "kind": "pelle",
                "title": "BOURSE DE COMMERCE",
                "x": p1x - 0.06,
                "y": p1y + 3.45,
                "z": p1z + 0.50,
                "yaw": 90.0,
                "scale": 0.80,
                "nbt": build_pelle_starck_nbt(
                    "BOURSE DE COMMERCE",
                    "1er ARR.",
                    "Halle au Blé (1767) · Coupole Bélanger (1811) · Tadao Ando (2021)",
                    90,
                    scale=0.80,
                ),
            }
        )

        # 6b) Pelle Starck #6 «COLONNE ASTROLOGIQUE» en (-1218, 64, -1114) mirando al sur (yaw=0.0)
        p2x, p2y, p2z = -1218, 64, -1114
        p2_blocks: dict[tuple[int, int, int], str] = {}
        add_pelle_blocks(p2_blocks, p2x, p2y, p2z)
        for pt, blk in p2_blocks.items():
            self.set_block(pt[0], pt[1], pt[2], blk)
        self.fill_box(p2x - 1, p2y + 4, p2z - 1, p2x + 1, p2y + 5, p2z + 1, "minecraft:air")
        self.set_block(p2x, p2y + 3, p2z, "minecraft:gray_concrete")
        self.set_block(p2x, p2y + 4, p2z, "minecraft:smooth_stone_slab")
        self.display_entities.append(
            {
                "kind": "pelle",
                "title": "COLONNE ASTROLOGIQUE",
                "x": p2x + 0.50,
                "y": p2y + 3.45,
                "z": p2z + 1.06,
                "yaw": 0.0,
                "scale": 0.80,
                "nbt": build_pelle_starck_nbt(
                    "COLONNE ASTROLOGIQUE",
                    "1er ARR.",
                    "Colonne Médicis (1575) · Hôtel de Soissons · Jean Bullant",
                    0,
                    scale=0.80,
                ),
            }
        )

        # 6c) Cartel monumental adosado al Pórtico Oeste de la Bourse (x=-1295 respaldo macizo en z=-1167..-1164)
        #     También despeja el antiguo farol Fase A en (-1298, 64..68, -1166) donde está Henri Blondel
        self.fill_box(-1299, 63, -1167, -1297, 63, -1165, "minecraft:polished_andesite")
        self.fill_box(-1299, 64, -1167, -1296, 70, -1164, "minecraft:air")
        self.fill_box(-1295, 64, -1167, -1295, 70, -1164, "minecraft:smooth_sandstone")
        self.display_entities.append(
            {
                "kind": "facade",
                "title": "BOURSE DE COMMERCE · RUE DE VIARMES",
                "full_text": "PINAULT COLLECTION · 1889\nBOURSE DE COMMERCE\nHenri Blondel & Tadao Ando · Rotonde",
                "x": -1295.06,
                "y": 67.15,
                "z": -1165.00,
                "yaw": 90.0,
                "scale": 0.45,
                "nbt": _native_plaque_nbt(
                    "PINAULT COLLECTION · 1889",
                    "BOURSE DE COMMERCE",
                    "Henri Blondel & Tadao Ando · Rotonde",
                    yaw_deg=90.0,
                    scale=0.45,
                ),
            }
        )

        # 6d) Cartel monumental adosado a la cara sur de la Colonne Médicis (pedestal macizo z=-1119, frente en z=-1117.94)
        self.fill_box(cx_m - 1, 69, cz_m + 2, cx_m + 1, 72, cz_m + 2, "minecraft:smooth_sandstone")
        self.fill_box(cx_m - 1, 69, cz_m + 3, cx_m + 1, 72, cz_m + 4, "minecraft:air")
        self.display_entities.append(
            {
                "kind": "facade",
                "title": "COLONNE MÉDICIS · 1575",
                "full_text": "HÔTEL DE SOISSONS · 1575\nCOLONNE MÉDICIS\nJean Bullant · Horloge solaire",
                "x": -1210.50,
                "y": 70.65,
                "z": -1117.94,
                "yaw": 0.0,
                "scale": 0.45,
                "nbt": _native_plaque_nbt(
                    "HÔTEL DE SOISSONS · 1575",
                    "COLONNE MÉDICIS",
                    "Jean Bullant · Horloge solaire",
                    yaw_deg=0.0,
                    scale=0.45,
                ),
            }
        )

    def build_all(self) -> dict[str, int]:
        self.build_wave0_clear()
        self.build_wave1_bourse()
        self.build_wave2_colonne_y_abords()
        return {
            "total_voxels": len(self.voxels),
            "displays": len(self.display_entities),
        }

    # ------------------------------------------------------------------
    # Validación 3D offline: BFS peatonal completo + auditoría 3D
    # ------------------------------------------------------------------
    def _build_overlay(self) -> OverlayWorld:
        ov = OverlayWorld(self.world)
        for (x, y, z), blk in self.voxels.items():
            ov.set_block(x, y, z, base_block_id(blk))
        return ov

    def verify_walkability(self, ov: OverlayWorld) -> tuple[bool, dict[str, Any]]:
        def walkable(x: int, y: int, z: int) -> bool:
            below = base_block_id(ov.get_block(x, y - 1, z))
            b0 = base_block_id(ov.get_block(x, y, z))
            b1 = base_block_id(ov.get_block(x, y + 1, z))
            return below not in NON_SOLID_SET and b0 in NON_SOLID_SET and b1 in NON_SOLID_SET

        start = (-1302, 64, -1168)
        visited: dict[tuple[int, int, int], int] = {}
        if walkable(*start):
            q: deque[tuple[int, int, int]] = deque([start])
            visited[start] = 0
            while q:
                cx, cy, cz = q.popleft()
                d = visited[(cx, cy, cz)]
                for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    nx, nz = cx + dx, cz + dz
                    if not (self.bbox[0] <= nx <= self.bbox[1] and self.bbox[2] <= nz <= self.bbox[3]):
                        continue
                    for dy in (0, 1, -1):
                        ny = cy + dy
                        if 62 <= ny <= 77 and (nx, ny, nz) not in visited and walkable(nx, ny, nz):
                            visited[(nx, ny, nz)] = d + 1
                            q.append((nx, ny, nz))
                            break

        targets = {
            "pelle_bourse": (-1300, 64, -1168),
            "npc_henri_blondel": (-1298, 64, -1166),
            "rotonde_tadao_ando": (-1246, 64, -1156),
            "pasarela_ando_y74": (-1262, 74, -1160),
            "pasaje_este_mandela": (-1199, 64, -1156),
            "pelle_colonne": (-1218, 64, -1114),
            "npc_cosimo_ruggieri": (-1216, 64, -1116),
            "fontaine_colonne": (-1211, 64, -1117),
        }
        res: dict[str, Any] = {}
        all_ok = True
        for name, tgt in targets.items():
            best = None
            radius = 0 if name.startswith("npc_") else (5 if "pasarela" in name else 4)
            for ox in range(-radius, radius + 1):
                for oz in range(-radius, radius + 1):
                    for oy in ([0] if name.startswith("npc_") else [-1, 0, 1]):
                        cand = (tgt[0] + ox, tgt[1] + oy, tgt[2] + oz)
                        if cand in visited and (best is None or visited[cand] < best):
                            best = visited[cand]
            ok = best is not None
            if not ok:
                all_ok = False
            res[name] = {"ok": ok, "pos": tgt, "steps": best}
        return all_ok, res

    def verify_3d_signs(self, ov: OverlayWorld) -> tuple[bool, list[dict[str, Any]]]:
        issues: list[dict[str, Any]] = []
        for d in self.display_entities:
            txt_full = d.get("full_text", d["title"])
            sim = {
                "id": "minecraft:text_display",
                "Pos": [d["x"], d["y"], d["z"]],
                "Rotation": [d["yaw"], 0.0],
                "text": {"text": "", "extra": [{"text": txt_full, "color": "white", "bold": 1}]},
                "Tags": ["paris_bourse_colonne_hero"],
                "transformation": {"scale": [d["scale"]] * 3},
            }
            flags = aq.audit_single_text_display_3d(ov, sim).get("flags", [])
            if flags:
                issues.append({"source": "NEW", "pos": sim["Pos"], "flags": flags, "text": d["title"]})

        for ent in self.world.iter_entities_in_bbox(-1340, -1185, -1220, -1095):
            if ent.get("id") != "minecraft:text_display":
                continue
            if "paris_bourse_colonne_hero" in (ent.get("Tags") or []):
                continue
            flags = aq.audit_single_text_display_3d(ov, ent).get("flags", [])
            if flags:
                issues.append(
                    {
                        "source": "EXISTING",
                        "pos": [round(float(v), 2) for v in ent["Pos"]],
                        "flags": flags,
                        "text": aq.extract_plain_text(ent.get("text", "")),
                    }
                )
        return len(issues) == 0, issues

    def render_elevations(self, ov: OverlayWorld, bfs: dict[str, Any]) -> Path:
        img = Image.new("RGB", (1180, 680), (16, 20, 28))
        draw = ImageDraw.Draw(img)

        # Planta superior (step 1 sobre todo el bbox)
        pw = (self.bbox[1] - self.bbox[0]) // 2 + 1
        ph = (self.bbox[3] - self.bbox[2]) // 2 + 1
        top = np.zeros((ph, pw, 3), dtype=np.uint8)
        top[:, :] = (20, 26, 34)
        for ix in range(pw):
            x = self.bbox[0] + ix * 2
            for iz in range(ph):
                z = self.bbox[2] + iz * 2
                for y in range(117, 61, -1):
                    b = base_block_id(ov.get_block(x, y, z))
                    if b != "minecraft:air":
                        rgb = BLOCK_RGB.get(b, (180, 180, 180))
                        shade = min(1.22, 0.72 + max(0, y - 62) * 0.01)
                        top[iz, ix] = tuple(min(255, int(v * shade)) for v in rgb)
                        break
        top_im = Image.fromarray(top).resize((pw * 4, ph * 4), Image.Resampling.NEAREST)
        img.paste(top_im, (24, 56))
        draw.text((24, 34), "Planta: Bourse de Commerce (-1246, -1156) + Pórtico (O) + Colonne Médicis (-1211, -1121)", fill=(245, 210, 120))
        for nm, info in bfs.items():
            tx, _, tz = info["pos"]
            px = 24 + int(((tx - self.bbox[0]) / 2.0) * 4)
            pz = 56 + int(((tz - self.bbox[2]) / 2.0) * 4)
            col = (60, 240, 130) if info["ok"] else (255, 65, 65)
            draw.ellipse([px - 5, pz - 5, px + 5, pz + 5], fill=col, outline=(0, 0, 0))
            draw.text((px + 7, pz - 6), nm, fill=(240, 248, 255))

        # Sección / Alzado E-O por Z = -1156 (X=-1302..-1192, Y=62..117)
        sx0, sx1, sy0, sy1 = -1302, -1192, 62, 117
        b_arr = np.zeros((sy1 - sy0 + 1, sx1 - sx0 + 1, 3), dtype=np.uint8)
        b_arr[:, :] = (18, 28, 42)
        for ix, x in enumerate(range(sx0, sx1 + 1)):
            for y in range(sy0, sy1 + 1):
                for z in range(-1100, -1208, -1):
                    b = base_block_id(ov.get_block(x, y, z))
                    if b != "minecraft:air":
                        b_arr[sy1 - y, ix] = BLOCK_RGB.get(b, (210, 200, 180))
                        break
        b_im = Image.fromarray(b_arr).resize(((sx1 - sx0 + 1) * 5, (sy1 - sy0 + 1) * 4), Image.Resampling.NEAREST)
        img.paste(b_im, (340, 66))
        draw.text((340, 44), "Alzado Sur · Bourse de Commerce (Frontón Oeste, Cúpula 1811 & Colonne Médicis)", fill=(245, 210, 120))

        # Corte Axial por el Centro (Z=-1156) mostrando el Cilindro de Tadao Ando y el Fresco
        c_arr = np.zeros((sy1 - sy0 + 1, sx1 - sx0 + 1, 3), dtype=np.uint8)
        c_arr[:, :] = (16, 22, 32)
        for ix, x in enumerate(range(sx0, sx1 + 1)):
            for y in range(sy0, sy1 + 1):
                for z in range(-1156, -1208, -1):
                    b = base_block_id(ov.get_block(x, y, z))
                    if b != "minecraft:air":
                        c_arr[sy1 - y, ix] = BLOCK_RGB.get(b, (210, 200, 180))
                        break
        c_im = Image.fromarray(c_arr).resize(((sx1 - sx0 + 1) * 5, (sy1 - sy0 + 1) * 4), Image.Resampling.NEAREST)
        img.paste(c_im, (340, 360))
        draw.text((340, 338), "Corte Central · Interior Tadao Ando (escalera Y=64->74) + Fresco 1889 + Cúpula", fill=(245, 210, 120))

        # Alzado Sur cercano · Colonne Médicis (-1220..-1202, Y=62..115)
        cx0, cx1, cy0, cy1 = -1220, -1202, 62, 115
        col_arr = np.zeros((cy1 - cy0 + 1, cx1 - cx0 + 1, 3), dtype=np.uint8)
        col_arr[:, :] = (18, 28, 42)
        for ix, x in enumerate(range(cx0, cx1 + 1)):
            for y in range(cy0, cy1 + 1):
                for z in range(-1112, -1129, -1):
                    b = base_block_id(ov.get_block(x, y, z))
                    if b != "minecraft:air":
                        col_arr[cy1 - y, ix] = BLOCK_RGB.get(b, (210, 200, 180))
                        break
        col_im = Image.fromarray(col_arr).resize(((cx1 - cx0 + 1) * 10, (cy1 - cy0 + 1) * 4), Image.Resampling.NEAREST)
        img.paste(col_im, (950, 100))
        draw.text((950, 76), "Colonne Médicis (1575)", fill=(245, 210, 120))

        draw.text((24, 10), "FASE B · BLOQUE 3: BOURSE DE COMMERCE & COLONNE ASTROLOGIQUE (MÉDICIS)", fill=(248, 232, 182))
        img.save(ELEVATIONS_PNG)
        return ELEVATIONS_PNG

    def render_isometric_3d(self, ov: OverlayWorld) -> Path:
        w_im, h_im = 1140, 680
        canvas = np.full((h_im, w_im, 3), (15, 22, 34), dtype=np.uint8)
        zbuf = np.full((h_im, w_im), -1e9, dtype=np.float32)

        ox, oy = w_im // 2, 470
        cx_r, cz_r = -1248.0, -1150.0
        sx, sy, sz = 3.2, 1.85, 3.6
        for (x, y, z), raw_b in self.voxels.items():
            b = base_block_id(raw_b)
            if b == "minecraft:air" or y < 63:
                continue
            rx = x - cx_r
            rz = z - cz_r
            ry = y - 63
            px = int(round(ox + (rx * 0.86 + rz * 0.50) * sx))
            py = int(round(oy + (rz * 0.86 - rx * 0.50) * sy - ry * sz))
            depth = -(rx * 0.50 - rz * 0.86) + ry * 0.01
            rgb = BLOCK_RGB.get(b, (200, 195, 185))
            shade = min(1.18, 0.76 + max(0, ry) * 0.008)
            col = tuple(min(255, int(v * shade)) for v in rgb)
            for dx in (0, 1):
                for dy in (0, 1):
                    ix, iy = px + dx, py + dy
                    if 0 <= ix < w_im and 0 <= iy < h_im and depth >= zbuf[iy, ix]:
                        zbuf[iy, ix] = depth
                        canvas[iy, ix] = col

        im = Image.fromarray(canvas)
        draw = ImageDraw.Draw(im)
        draw.text((24, 16), "VISTA 3D ISOMÉTRICA (SUROESTE) — BOURSE DE COMMERCE & COLONNE MÉDICIS", fill=(248, 232, 182))
        draw.text((24, 38), "Pórtico corintio con frontón (Croisy) · Cúpula Bélanger (1811) · Cilindro Tadao Ando · Columna de 1575", fill=(135, 220, 250))
        im.save(ISO_3D_PNG)
        return ISO_3D_PNG


def _summon_npc_cmds() -> list[tuple[str, str]]:
    cmds: list[tuple[str, str]] = []
    specs = [
        (
            "Henri Blondel",
            "bourse_de_commerce",
            -1297.50,
            64.00,
            -1165.50,
            105.0,
            "minecraft:mason",
            "minecraft:plains",
        ),
        (
            "Cosimo Ruggieri",
            "colonne_astrologique",
            -1215.50,
            64.00,
            -1115.50,
            35.0,
            "minecraft:cleric",
            "minecraft:taiga",
        ),
    ]
    for name, pid, x, y, z, yaw, prof, vtype in specs:
        custom_name = f'{{text:"{name}",color:"gold",bold:1b}}'
        nbt = (
            f'{{CustomName:{custom_name},CustomNameVisible:1b,'
            f'Silent:1b,Invulnerable:1b,NoAI:1b,PersistenceRequired:1b,'
            f'Rotation:[{yaw:.1f}f,0.0f],'
            f'VillagerData:{{level:5,profession:"{prof}",type:"{vtype}"}},'
            f'Tags:["paris_npc_id_{pid}","paris_chronicle_npc"]}}'
        )
        cmds.append((name, f"execute unless entity @e[tag=paris_npc_id_{pid}] run summon minecraft:villager {x:.2f} {y:.2f} {z:.2f} {nbt}"))
    return cmds


def inject_live(builder: BourseColonneBuilder, batch_size: int = 12288) -> None:
    health = mc_bridge.request_json("/mcp/health")
    print(f"[Live OK] Minecraft {health.get('mc_version')} | Jugadores: {health.get('players')}")

    regions = [
        ("Wave0_Clear_Bourse_Colonne", "forceload add -1328 -1232 -1184 -1088"),
        ("Wave1_Bourse_de_Commerce", "forceload add -1328 -1232 -1184 -1088"),
        ("Wave2_Colonne_Medicis_y_Abords", "forceload add -1328 -1216 -1184 -1088"),
    ]
    total_sent = 0
    for wname, fcmd in regions:
        wmap = builder.waves.get(wname, {})
        if not wmap:
            continue
        mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
        mc_bridge.request_json("/mcp/command", {"command": fcmd})
        time.sleep(0.35)
        items = sorted(wmap.items(), key=lambda kv: (kv[0][1], kv[0][0], kv[0][2]))
        payload = [{"x": x, "y": y, "z": z, "block": blk} for (x, y, z), blk in items]
        for i in range(0, len(payload), batch_size):
            mc_bridge.request_json("/mcp/set_blocks", {"blocks": payload[i : i + batch_size]}, timeout=60.0)
        total_sent += len(payload)
        print(f"  [Live] {wname:38s}: {len(payload):,} bloques OK", flush=True)

    mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
    mc_bridge.request_json("/mcp/command", {"command": "forceload add -1328 -1200 -1184 -1088"})
    time.sleep(0.25)

    for cleanup in (
        "kill @e[tag=paris_bourse_colonne_hero]",
        "execute positioned -1300 64 -1168 if entity @e[tag=paris_history_plaque,distance=..6] run kill @e[tag=paris_history_plaque,distance=..6]",
        "execute positioned -1218 64 -1114 if entity @e[tag=paris_history_plaque,distance=..6] run kill @e[tag=paris_history_plaque,distance=..6]",
    ):
        try:
            mc_bridge.request_json("/mcp/command", {"command": cleanup})
        except mc_bridge.BridgeConnectionError:
            pass

    for d in builder.display_entities:
        res = mc_bridge.request_json(
            "/mcp/command",
            {"command": f"summon minecraft:text_display {d['x']:.2f} {d['y']:.2f} {d['z']:.2f} {d['nbt']}"},
        )
        if not res.get("ok"):
            raise RuntimeError(f"Error al crear cartel {d['title']}: {res}")
    print(f"  [Live] Carteles Pelles + Bourse + Colonne creados: {len(builder.display_entities)}", flush=True)

    for npc_name, cmd in _summon_npc_cmds():
        res_npc = mc_bridge.request_json("/mcp/command", {"command": cmd})
        print(f"  [Live] Guía NPC {npc_name}: ok={res_npc.get('ok')}", flush=True)

    mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
    save_res = mc_bridge.request_json("/mcp/save", {})
    if not save_res.get("saved"):
        raise RuntimeError(f"Error en /mcp/save: {save_res}")
    print(f"=== FASE B BLOQUE 3 · BOURSE & COLONNE EN VIVO ({total_sent:,} bloques + /mcp/save OK) ===")


def px_check(py: int) -> bool:
    return py >= 87


def main() -> None:
    ap = argparse.ArgumentParser(description="Quartier 2 · Fase B Bloque 3: Bourse de Commerce & Colonne Astrologique")
    grp = ap.add_mutually_exclusive_group()
    grp.add_argument("--dry-run", action="store_true", help="Valida BFS 3D, auditoría 3D y genera vistas previas.")
    grp.add_argument("--live", action="store_true", help="Inyecta en Minecraft y guarda con /mcp/save.")
    args = ap.parse_args()

    world = aq.AnvilWorld(aq.DEFAULT_OVERWORLD_DIR)
    builder = BourseColonneBuilder(world)
    counts = builder.build_all()
    ov = builder._build_overlay()
    bfs_ok, bfs = builder.verify_walkability(ov)
    signs_ok, sign_issues = builder.verify_3d_signs(ov)
    p_elev = builder.render_elevations(ov, bfs)
    p_iso = builder.render_isometric_3d(ov)

    print("=" * 88)
    print(
        f"BOURSE & COLONNE VALIDACIÓN | Vóxeles: {counts['total_voxels']:,} | "
        f"Carteles nuevos: {counts['displays']} | Defectos 3D simulados: {len(sign_issues)}"
    )
    print(f"Alzados:  {p_elev}")
    print(f"Vista 3D: {p_iso}")
    for k, info in bfs.items():
        print(f"  BFS {k:24s}: {'OK' if info['ok'] else 'FAIL'} | pos={info['pos']} | pasos={info['steps']}")
    if sign_issues:
        for iss in sign_issues:
            print(f"  [SIGN ISSUE - {iss['source']}] {iss['flags']} {iss['pos']} -> {iss['text']}")
    print("=" * 88)

    if not bfs_ok:
        raise SystemExit("Fallo de conectividad peatonal BFS 3D en Bourse/Colonne.")
    if not signs_ok:
        raise SystemExit(f"Fallo de auditoría 3D: {len(sign_issues)} defectos simulados.")

    if not args.live:
        print("[Dry-Run OK] CERO bloques modificados en Minecraft. Bourse & Colonne verificadas al 100%.")
        return
    inject_live(builder)


if __name__ == "__main__":
    main()
