#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
París Monumental (Escala 1.5:1) — Cierre del Quartier 1 (Saint-Germain-l'Auxerrois):
  - Wave0_VertGalant_B4_Fixes:
      * Restaura el poste/tótem de la placa «SQUARE DU VERT-GALANT · Pointe de la Cité» en (-1185, 56..60, -221).
      * Ensancha la estela templaria de Jacques de Molay en X=-1078 a Z=-219..-215 (5 bloques)
        y ajusta la escala de la placa «JACQUES DE MOLAY» a 0.50 para 0 overhang 3D.
  - Wave1_Place_de_l_Ecole (Placa #6 — «La Place de l'École», X=-1096..-1080, Z=-525..-508):
      * Pavimento radial en losa caliza y granito en torno a la desaparecida Fontaine de Bralle (1806–1855)
        en (-1087, 64..71, -518), con frontón clásico, pilón octogonal, caño de bronce y surtidor de agua.
      * 4 bancos Davioud, 4 farolas Oudry, Pelle Starck en (-1082, 64, -513) y NPC Ingénieur François-Jean Bralle.
  - Wave2_Chapelle_Saint_Eloi (Placa #7 — «Chapelle Saint-Éloi des Orfèvres», X=-709..-698, Z=-585..-573):
      * Calzada adoquinada de la Rue des Orfèvres y portada renacentista tallada en el n.º 8 (X=-699..-698, Z=-583..-575)
        con pilastras, frontón, vitrales áureos y cartel enrasado «CHAPELLE SAINT-ÉLOI · ORFÈVRES (1550)».
      * 2 farolas Oudry de pared/acera, Pelle Starck en (-701, 64, -576) y NPC Maître Guillaume de la Haye.
  - Wave3_Quai_des_Orfevres (Placa #8 — «Quai des Orfèvres», X=-734..-714, Z=-54..-44):
      * Portada monumental Second Empire del «36, quai des Orfèvres» en Z=-54..-52 (X=-728..-718),
        con arco de piedra caliza, linternas de hierro forjado y cartel enrasado «36 QUAI DES ORFÈVRES · POLICE JUDICIAIRE».
      * Explanada empedrada con 3 bancos Davioud, 3 farolas Oudry, Pelle Starck en (-726, 64, -49) y NPC Alphonse Bertillon.

Uso:
  python paris_notre_dame/build_plaques6_7_8_q01_finale.py --dry-run
  python paris_notre_dame/build_plaques6_7_8_q01_finale.py --live
"""

from __future__ import annotations

import argparse
import json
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
CHRONICLE_FILE = PARIS_DIR / "chronicles" / "placas_historia.json"
PREVIEW_PNG = PARIS_DIR / "plaques6_7_8_q01_finale_preview.png"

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
    "minecraft:andesite",
    "minecraft:polished_andesite",
    "minecraft:cobblestone",
    "minecraft:stone",
    "minecraft:stone_bricks",
    "minecraft:chiseled_stone_bricks",
    "minecraft:smooth_stone",
    "minecraft:smooth_stone_slab",
    "minecraft:sandstone",
    "minecraft:cut_sandstone",
    "minecraft:chiseled_sandstone",
    "minecraft:smooth_sandstone",
    "minecraft:smooth_sandstone_stairs",
    "minecraft:smooth_sandstone_slab",
    "minecraft:sandstone_wall",
    "minecraft:polished_deepslate",
    "minecraft:deepslate_bricks",
    "minecraft:deepslate_brick_wall",
    "minecraft:deepslate_tiles",
    "minecraft:gray_concrete",
    "minecraft:black_concrete",
    "minecraft:dark_oak_stairs",
    "minecraft:dark_oak_slab",
    "minecraft:dark_oak_door",
    "minecraft:spruce_trapdoor",
    "minecraft:iron_bars",
    "minecraft:gold_block",
    "minecraft:copper_block",
    "minecraft:waxed_weathered_copper",
    "minecraft:yellow_stained_glass",
    "minecraft:tinted_glass",
    "minecraft:water",
    "minecraft:lantern",
    "minecraft:sea_lantern",
    "minecraft:poppy",
    "minecraft:cornflower",
    "minecraft:dandelion",
    "minecraft:grass_block",
    "minecraft:dirt",
}

BLOCK_RGB: dict[str, tuple[int, int, int]] = dict(_HERO_RGB)
BLOCK_RGB.update(
    {
        "minecraft:andesite": (132, 134, 136),
        "minecraft:polished_andesite": (146, 148, 150),
        "minecraft:cobblestone": (118, 118, 120),
        "minecraft:cut_sandstone": (219, 206, 168),
        "minecraft:chiseled_sandstone": (212, 198, 156),
        "minecraft:smooth_sandstone": (224, 212, 174),
        "minecraft:polished_deepslate": (68, 72, 78),
        "minecraft:deepslate_bricks": (62, 65, 72),
        "minecraft:deepslate_brick_wall": (62, 65, 72),
        "minecraft:deepslate_tiles": (54, 57, 63),
        "minecraft:gray_concrete": (70, 74, 80),
        "minecraft:black_concrete": (24, 26, 30),
        "minecraft:dark_oak_stairs": (76, 52, 34),
        "minecraft:dark_oak_slab": (76, 52, 34),
        "minecraft:gold_block": (236, 196, 62),
        "minecraft:copper_block": (184, 110, 74),
        "minecraft:waxed_weathered_copper": (106, 154, 132),
        "minecraft:yellow_stained_glass": (235, 205, 92),
        "minecraft:water": (62, 128, 212),
        "minecraft:lantern": (246, 214, 120),
        "minecraft:grass_block": (98, 156, 72),
    }
)


def _flush_wall_plaque_nbt(
    title: str,
    subtitle: str,
    header: str,
    yaw_deg: float,
    scale: float = 0.50,
    line_width: int = 190,
    accent: str = "#F5C85C",
) -> str:
    txt = {
        "text": "",
        "extra": [
            {"text": f"{header}\n", "color": accent, "bold": True},
            {"text": title, "color": "white", "bold": True},
            {"text": f"\n{subtitle}", "color": "#D4DCE4", "bold": False},
        ],
    }
    raw_json = json.dumps(txt, ensure_ascii=False)
    return (
        f"{{text:{_snbt_str(raw_json)},billboard:\"fixed\",alignment:\"center\","
        f"line_width:{line_width},background:{STARCK_BG},shadow:0b,see_through:0b,"
        f"view_range:0.75f,Rotation:[{yaw_deg:.1f}f,0.0f],"
        f"transformation:{{left_rotation:[0f,0f,0f,1f],translation:[0f,0f,0f],"
        f"right_rotation:[0f,0f,0f,1f],scale:[{scale:.2f}f,{scale:.2f}f,{scale:.2f}f]}}}}"
    )


class Q1FinaleBuilder:
    """Construye los micro-ajustes B.4 de Vert-Galant y las placas #6, #7 y #8 de Q1."""

    def __init__(self, world: aq.AnvilWorld) -> None:
        self.world = world
        self.voxels: dict[tuple[int, int, int], str] = {}
        self.waves: dict[str, dict[tuple[int, int, int], str]] = {}
        self.current_wave = "Wave0_VertGalant_B4_Fixes"
        self.display_entities: list[dict[str, Any]] = []

    def set_block(self, x: int, y: int, z: int, blk: str) -> None:
        if blk != "minecraft:air" and base_block_id(blk) not in VALID_BLOCKS:
            raise ValueError(f"Bloque no permitido en lista blanca: {blk}")
        pt = (int(x), int(y), int(z))
        self.voxels[pt] = blk
        self.waves.setdefault(self.current_wave, {})[pt] = blk

    def fill_box(self, x0: int, y0: int, z0: int, x1: int, y1: int, z1: int, blk: str) -> None:
        for x in range(min(x0, x1), max(x0, x1) + 1):
            for y in range(min(y0, y1), max(y0, y1) + 1):
                for z in range(min(z0, z1), max(z0, z1) + 1):
                    self.set_block(x, y, z, blk)

    def clear_air(self, x0: int, y0: int, z0: int, x1: int, y1: int, z1: int) -> None:
        self.fill_box(x0, y0, z0, x1, y1, z1, "minecraft:air")

    def add_oudry_lamp(self, x: int, y: int, z: int) -> None:
        self.set_block(x, y, z, "minecraft:polished_deepslate")
        self.set_block(x, y + 1, z, "minecraft:deepslate_brick_wall")
        self.set_block(x, y + 2, z, "minecraft:deepslate_brick_wall")
        self.set_block(x, y + 3, z, "minecraft:deepslate_brick_wall")
        self.set_block(x, y + 4, z, "minecraft:lantern")

    def add_davioud_bench(self, x: int, y: int, z: int, axis: str = "x", facing: str = "south") -> None:
        if axis == "x":
            self.set_block(x - 1, y, z, f"minecraft:dark_oak_stairs[facing={facing}]")
            self.set_block(x, y, z, f"minecraft:dark_oak_stairs[facing={facing}]")
            self.set_block(x + 1, y, z, f"minecraft:dark_oak_stairs[facing={facing}]")
        else:
            self.set_block(x, y, z - 1, f"minecraft:dark_oak_stairs[facing={facing}]")
            self.set_block(x, y, z, f"minecraft:dark_oak_stairs[facing={facing}]")
            self.set_block(x, y, z + 1, f"minecraft:dark_oak_stairs[facing={facing}]")

    def add_pelle(self, x: int, y: int, z: int, title: str, arr: str, subtitle: str, yaw_deg: float, plaque_id: str) -> None:
        pelle_blocks: dict[tuple[int, int, int], str] = {}
        add_pelle_blocks(pelle_blocks, x, y, z)
        for pt, blk in pelle_blocks.items():
            self.set_block(pt[0], pt[1], pt[2], blk)
        self.clear_air(x - 1, y + 4, z - 1, x + 1, y + 5, z + 1)
        # Reponer cabeza/disco sólido de Pelle en y+3..y+4 tras limpieza aérea alrededor
        self.set_block(x, y + 3, z, "minecraft:gray_concrete")
        self.set_block(x, y + 4, z, "minecraft:smooth_stone_slab")
        off = {0.0: (0.0, 0.56), 180.0: (0.0, -0.56), 90.0: (-0.56, 0.0), 270.0: (0.56, 0.0)}
        dx, dz = off.get(round(yaw_deg) % 360, (0.0, 0.56))
        self.display_entities.append(
            {
                "kind": "pelle",
                "wave": self.current_wave,
                "plaque_id": plaque_id,
                "title": title,
                "x": x + 0.5 + dx,
                "y": y + 3.45,
                "z": z + 0.5 + dz,
                "yaw": yaw_deg,
                "nbt": build_pelle_starck_nbt(title, arr, subtitle, yaw_deg, scale=0.80),
                "replaces_pos": (x, y, z),
            }
        )

    # ------------------------------------------------------------------
    # WAVE 0: Correcciones B.4 en Square du Vert-Galant
    # ------------------------------------------------------------------
    def build_wave0_vert_galant_fixes(self) -> None:
        self.current_wave = "Wave0_VertGalant_B4_Fixes"

        # 1) Restaurar tótem/poste sólido bajo el cartel callejero «SQUARE DU VERT-GALANT | Pointe de la Cité»
        #    ubicado en (-1184.5, 59.5, -221.05 / -219.95)
        self.set_block(-1185, 55, -221, "minecraft:polished_andesite")
        self.set_block(-1185, 56, -221, "minecraft:polished_deepslate")
        self.fill_box(-1185, 57, -221, -1185, 59, -221, "minecraft:deepslate_bricks")
        self.fill_box(-1186, 59, -221, -1184, 59, -221, "minecraft:gray_concrete")
        self.set_block(-1185, 60, -221, "minecraft:smooth_stone_slab")
        self.clear_air(-1186, 57, -222, -1184, 60, -222)
        self.clear_air(-1186, 57, -220, -1184, 60, -220)

        # 2) Ensanchar la estela templaria de Jacques de Molay a Z=-219..-215 (5 bloques) y bajar la placa a 0.50
        self.fill_box(-1078, 56, -219, -1078, 58, -215, "minecraft:smooth_sandstone")
        self.fill_box(-1078, 59, -219, -1078, 59, -215, "minecraft:smooth_sandstone_slab")
        self.set_block(-1078, 56, -217, "minecraft:chiseled_sandstone")
        self.set_block(-1078, 58, -217, "minecraft:chiseled_sandstone")
        # Asegurar franja oeste X=-1079 despejada de barrotes/bloques en y=56..60 delante de la estela
        self.clear_air(-1079, 56, -219, -1079, 60, -215)
        self.display_entities.append(
            {
                "kind": "templar_replace",
                "wave": self.current_wave,
                "plaque_id": "vert_galant",
                "title": "JACQUES DE MOLAY (B.4 fix)",
                "x": -1078.06,
                "y": 58.10,
                "z": -216.50,
                "yaw": 90.0,
                "nbt": _flush_wall_plaque_nbt(
                    "JACQUES DE MOLAY",
                    "Dernier Grand Maître · Îlot des Templiers",
                    "ORDRE DU TEMPLE · 18 MARS 1314",
                    yaw_deg=90.0,
                    scale=0.50,
                    line_width=195,
                ),
            }
        )

    # ------------------------------------------------------------------
    # WAVE 1: Placa #6 — La Place de l'École
    # ------------------------------------------------------------------
    def build_wave1_place_ecole(self) -> None:
        self.current_wave = "Wave1_Place_de_l_Ecole"

        # 1) Pavimento radial respetando estrictamente fachadas existentes (top_y < 68)
        cx, cz = -1087, -518
        for x in range(-1096, -1078):
            for z in range(-526, -509):
                # No pisar la esquina diagonal del edificio NE (seguro dejando x <= -1082 o z >= -512)
                if any(
                    self.world.get_block(x, yy, z) not in NON_SOLID_SET
                    for yy in range(66, 76)
                ):
                    continue
                d2 = (x - cx) ** 2 + (z - cz) ** 2
                if d2 <= 22:
                    blk = "minecraft:polished_andesite" if (x + z) % 2 == 0 else "minecraft:smooth_sandstone"
                elif d2 <= 55:
                    blk = "minecraft:cut_sandstone" if (abs(x - cx) <= 1 or abs(z - cz) <= 1) else "minecraft:andesite"
                else:
                    blk = "minecraft:cobblestone"
                self.set_block(x, 63, z, blk)
                self.clear_air(x, 64, z, x, 73, z)

        # 2) Desaparecida Fontaine de Bralle (1806–1855) en (-1087, 64..71, -518)
        #    Pilón circular inferior (radio 2.3) + núcleo arquitectónico con frontón clásico y surtidor
        for dx in range(-2, 3):
            for dz in range(-2, 3):
                dist2 = dx * dx + dz * dz
                if dist2 <= 5:
                    self.set_block(cx + dx, 63, cz + dz, "minecraft:polished_deepslate")
                    if dist2 >= 3:
                        self.set_block(cx + dx, 64, cz + dz, "minecraft:smooth_stone_slab")
                    elif dist2 >= 1:
                        self.set_block(cx + dx, 64, cz + dz, "minecraft:water")

        # Cuerpo neoclásico central de la fuente: cuerpo ancho (3 bloques X en cz=-518) con pilastras y frontón
        for dx in (-1, 0, 1):
            self.set_block(cx + dx, 64, cz, "minecraft:polished_deepslate")
            self.set_block(cx + dx, 65, cz, "minecraft:cut_sandstone" if dx != 0 else "minecraft:chiseled_sandstone")
            self.set_block(cx + dx, 66, cz, "minecraft:smooth_sandstone")
            self.set_block(cx + dx, 67, cz, "minecraft:smooth_sandstone_slab" if dx != 0 else "minecraft:smooth_sandstone")
        self.set_block(cx, 68, cz, "minecraft:chiseled_sandstone")
        self.set_block(cx, 69, cz, "minecraft:smooth_sandstone_slab")
        # Caño de bronce/cobre y taza baja hacia el frente sur (+Z) sin invadir la altura del cartel (y=66..67)
        self.set_block(cx, 65, cz + 1, "minecraft:copper_block")
        self.set_block(cx - 1, 65, cz - 1, "minecraft:copper_block")
        # Contrafuerte trasero en cz-1
        self.fill_box(cx - 1, 64, cz - 1, cx + 1, 66, cz - 1, "minecraft:cut_sandstone")

        # Placa conmemorativa histórica sobre la cara sur (+Z) del cuerpo ancho de la fuente (z = cz + 1.06)
        self.display_entities.append(
            {
                "kind": "monument",
                "wave": self.current_wave,
                "plaque_id": "place_ecole",
                "title": "FONTAINE DE BRALLE (1806–1855)",
                "x": cx + 0.5,
                "y": 66.50,
                "z": cz + 1.06,
                "yaw": 0.0,
                "scale": 0.42,
                "nbt": _flush_wall_plaque_nbt(
                    "FONTAINE DE BRALLE (1806)",
                    "Architecte François-Jean Bralle",
                    "PLACE DE L'ÉCOLE · 1er ARR.",
                    yaw_deg=0.0,
                    scale=0.42,
                    line_width=165,
                ),
            }
        )

        # 3) 4 farolas Oudry + 4 bancos Davioud + parterre floral
        for lx, lz in [(-1093, -523), (-1082, -523), (-1093, -513), (-1084, -511)]:
            self.add_oudry_lamp(lx, 64, lz)
        self.add_davioud_bench(-1092, 64, -518, axis="z", facing="east")
        self.add_davioud_bench(-1087, 64, -523, axis="x", facing="south")
        self.add_davioud_bench(-1087, 64, -512, axis="x", facing="north")
        self.add_davioud_bench(-1082, 64, -518, axis="z", facing="west")
        for fx, fz, flw in [(-1092, -521, "minecraft:poppy"), (-1092, -515, "minecraft:cornflower"), (-1083, -521, "minecraft:dandelion")]:
            self.set_block(fx, 63, fz, "minecraft:grass_block")
            self.set_block(fx, 64, fz, flw)

        # 4) Pelle Starck oficial en (-1082, 64, -513) mirando al oeste (-X, yaw=90) hacia el centro de la plaza
        self.add_pelle(
            -1082,
            64,
            -513,
            "LA PLACE DE L'ÉCOLE",
            "1er ARR.",
            "Fontaine de Bralle (1806)",
            90.0,
            "place_ecole",
        )

    # ------------------------------------------------------------------
    # WAVE 2: Placa #7 — Chapelle Saint-Éloi des Orfèvres
    # ------------------------------------------------------------------
    def build_wave2_chapelle_saint_eloi(self) -> None:
        self.current_wave = "Wave2_Chapelle_Saint_Eloi"

        # 1) Calzada adoquinada de Rue des Orfèvres (X=-708..-699, Z=-585..-573)
        for x in range(-708, -698):
            for z in range(-585, -572):
                if any(self.world.get_block(x, yy, z) not in NON_SOLID_SET for yy in range(66, 75)):
                    continue
                if x in (-700, -699):
                    blk = "minecraft:polished_andesite"
                elif x in (-705, -704):
                    blk = "minecraft:andesite"
                else:
                    blk = "minecraft:cobblestone"
                self.set_block(x, 63, z, blk)
                self.clear_air(x, 64, z, x, 73, z)

        # 2) Portada renacentista del n.º 8 Rue des Orfèvres sobre fachada este (X=-698, Z=-583..-575)
        #    Pared caliza continua X=-698, con relieve en X=-699 únicamente en pilastras y entablamento
        self.fill_box(-698, 64, -583, -698, 71, -575, "minecraft:smooth_sandstone")
        # Pilastras laterales de la portada en X=-699 (Z=-582 y Z=-576)
        for pz in (-582, -576):
            self.fill_box(-699, 64, pz, -699, 68, pz, "minecraft:cut_sandstone")
            self.set_block(-699, 64, pz, "minecraft:polished_deepslate")
            self.set_block(-699, 68, pz, "minecraft:chiseled_sandstone")
        # Zócalo y portón de roble con detalles dorados del gremio de orfebres (Z=-580..-578)
        self.fill_box(-698, 64, -581, -698, 67, -577, "minecraft:dark_oak_slab")
        self.set_block(-698, 64, -579, "minecraft:dark_oak_door[facing=west,half=lower]")
        self.set_block(-698, 65, -579, "minecraft:dark_oak_door[facing=west,half=upper]")
        self.fill_box(-698, 66, -580, -698, 66, -578, "minecraft:yellow_stained_glass")
        # Rosetón / escudo dorado de San Eloy
        self.set_block(-698, 67, -579, "minecraft:gold_block")

        # Entablamento ancho de 7 bloques en X=-698 (Z=-582..-576, Y=68..69) + cornisa en X=-699
        self.fill_box(-699, 69, -582, -698, 69, -576, "minecraft:smooth_sandstone")
        self.fill_box(-699, 70, -581, -698, 70, -577, "minecraft:smooth_sandstone_slab")
        self.set_block(-699, 71, -579, "minecraft:gold_block")
        # Dos farolillos de hierro forjado flanqueando el portal en X=-699
        self.set_block(-699, 66, -583, "minecraft:lantern")
        self.set_block(-699, 66, -575, "minecraft:lantern")

        # Cartel monumental enrasado en X=-699.06 mirando al oeste (-X, yaw=90) sobre dintel X=-699, Z=-582..-576
        self.display_entities.append(
            {
                "kind": "monument",
                "wave": self.current_wave,
                "plaque_id": "chapelle_saint_eloi",
                "title": "CHAPELLE SAINT-ÉLOI DES ORFÈVRES",
                "x": -699.06,
                "y": 69.50,
                "z": -578.50,
                "yaw": 90.0,
                "nbt": _flush_wall_plaque_nbt(
                    "8, RUE DES ORFÈVRES · CHAPELLE SAINT-ÉLOI",
                    "Maison et chapelle du corps des Orfèvres (v. 1550)",
                    "CORPS DES ORFÈVRES · 1er ARR.",
                    yaw_deg=90.0,
                    scale=0.50,
                    line_width=195,
                ),
            }
        )

        # 3) 2 farolas Oudry de acera en Rue des Orfèvres
        self.add_oudry_lamp(-700, 64, -584)
        self.add_oudry_lamp(-700, 64, -573)

        # 4) Pelle Starck oficial en (-701, 64, -576) mirando al oeste (-X, yaw=90)
        self.add_pelle(
            -701,
            64,
            -576,
            "CHAPELLE SAINT-ÉLOI DES ORFÈVRES",
            "1er ARR.",
            "8, rue des Orfèvres (v. 1550)",
            90.0,
            "chapelle_saint_eloi",
        )

    # ------------------------------------------------------------------
    # WAVE 3: Placa #8 — Quai des Orfèvres (36, quai des Orfèvres)
    # ------------------------------------------------------------------
    def build_wave3_quai_orfevres(self) -> None:
        self.current_wave = "Wave3_Quai_des_Orfevres"

        # 1) Explanada ceremonial en Z=-53..-44 (X=-734..-714) respetando el ala norte en Z<=-53
        for x in range(-734, -713):
            for z in range(-53, -43):
                if any(self.world.get_block(x, yy, z) not in NON_SOLID_SET for yy in range(66, 75)):
                    continue
                if z <= -50:
                    blk = "minecraft:polished_andesite" if (x + z) % 2 == 0 else "minecraft:cut_sandstone"
                elif z in (-49, -46):
                    blk = "minecraft:andesite"
                else:
                    blk = "minecraft:cobblestone"
                self.set_block(x, 63, z, blk)
                self.clear_air(x, 64, z, x, 73, z)

        # 2) Portada monumental del «36, quai des Orfèvres» adosada en Z=-54..-52 (X=-727..-719)
        #    Sólido respaldo en Z=-52, arco centrado en X=-723, X=-727..-719 ancho 9 bloques (cero overhang)
        self.fill_box(-727, 64, -53, -719, 70, -52, "minecraft:smooth_sandstone")
        # Pilastras almoadilladas y zócalo oscuro
        for px in (-727, -725, -721, -719):
            self.fill_box(px, 64, -52, px, 64, -52, "minecraft:polished_deepslate")
            self.fill_box(px, 65, -52, px, 68, -52, "minecraft:cut_sandstone")
        # Portón policial de doble hoja en el centro X=-723, Z=-52
        self.fill_box(-724, 64, -52, -722, 67, -52, "minecraft:black_concrete")
        self.set_block(-723, 64, -52, "minecraft:dark_oak_door[facing=south,half=lower]")
        self.set_block(-723, 65, -52, "minecraft:dark_oak_door[facing=south,half=upper]")
        self.set_block(-723, 67, -52, "minecraft:sea_lantern")
        # Dintel amplio (X=-727..-719) y frontón clásico en Y=69..71
        self.fill_box(-727, 69, -52, -719, 69, -52, "minecraft:smooth_sandstone")
        self.fill_box(-726, 70, -52, -720, 70, -52, "minecraft:cut_sandstone")
        self.fill_box(-725, 71, -52, -721, 71, -52, "minecraft:deepslate_tiles")
        # Faroles de hierro en las jambas del 36 Quai des Orfèvres (en aire Z=-51, sin invadir el centro)
        self.set_block(-725, 66, -51, "minecraft:lantern")
        self.set_block(-721, 66, -51, "minecraft:lantern")

        # Cartel institucional enrasado en Z=-50.94 mirando al sur (+Z, yaw=0) sobre dintel X=-727..-719, Y=69
        # Nota: respaldo en Z=-52 -> cartel en Z=-51.94 si cara sur del bloque Z=-52 es Z=-51.0!
        # En Minecraft, bloque Z=-52 ocupa [-52.0, -51.0], luego cara sur está en Z=-50.94.
        self.display_entities.append(
            {
                "kind": "monument",
                "wave": self.current_wave,
                "plaque_id": "quai_orfevres",
                "title": "36, QUAI DES ORFÈVRES",
                "x": -722.50,
                "y": 69.50,
                "z": -50.94,
                "yaw": 0.0,
                "nbt": _flush_wall_plaque_nbt(
                    "36, QUAI DES ORFÈVRES",
                    "Police Judiciaire (1875–2017) · Alphonse Bertillon",
                    "PALAIS DE JUSTICE · 1er ARR.",
                    yaw_deg=0.0,
                    scale=0.50,
                    line_width=195,
                ),
            }
        )

        # 3) 3 farolas Oudry + 3 bancos Davioud en la explanada del muelle
        for lx, lz in [(-731, -50), (-716, -50), (-723, -45)]:
            self.add_oudry_lamp(lx, 64, lz)
        self.add_davioud_bench(-731, 64, -47, axis="x", facing="south")
        self.add_davioud_bench(-717, 64, -47, axis="x", facing="south")
        self.add_davioud_bench(-733, 64, -45, axis="z", facing="east")

        # 4) Pelle Starck oficial en (-726, 64, -49) mirando al sur (+Z, yaw=0)
        self.add_pelle(
            -726,
            64,
            -49,
            "QUAI DES ORFÈVRES",
            "1er ARR.",
            "36 Quai des Orfèvres (1580–1875)",
            0.0,
            "quai_orfevres",
        )

    def build_all(self) -> None:
        self.build_wave0_vert_galant_fixes()
        self.build_wave1_place_ecole()
        self.build_wave2_chapelle_saint_eloi()
        self.build_wave3_quai_orfevres()

    # ------------------------------------------------------------------
    # Validación 3D offline: BFS caminable + OverlayWorld + audit_3d
    # ------------------------------------------------------------------
    def _build_overlay(self) -> OverlayWorld:
        ov = OverlayWorld(self.world)
        for (x, y, z), blk in self.voxels.items():
            ov.set_block(x, y, z, base_block_id(blk))
        return ov

    def _is_walkable(self, ov: OverlayWorld, x: int, y: int, z: int) -> bool:
        below = base_block_id(ov.get_block(x, y - 1, z))
        b0 = base_block_id(ov.get_block(x, y, z))
        b1 = base_block_id(ov.get_block(x, y + 1, z))
        return below not in NON_SOLID_SET and b0 in NON_SOLID_SET and b1 in NON_SOLID_SET

    def _bfs_site(
        self,
        ov: OverlayWorld,
        start: tuple[int, int, int],
        targets: dict[str, tuple[int, int, int]],
        bbox: tuple[int, int, int, int, int, int],
    ) -> dict[str, Any]:
        x0, x1, y0, y1, z0, z1 = bbox
        visited: dict[tuple[int, int, int], int] = {}
        if self._is_walkable(ov, *start):
            q: deque[tuple[int, int, int]] = deque([start])
            visited[start] = 0
            while q:
                cx, cy, cz = q.popleft()
                d = visited[(cx, cy, cz)]
                for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    nx, nz = cx + dx, cz + dz
                    if not (x0 <= nx <= x1 and z0 <= nz <= z1):
                        continue
                    for dy in (0, 1, -1):
                        ny = cy + dy
                        if y0 <= ny <= y1 and (nx, ny, nz) not in visited and self._is_walkable(ov, nx, ny, nz):
                            visited[(nx, ny, nz)] = d + 1
                            q.append((nx, ny, nz))
                            break
        out: dict[str, Any] = {}
        for name, tgt in targets.items():
            best = None
            for ox in range(-2, 3):
                for oz in range(-2, 3):
                    for oy in range(-1, 2):
                        cand = (tgt[0] + ox, tgt[1] + oy, tgt[2] + oz)
                        if cand in visited:
                            if best is None or visited[cand] < best:
                                best = visited[cand]
            out[name] = {"ok": best is not None, "pos": tgt, "steps": best}
        return out

    def verify_walkability(self) -> tuple[bool, dict[str, Any]]:
        ov = self._build_overlay()
        sites = {
            "place_ecole": (
                (-1093, 64, -522),
                {"pelle": (-1082, 64, -513), "fontaine": (-1087, 64, -516), "npc_bralle": (-1085, 64, -512)},
                (-1098, -1078, 62, 68, -528, -506),
            ),
            "chapelle_saint_eloi": (
                (-706, 64, -583),
                {"pelle": (-701, 64, -576), "portail": (-700, 64, -579), "npc_lahaye": (-704, 64, -579)},
                (-710, -697, 62, 68, -586, -571),
            ),
            "quai_orfevres": (
                (-731, 64, -48),
                {"pelle": (-726, 64, -49), "portico_36": (-723, 64, -51), "npc_bertillon": (-721, 64, -50)},
                (-736, -712, 62, 68, -54, -42),
            ),
        }
        all_targets: dict[str, Any] = {}
        ok = True
        for sname, (start, tgts, bbox) in sites.items():
            res = self._bfs_site(ov, start, tgts, bbox)
            for k, v in res.items():
                all_targets[f"{sname}.{k}"] = v
                if not v["ok"]:
                    ok = False
        return ok, all_targets

    def verify_3d_signs(self) -> tuple[bool, list[dict[str, Any]]]:
        ov = self._build_overlay()
        issues: list[dict[str, Any]] = []

        # 1) Todos los carteles nuevos emitidos por este builder
        for d in self.display_entities:
            text_plain = f"{d['title']}"
            if d["kind"] == "pelle":
                text_plain = f"1er ARR.\n{d['title']}"
            sim = {
                "id": "minecraft:text_display",
                "Pos": [d["x"], d["y"], d["z"]],
                "Rotation": [d["yaw"], 0.0],
                "text": text_plain,
                "Tags": [f"paris_{d['plaque_id']}_hero"],
                "transformation": {"scale": [d.get("scale", 0.80 if d["kind"] == "pelle" else 0.50)] * 3},
            }
            audit_res = aq.audit_single_text_display_3d(ov, sim)
            flags = audit_res.get("flags", [])
            if flags:
                issues.append({"source": d["wave"], "flags": flags, "pos": sim["Pos"], "text": d["title"]})

        # 2) Carteles existentes en Vert-Galant y alrededores de las 3 plazas
        bboxes = [
            ("vert_galant_fix", -1190, -1075, -224, -212),
            ("place_ecole_near", -1105, -1070, -535, -500),
            ("chapelle_eloi_near", -715, -690, -595, -565),
            ("quai_orfevres_near", -745, -705, -75, -35),
        ]
        for label, x0, x1, z0, z1 in bboxes:
            for ent in self.world.iter_entities_in_bbox(x0, x1, z0, z1):
                if ent.get("id") != "minecraft:text_display":
                    continue
                pos = ent.get("Pos", [0, 0, 0])
                # Saltar la entidad templaria antigua que se reemplaza en Wave0
                if abs(float(pos[0]) + 1078.06) < 0.15 and abs(float(pos[2]) + 216.5) < 0.15:
                    continue
                audit_res = aq.audit_single_text_display_3d(ov, ent)
                flags = audit_res.get("flags", [])
                if flags:
                    issues.append({"source": f"EXISTING:{label}", "flags": flags, "pos": [round(float(v), 2) for v in pos], "text": str(ent.get("text", ""))[:80]})

        return len(issues) == 0, issues

    def render_preview(self) -> Path:
        ov = self._build_overlay()
        panels = [
            ("Wave 1 · Place de l'École & Fontaine de Bralle", -1096, -1078, -526, -508, (-1082, -513)),
            ("Wave 2 · Chapelle Saint-Éloi (8, rue des Orfèvres)", -710, -697, -586, -572, (-701, -576)),
            ("Wave 3 · 36, Quai des Orfèvres", -734, -714, -55, -43, (-726, -49)),
        ]
        cell = 16
        w_img, h_img = 960, 340
        img = Image.new("RGB", (w_img, h_img), (20, 24, 30))
        draw = ImageDraw.Draw(img)

        for idx, (title, x0, x1, z0, z1, pelle_xz) in enumerate(panels):
            ox = 16 + idx * 316
            oy = 36
            draw.text((ox, 12), title, fill=(245, 210, 120))
            for x in range(x0, x1 + 1):
                for z in range(z0, z1 + 1):
                    top_b = "minecraft:air"
                    for y in range(74, 60, -1):
                        b = base_block_id(ov.get_block(x, y, z))
                        if b != "minecraft:air":
                            top_b = b
                            break
                    rgb = BLOCK_RGB.get(top_b, (128, 128, 128))
                    px = ox + (x - x0) * cell
                    pz = oy + (z - z0) * cell
                    if px + cell <= ox + 300 and pz + cell <= h_img - 12:
                        draw.rectangle([px, pz, px + cell - 2, pz + cell - 2], fill=rgb)
            # Marca de Pelle Starck
            ppx = ox + (pelle_xz[0] - x0) * cell + cell // 2
            ppz = oy + (pelle_xz[1] - z0) * cell + cell // 2
            draw.ellipse([ppx - 5, ppz - 5, ppx + 5, ppz + 5], fill=(60, 220, 140), outline=(255, 255, 255))

        img.save(PREVIEW_PNG)
        return PREVIEW_PNG


def _npc_summon_commands() -> list[tuple[str, str]]:
    specs = [
        (
            "place_ecole",
            -1084.50,
            64.00,
            -511.50,
            25.0,
            "Ingénieur François-Jean Bralle",
            "toolsmith",
            "savanna",
        ),
        (
            "chapelle_saint_eloi",
            -703.50,
            64.00,
            -578.50,
            -90.0,
            "Maître Guillaume de la Haye",
            "armorer",
            "plains",
        ),
        (
            "quai_orfevres",
            -720.50,
            64.00,
            -49.50,
            15.0,
            "Alphonse Bertillon",
            "librarian",
            "taiga",
        ),
    ]
    cmds = []
    for pid, x, y, z, yaw, name, prof, vtype in specs:
        custom_name = json.dumps({"text": name, "color": "gold", "bold": True}, ensure_ascii=False)
        nbt = (
            f"{{CustomName:{_snbt_str(custom_name)},CustomNameVisible:1b,"
            f"Silent:1b,Invulnerable:1b,NoAI:1b,PersistenceRequired:1b,"
            f"Rotation:[{yaw:.1f}f,0.0f],"
            f"VillagerData:{{level:5,profession:\"minecraft:{prof}\",type:\"minecraft:{vtype}\"}},"
            f"Tags:[\"paris_npc_id_{pid}\",\"paris_chronicle_npc\"]}}"
        )
        cmds.append((pid, f"execute unless entity @e[tag=paris_npc_id_{pid}] run summon minecraft:villager {x:.2f} {y:.2f} {z:.2f} {nbt}"))
    return cmds


def inject_live(builder: Q1FinaleBuilder, batch_size: int = 12288) -> None:
    health = mc_bridge.request_json("/mcp/health")
    print(f"[Live OK] Minecraft {health.get('mc_version')} | Jugadores: {health.get('players')}")

    wave_regions = [
        ("Wave0_VertGalant_B4_Fixes", "forceload add -1200 -240 -1072 -208"),
        ("Wave1_Place_de_l_Ecole", "forceload add -1104 -544 -1072 -496"),
        ("Wave2_Chapelle_Saint_Eloi", "forceload add -720 -608 -688 -560"),
        ("Wave3_Quai_des_Orfevres", "forceload add -752 -64 -704 -32"),
    ]

    total_sent = 0
    for wname, fcmd in wave_regions:
        mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
        mc_bridge.request_json("/mcp/command", {"command": fcmd})
        time.sleep(0.35)

        wmap = builder.waves.get(wname, {})
        if wmap:
            items = sorted(wmap.items(), key=lambda kv: (kv[0][1], kv[0][0], kv[0][2]))
            payload = [{"x": x, "y": y, "z": z, "block": blk} for (x, y, z), blk in items]
            for i in range(0, len(payload), batch_size):
                mc_bridge.request_json("/mcp/set_blocks", {"blocks": payload[i : i + batch_size]}, timeout=60.0)
            total_sent += len(payload)
            print(f"  [Live] {wname:34s}: {len(payload):,} bloques OK", flush=True)

        # Limpiar carteles previos del mismo punto antes de invocar los nuevos
        if wname == "Wave0_VertGalant_B4_Fixes":
            mc_bridge.request_json(
                "/mcp/command",
                {"command": "execute positioned -1078 58 -217 if entity @e[tag=paris_vert_galant_hero,distance=..3] run kill @e[tag=paris_vert_galant_hero,distance=..3]"},
            )
        else:
            pid = {
                "Wave1_Place_de_l_Ecole": "place_ecole",
                "Wave2_Chapelle_Saint_Eloi": "chapelle_saint_eloi",
                "Wave3_Quai_des_Orfevres": "quai_orfevres",
            }[wname]
            mc_bridge.request_json("/mcp/command", {"command": f"kill @e[tag=paris_{pid}_hero]"})
            for d in builder.display_entities:
                if d["wave"] == wname and d["kind"] == "pelle":
                    rx, ry, rz = d["replaces_pos"]
                    mc_bridge.request_json(
                        "/mcp/command",
                        {"command": f"execute positioned {rx} {ry} {rz} if entity @e[tag=paris_history_plaque,distance=..5] run kill @e[tag=paris_history_plaque,distance=..5]"},
                    )

        for d in builder.display_entities:
            if d["wave"] != wname:
                continue
            res = mc_bridge.request_json(
                "/mcp/command",
                {"command": f"summon minecraft:text_display {d['x']:.2f} {d['y']:.2f} {d['z']:.2f} {d['nbt']}"},
            )
            if not res.get("ok"):
                raise RuntimeError(f"Error al crear cartel {d['title']}: {res}")
            # Etiquetar entidades nuevas para futuras limpiezas limpias
            tag = "paris_vert_galant_hero" if wname == "Wave0_VertGalant_B4_Fixes" else f"paris_{d['plaque_id']}_hero"
            mc_bridge.request_json(
                "/mcp/command",
                {"command": f"execute positioned {d['x']:.2f} {d['y']:.2f} {d['z']:.2f} run tag @e[type=minecraft:text_display,distance=..0.5] add {tag}"},
            )

    for pid, cmd in _npc_summon_commands():
        # Asegurar el chunk cargado para cada NPC
        mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
        if pid == "place_ecole":
            mc_bridge.request_json("/mcp/command", {"command": "forceload add -1104 -528 -1072 -496"})
        elif pid == "chapelle_saint_eloi":
            mc_bridge.request_json("/mcp/command", {"command": "forceload add -720 -592 -688 -560"})
        else:
            mc_bridge.request_json("/mcp/command", {"command": "forceload add -736 -64 -704 -32"})
        time.sleep(0.25)
        res_npc = mc_bridge.request_json("/mcp/command", {"command": cmd})
        print(f"  [Live] Guía NPC ({pid}): ok={res_npc.get('ok')}", flush=True)

    mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
    save_res = mc_bridge.request_json("/mcp/save", {})
    if not save_res.get("saved"):
        raise RuntimeError(f"Error en /mcp/save: {save_res}")
    print(f"=== FINALE Q1 EN VIVO ({total_sent:,} bloques + /mcp/save OK) ===")


def main() -> None:
    ap = argparse.ArgumentParser(description="Cierre Q1: B.4 fixes Vert-Galant + Placas #6, #7 y #8")
    grp = ap.add_mutually_exclusive_group()
    grp.add_argument("--dry-run", action="store_true", help="Valida BFS 3D, auditoría 3D y genera preview PNG.")
    grp.add_argument("--live", action="store_true", help="Inyecta en Minecraft en olas seguras y guarda con /mcp/save.")
    args = ap.parse_args()

    world = aq.AnvilWorld(aq.DEFAULT_OVERWORLD_DIR)
    builder = Q1FinaleBuilder(world)
    builder.build_all()
    bfs_ok, bfs_targets = builder.verify_walkability()
    signs_ok, sign_issues = builder.verify_3d_signs()
    preview = builder.render_preview()

    print("=" * 84)
    print(
        f"FINALE Q1 VALIDACIÓN | Vóxeles: {len(builder.voxels):,} | "
        f"Carteles nuevos: {len(builder.display_entities)} | Defectos 3D simulados: {len(sign_issues)}"
    )
    print(f"Preview PNG: {preview}")
    for k, info in bfs_targets.items():
        print(f"  BFS {k:34s}: {'OK' if info['ok'] else 'FAIL'} | pos={info['pos']} | pasos={info['steps']}")
    if sign_issues:
        for iss in sign_issues:
            print(f"  [SIGN 3D ISSUE - {iss['source']}] {iss['flags']} {iss['pos']} -> {iss['text']}")
    print("=" * 84)

    if not bfs_ok:
        raise SystemExit("Fallo de conectividad peatonal BFS 3D en las plazas de cierre de Q1.")
    if not signs_ok:
        raise SystemExit(f"Fallo de auditoría 3D: {len(sign_issues)} defectos simulados.")

    if not args.live:
        print("[Dry-Run OK] CERO bloques modificados en Minecraft. BFS y Auditoría 3D al 100%.")
        return
    inject_live(builder)


if __name__ == "__main__":
    main()
