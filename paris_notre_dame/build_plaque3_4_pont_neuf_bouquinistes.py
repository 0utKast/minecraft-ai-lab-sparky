#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
París Monumental (Escala 1.5:1) — Fase B Placas #3 y #4:
  · Placa #7 Q1: «Les bouquinistes de la Seine» (Quai du Louvre, 3 concesiones = 12 cajas «vert wagon»)
  · Placa #2 Q1: «Le Pont-Neuf» (Tramo Norte Grand Bras: 12 bastiones demi-lunes con bancos curvos,
                 candelabros de 5 brazos, dovelas reforzadas y friso de los 381 mascarones)

Incluye validación estricta en `--dry-run`:
  - BFS peatonal 3D continuo desde Quai du Louvre -> Henriette Moreau -> Cajas -> Pelle Pont-Neuf -> Maître Guillaume Marchant -> Demi-lune.
  - Simulación `OverlayWorld` + `audit_single_text_display_3d` verificando 0 defectos 3D en las 4 caras nuevas y en todo cartel cercano (radio 65 bloques).
  - Generación de `plaque3_4_pont_neuf_elevations.png` y `plaque3_4_pont_neuf_iso_3d.png`.

Uso:
  python paris_notre_dame/build_plaque3_4_pont_neuf_bouquinistes.py --dry-run
  python paris_notre_dame/build_plaque3_4_pont_neuf_bouquinistes.py --live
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
from PIL import Image, ImageDraw, ImageFont

REPO_ROOT = Path(__file__).resolve().parent.parent
PARIS_DIR = Path(__file__).resolve().parent
CHRONICLE_FILE = PARIS_DIR / "chronicles" / "placas_historia.json"
ELEVATIONS_PNG = PARIS_DIR / "plaque3_4_pont_neuf_elevations.png"
ISO_3D_PNG = PARIS_DIR / "plaque3_4_pont_neuf_iso_3d.png"

sys.path.insert(0, str(REPO_ROOT / "minecraft_mcp"))
sys.path.insert(0, str(PARIS_DIR))

import audit_quartier as aq  # noqa: E402
import mc_bridge  # noqa: E402
from build_chatelet_hero_upgrade import BLOCK_RGB as _HERO_RGB, NON_SOLID_SET, VALID_BASE_BLOCKS, base_block_id  # noqa: E402
from build_history_plaque_scenes import STARCK_BG, _snbt_str, add_pelle_blocks, build_pelle_starck_nbt  # noqa: E402
from build_phase7b_pont_neuf_dauphine import (  # noqa: E402
    WEST_RIVE_DROITE_BANK,
    interp_z,
    pont_neuf_cx,
    pont_neuf_deck_y,
    pont_neuf_half_w,
)
from fix_paris_street_signs import OverlayWorld  # noqa: E402
from paris_coords import Y_PARVIS_TOP, Y_SEINE_BED, Y_SEINE_WATER  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

NORTH_ARCHES = [(-452 + i * 29, -452 + i * 29 + 24) for i in range(7)]
GRAND_BRAS_PIER_ZS = [za1 + 2.5 for (_, za1) in NORTH_ARCHES[:-1]]  # 6 pilas -> 12 demi-lunes

VALID_BLOCKS = VALID_BASE_BLOCKS | {
    "minecraft:green_terracotta",
    "minecraft:green_concrete",
    "minecraft:dark_prismarine_slab",
    "minecraft:bookshelf",
    "minecraft:chiseled_bookshelf",
    "minecraft:warped_trapdoor",
    "minecraft:spruce_trapdoor",
    "minecraft:lectern",
    "minecraft:dark_oak_stairs",
    "minecraft:polished_deepslate",
    "minecraft:smooth_sandstone_stairs",
    "minecraft:smooth_sandstone_slab",
    "minecraft:sandstone_stairs",
    "minecraft:gray_concrete",
    "minecraft:sea_lantern",
    "minecraft:lantern",
}

BLOCK_RGB = {
    **_HERO_RGB,
    "minecraft:green_terracotta": (46, 98, 64),
    "minecraft:green_concrete": (58, 122, 74),
    "minecraft:dark_prismarine_slab": (42, 92, 82),
    "minecraft:bookshelf": (132, 96, 56),
    "minecraft:chiseled_bookshelf": (146, 108, 66),
    "minecraft:warped_trapdoor": (48, 126, 118),
    "minecraft:spruce_trapdoor": (110, 76, 46),
    "minecraft:lectern": (160, 122, 72),
    "minecraft:dark_oak_stairs": (74, 48, 30),
    "minecraft:polished_deepslate": (68, 72, 82),
    "minecraft:smooth_sandstone_stairs": (222, 206, 158),
    "minecraft:smooth_sandstone_slab": (222, 206, 158),
    "minecraft:sandstone_stairs": (212, 194, 146),
    "minecraft:gray_concrete": (90, 95, 104),
    "minecraft:sea_lantern": (210, 242, 238),
    "minecraft:lantern": (255, 205, 110),
}


class Plaque34PontNeufBouquinistesBuilder:
    def __init__(self, world: aq.AnvilWorld) -> None:
        self.world = world
        self.voxels: dict[tuple[int, int, int], str] = {}
        self.waves: dict[str, dict[tuple[int, int, int], str]] = {}
        self.display_entities: list[dict[str, Any]] = []

    def set_block(self, wave: str, x: int, y: int, z: int, block: str) -> None:
        base = base_block_id(block)
        if base not in VALID_BLOCKS and block != "minecraft:air":
            raise ValueError(f"Bloque inválido: {block}")
        pos = (int(x), int(y), int(z))
        for wn, wmap in self.waves.items():
            if wn != wave and pos in wmap:
                del wmap[pos]
        self.waves.setdefault(wave, {})[pos] = block
        self.voxels[pos] = block

    def get_sim_block(self, x: int, y: int, z: int) -> str:
        blk = self.voxels.get((x, y, z))
        if blk is not None:
            return base_block_id(blk)
        return self.world.get_block(x, y, z)

    def _parapet_z(self, x: int) -> int:
        return int(round(interp_z(x, WEST_RIVE_DROITE_BANK)))

    def _add_oudry_lamp(self, wave: str, x: int, z: int, y_base: int = 64) -> None:
        # Verificar que no haya ningún cartel existente o poste en radio 3
        for dx in range(-2, 3):
            for dz in range(-2, 3):
                for y in range(y_base, y_base + 5):
                    if self.get_sim_block(x + dx, y, z + dz) not in {"minecraft:air", "minecraft:cave_air", "minecraft:light"}:
                        return
        self.set_block(wave, x, y_base, z, "minecraft:polished_deepslate")
        self.set_block(wave, x, y_base + 1, z, "minecraft:deepslate_brick_wall")
        self.set_block(wave, x, y_base + 2, z, "minecraft:iron_bars")
        self.set_block(wave, x, y_base + 3, z, "minecraft:iron_bars")
        self.set_block(wave, x, y_base + 4, z, "minecraft:sea_lantern")
        self.set_block(wave, x, y_base + 5, z, "minecraft:stone_brick_slab[type=bottom]")

    def _add_davioud_bench(self, wave: str, x0: int, z: int, facing: str = "north", y_base: int = 64) -> None:
        # 3 bloques de asiento + reposabrazos
        for dx in range(3):
            self.set_block(wave, x0 + dx, y_base, z, f"minecraft:dark_oak_stairs[facing={facing}]")
        self.set_block(wave, x0 - 1, y_base, z, "minecraft:warped_trapdoor[facing=west,open=true]")
        self.set_block(wave, x0 + 3, y_base, z, "minecraft:warped_trapdoor[facing=east,open=true]")

    def build_wave1_bouquinistes_quai_du_louvre(self) -> None:
        w = "Wave1_Bouquinistes_Quai_du_Louvre"

        # 1. Pavimento noble de piedra a lo largo del paseo peatonal frente al Sena (-1072..-1000)
        for x in range(-1072, -999):
            zb = self._parapet_z(x)
            for dz in range(1, 7):
                zz = zb - dz
                # Respetar Pelle Starck o muros existentes arriba
                if dz in (1, 2):
                    blk = "minecraft:smooth_sandstone"
                elif dz in (3, 4):
                    blk = "minecraft:end_stone_bricks" if (x + zz) % 2 == 0 else "minecraft:smooth_sandstone"
                else:
                    blk = "minecraft:polished_andesite" if x % 4 == 0 else "minecraft:smooth_sandstone"
                self.set_block(w, x, Y_PARVIS_TOP, zz, blk)

        # 2. Tres concesiones oficiales × 4 cajas «vert wagon» = 12 cajas siguiendo la curva real del pretil
        # Concesión 1 (Oeste, dejando paso libre alrededor de la placa QUAI DU LOUVRE en X=-1060)
        # Concesión 2 (Central, -1048..-1034)
        # Concesión 3 (Este, junto a Henriette Moreau y Pelle Bouquinistes, -1028..-1013)
        stall_starts = (
            -1069, -1065, -1054, -1050,  # Concesión 1 (4 cajas; hueco libre -1062..-1056 para señal Quai du Louvre)
            -1046, -1042, -1038, -1034,  # Concesión 2 (4 cajas)
            -1028, -1024, -1019, -1015,  # Concesión 3 (4 cajas)
        )
        for idx, sx0 in enumerate(stall_starts):
            for dx in range(3):
                bx = sx0 + dx
                zb = self._parapet_z(bx)
                # Pretil reforzado bajo la caja
                self.set_block(w, bx, Y_PARVIS_TOP, zb, "minecraft:stone_bricks")
                # Caja trasera en verde vagón sobre el pretil
                self.set_block(w, bx, 64, zb, "minecraft:green_terracotta")
                self.set_block(w, bx, 65, zb, "minecraft:green_concrete")
                self.set_block(w, bx, 66, zb, "minecraft:dark_prismarine_slab[type=bottom]")
                # Escaparate abierto hacia el paseo norte (zb - 1)
                self.set_block(w, bx, 64, zb - 1, "minecraft:green_terracotta")
                if dx == 0:
                    self.set_block(w, bx, 65, zb - 1, "minecraft:chiseled_bookshelf[facing=north]")
                elif dx == 1:
                    if idx % 3 == 1:
                        # Caja con atril de grabados, postales y mapas antiguos
                        self.set_block(w, bx, 65, zb - 1, "minecraft:lectern[facing=north]")
                    else:
                        self.set_block(w, bx, 65, zb - 1, "minecraft:bookshelf")
                else:
                    self.set_block(w, bx, 65, zb - 1, "minecraft:chiseled_bookshelf[facing=north]")
                self.set_block(w, bx, 66, zb - 1, "minecraft:warped_trapdoor[facing=north,half=top,open=false]")
            # Tope lateral de madera oscura
            zb_side = self._parapet_z(sx0 - 1)
            self.set_block(w, sx0 - 1, 65, zb_side, "minecraft:spruce_trapdoor[facing=west,open=true]")
            # Farolillo cálido sobre la caja central de cada concesión
            if idx in (1, 5, 10):
                self.set_block(w, sx0 + 1, 66, self._parapet_z(sx0 + 1), "minecraft:lantern")

        # 3. Bancos Davioud, taburete de la librera y farolas clásicas en acera despejada
        self._add_davioud_bench(w, -1063, self._parapet_z(-1062) - 4, facing="south")
        self._add_davioud_bench(w, -1033, self._parapet_z(-1032) - 4, facing="south")
        self._add_davioud_bench(w, -1023, self._parapet_z(-1022) - 4, facing="south")
        # Taburete de madera junto a Henriette Moreau (-1021.5, 64, -463.5)
        self.set_block(w, -1022, 64, -462, "minecraft:spruce_trapdoor[facing=north,half=bottom,open=false]")
        self._add_oudry_lamp(w, -1052, -463)
        self._add_oudry_lamp(w, -1031, -464)

        # 4. Renovar Pelle Starck oficial «Les bouquinistes de la Seine» en (-1016, 64, -462)
        px, py, pz = -1016, 64, -462
        add_pelle_blocks(self.waves.setdefault(w, {}), px, py, pz)
        # Sincronizar self.voxels
        for pos, blk in self.waves[w].items():
            self.voxels[pos] = blk
        self._register_pelle_displays(
            px, py, pz,
            title="LES BOUQUINISTES DE LA SEINE",
            arr="1er ARR.",
            subtitle="Quai du Louvre · Vert wagon · UNESCO",
            tag="paris_history_plaque",
        )

    def _register_pelle_displays(
        self, px: int, py: int, pz: int, title: str, arr: str, subtitle: str, tag: str
    ) -> None:
        for facing, vz, yaw in (("north", -1, 180), ("south", 1, 0)):
            sx = px + 0.5
            sz = pz + 0.5 + vz * 0.56
            sy = py + 3.45
            nbt = build_pelle_starck_nbt(title, arr, subtitle, yaw)
            if tag != "paris_history_plaque":
                nbt = nbt.replace('Tags:["paris_history_plaque"]', f'Tags:["{tag}"]')
            self.display_entities.append(
                {
                    "tag": tag,
                    "facing": facing,
                    "x": sx,
                    "y": sy,
                    "z": sz,
                    "yaw": yaw,
                    "title": title,
                    "arr": arr,
                    "subtitle": subtitle,
                    "nbt": nbt,
                }
            )

    def build_wave2_pont_neuf_architecture_hero(self) -> None:
        w = "Wave2_Pont_Neuf_Architecture_Hero"

        # 1. Limpiar farolas genéricas del tramo Grand Bras (z % 14 == 0) respetando postes de carteles (dark_prismarine)
        for z in range(-456, -244):
            cx = pont_neuf_cx(z)
            hw = pont_neuf_half_w(z)
            deck_y = pont_neuf_deck_y(z)
            for side in (-1, 1):
                edge_x = int(round(cx + side * (hw - 0.8)))
                for dx in range(-2, 3):
                    xx = edge_x + dx
                    if self.world.get_block(xx, deck_y + 4, z) == "minecraft:dark_prismarine":
                        continue
                    for yy in range(deck_y + 2, deck_y + 7):
                        b = self.world.get_block(xx, yy, z)
                        if b in {"minecraft:deepslate_brick_wall", "minecraft:iron_bars", "minecraft:sea_lantern"}:
                            self.set_block(w, xx, yy, z, "minecraft:air")

        # 2. Reforzar tablero, aceras elevadas históricas (trottoirs), parapeto y friso de los 381 mascarones (Grand Bras Z=-460..-245)
        for z in range(-460, -244):
            cx = pont_neuf_cx(z)
            hw = pont_neuf_half_w(z)
            deck_y = pont_neuf_deck_y(z)

            # Detectar si está bajo arco o sobre pila
            in_arch = None
            for za0, za1 in NORTH_ARCHES:
                if za0 <= z <= za1:
                    zm = 0.5 * (za0 + za1)
                    hr = 0.5 * (za1 - za0)
                    u = (z - zm) / hr
                    in_arch = int(round(53.0 + 9.5 * math.sqrt(max(0.0, 1.0 - u * u))))
                    break

            for x in range(int(math.floor(cx - hw - 1)), int(math.ceil(cx + hw + 2))):
                dx = x - cx
                abs_dx = abs(dx)
                if abs_dx > hw:
                    continue

                is_edge = abs_dx >= hw - 1.2
                is_sidewalk = abs_dx >= hw - 4.8

                # Aceras elevadas reales (+0 sobre deck_y con bordillo polished_andesite y losas smooth_sandstone)
                if is_edge:
                    self.set_block(w, x, deck_y, z, "minecraft:smooth_sandstone")
                    self.set_block(w, x, deck_y + 1, z, "minecraft:smooth_sandstone" if z % 8 == 0 else "minecraft:sandstone_wall")
                    # Cornisa saliente + friso de mascarones esculpidos cada 3 bloques
                    out_x = x + (1 if dx > 0 else -1)
                    if z % 3 == 0:
                        self.set_block(w, out_x, deck_y - 1, z, "minecraft:chiseled_sandstone")
                        stair_dir = "west" if dx > 0 else "east"
                        self.set_block(w, out_x, deck_y - 2, z, f"minecraft:sandstone_stairs[facing={stair_dir},half=top]")
                    else:
                        self.set_block(w, out_x, deck_y - 1, z, "minecraft:smooth_sandstone")
                    # Dovelas visibles en arco exterior
                    if in_arch is not None and Y_SEINE_WATER < in_arch <= deck_y - 2:
                        self.set_block(w, out_x, in_arch, z, "minecraft:smooth_sandstone")
                elif is_sidewalk:
                    if abs(abs_dx - (hw - 4.5)) <= 0.7:
                        self.set_block(w, x, deck_y, z, "minecraft:polished_andesite")
                    else:
                        self.set_block(w, x, deck_y, z, "minecraft:smooth_sandstone" if (x + z) % 3 else "minecraft:end_stone_bricks")
                else:
                    self.set_block(w, x, deck_y, z, "minecraft:andesite" if (x + z) % 2 else "minecraft:cobblestone")

        # 3. 12 bastiones semicirculares (demi-lunes) sobre las 6 pilas del Grand Bras:
        #    Bancos curvos de piedra, parapeto moldeado, mascarones exteriores y candelabro real de 5 brazos
        for pz in GRAND_BRAS_PIER_ZS:
            pz_i = int(round(pz))
            cx = pont_neuf_cx(pz)
            hw = pont_neuf_half_w(pz)
            deck_y = pont_neuf_deck_y(pz)
            for side in (-1, 1):
                bx_edge = cx + side * hw
                center_b_x = int(round(bx_edge))
                for dx in range(-6, 7):
                    for dz in range(-5, 6):
                        xx, zz = center_b_x + dx, pz_i + dz
                        dist = math.hypot(xx - bx_edge, zz - pz)
                        if side * (xx - bx_edge) < -0.5 or dist > 4.6:
                            continue
                        # Cuerpo de piedra maciza hasta el lecho del Sena
                        for y in range(Y_SEINE_BED, deck_y + 1):
                            if y == deck_y:
                                self.set_block(w, xx, y, zz, "minecraft:smooth_sandstone")
                            elif y == deck_y - 1:
                                self.set_block(w, xx, y, zz, "minecraft:chiseled_sandstone" if dist >= 3.2 else "minecraft:cut_sandstone")
                            elif y >= 59:
                                self.set_block(w, xx, y, zz, "minecraft:cut_sandstone")
                            else:
                                self.set_block(w, xx, y, zz, "minecraft:stone_bricks")
                        # Limpiar aire sobre el suelo interior de la demi-lune
                        for y in range(deck_y + 1, deck_y + 7):
                            self.set_block(w, xx, y, zz, "minecraft:air")

                        # Borde curvo con parapeto + banco semicircular interior mirando hacia el paseo
                        if dist >= 3.35:
                            self.set_block(w, xx, deck_y + 1, zz, "minecraft:smooth_sandstone" if (abs(dz) <= 1 and dist >= 3.8) else "minecraft:sandstone_wall")
                            if abs(dz) <= 1 and dist >= 3.8:
                                self.set_block(w, xx, deck_y + 2, zz, "minecraft:smooth_sandstone_slab[type=bottom]")
                        elif 2.15 <= dist < 3.35:
                            # Banco de piedra curvo mirando al centro del puente
                            bench_dir = "east" if side < 0 else "west"
                            if abs(dz) > 2.2:
                                bench_dir = "north" if dz > 0 else "south"
                            self.set_block(w, xx, deck_y + 1, zz, f"minecraft:smooth_sandstone_stairs[facing={bench_dir}]")

                # Icónico candelabro de 5 brazos del Pont-Neuf en el vértice exterior de cada demi-lune
                lx = int(round(bx_edge + side * 3.8))
                lz = pz_i
                self.set_block(w, lx, deck_y + 1, lz, "minecraft:polished_deepslate")
                self.set_block(w, lx, deck_y + 2, lz, "minecraft:deepslate_brick_wall")
                self.set_block(w, lx, deck_y + 3, lz, "minecraft:iron_bars")
                self.set_block(w, lx, deck_y + 4, lz, "minecraft:iron_bars")
                self.set_block(w, lx, deck_y + 5, lz, "minecraft:sea_lantern")
                self.set_block(w, lx, deck_y + 6, lz, "minecraft:stone_brick_slab[type=bottom]")
                # Brazos laterales transversales (eje N-S paralelo al puente) con globos cálidos
                self.set_block(w, lx, deck_y + 4, lz - 1, "minecraft:iron_bars")
                self.set_block(w, lx, deck_y + 4, lz + 1, "minecraft:iron_bars")
                self.set_block(w, lx, deck_y + 5, lz - 1, "minecraft:lantern")
                self.set_block(w, lx, deck_y + 5, lz + 1, "minecraft:lantern")

        # 4. Encuentro norte Pont-Neuf / Quai du Louvre: pavimento continuo y bolardos peatonales (sin tapar circulación)
        for x in range(-1012, -974):
            for z in range(-470, -458):
                # Respetar Pelle Bouquinistes (-1016, -462) y postes existentes
                cur64 = self.get_sim_block(x, 64, z)
                if cur64 != "minecraft:air" and cur64 != "minecraft:sandstone_wall":
                    continue
                if z == -460 and -1012 <= x <= -1000:
                    # Eliminar antiguo tramo de pretil que invadía la esquina de acceso peatonal hacia Pont-Neuf
                    self.set_block(w, x, 64, z, "minecraft:air")
                if -1007 <= x <= -999 and -468 <= z <= -460:
                    self.set_block(w, x, Y_PARVIS_TOP, z, "minecraft:smooth_sandstone" if (x + z) % 2 else "minecraft:end_stone_bricks")

        # Bolardos históricos en la embocadura del paseo
        for bx in (-1008, -1002):
            self.set_block(w, bx, 64, -459, "minecraft:deepslate_brick_wall")

        # 5. Nueva Pelle Starck oficial «Le Pont-Neuf» en (-1005, 64, -463)
        px, py, pz = -1005, 64, -463
        add_pelle_blocks(self.waves.setdefault(w, {}), px, py, pz)
        for pos, blk in self.waves[w].items():
            self.voxels[pos] = blk
        self._register_pelle_displays(
            px, py, pz,
            title="LE PONT-NEUF",
            arr="1er ARR.",
            subtitle="1578–1607 · Henri IV · 12 arches",
            tag="paris_pont_neuf_hero",
        )

    def build_all(self) -> None:
        self.build_wave1_bouquinistes_quai_du_louvre()
        self.build_wave2_pont_neuf_architecture_hero()

    def verify_walkability(self) -> tuple[bool, dict[str, Any]]:
        start = (-1040, 64, -466)
        targets = {
            "Bouquinistes_Henriette_NPC": (-1021, 64, -463),
            "Bouquinistes_Pelle_Starck": (-1016, 64, -461),
            "Pont_Neuf_Pelle_Starck": (-1005, 64, -464),
            "Pont_Neuf_Guillaume_NPC": (-1002, 64, -466),
            "Pont_Neuf_Demi_Lune_N1": (-984, 65, -425),
        }

        def walkable(x: int, y: int, z: int) -> bool:
            g = self.get_sim_block(x, y - 1, z)
            if g in NON_SOLID_SET or g == "minecraft:water":
                return False
            h1 = self.get_sim_block(x, y, z)
            h2 = self.get_sim_block(x, y + 1, z)
            return h1 in NON_SOLID_SET and h2 in NON_SOLID_SET

        visited = {start}
        q = deque([(start, 0)])
        found: dict[str, int] = {}
        while q and len(found) < len(targets):
            (x, y, z), dist = q.popleft()
            for nm, (tx, ty, tz) in targets.items():
                if nm not in found and abs(x - tx) <= 2 and abs(y - ty) <= 1 and abs(z - tz) <= 2:
                    found[nm] = dist
            for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, nz = x + dx, z + dz
                if not (-1075 <= nx <= -965 and -478 <= nz <= -415):
                    continue
                for ny in (y, y + 1, y - 1):
                    if walkable(nx, ny, nz) and (nx, ny, nz) not in visited:
                        visited.add((nx, ny, nz))
                        q.append(((nx, ny, nz), dist + 1))
                        break

        return len(found) == len(targets), {
            "visited": len(visited),
            "targets": {k: {"pos": v, "ok": k in found, "steps": found.get(k)} for k, v in targets.items()},
        }

    def verify_3d_signs(self) -> tuple[bool, list[dict[str, Any]]]:
        ov = OverlayWorld(self.world)
        for (x, y, z), blk in self.voxels.items():
            ov.set_block(x, y, z, base_block_id(blk))

        issues: list[dict[str, Any]] = []
        # 1. Auditar las 4 caras nuevas (2 de Bouquinistes + 2 de Pont-Neuf)
        for d in self.display_entities:
            sim_ent = {
                "id": "minecraft:text_display",
                "Pos": [d["x"], d["y"], d["z"]],
                "Rotation": [float(d["yaw"]), 0.0],
                "Tags": [d["tag"]],
                "billboard": "fixed",
                "transformation": {"scale": [0.85, 0.85, 0.85]},
                "text": f"HISTOIRE DE PARIS · {d['arr']}\n{d['title']}\n{d['subtitle']}",
            }
            res = aq.audit_single_text_display_3d(ov, sim_ent)
            if res["flags"]:
                res["source"] = "NEW_PELLE"
                issues.append(res)

        # 2. Auditar todos los carteles existentes cercanos (radio alrededor de -1025, -360)
        for e in self.world.iter_entities_in_bbox(-1085, -960, -510, -230):
            if e.get("id") != "minecraft:text_display":
                continue
            tags = [str(t) for t in (e.get("Tags") or [])]
            if "paris_history_plaque" in tags and abs(float(e["Pos"][0]) + 1015.5) < 2.0:
                continue  # Reemplazada por la nueva Pelle Bouquinistes
            res = aq.audit_single_text_display_3d(ov, e)
            if res["flags"]:
                res["source"] = "EXISTING_NEARBY"
                issues.append(res)

        return len(issues) == 0, issues

    def render_elevations(self, bfs: dict[str, Any]) -> Path:
        img = Image.new("RGB", (1840, 1080), (14, 18, 26))
        draw = ImageDraw.Draw(img)
        try:
            f_title = ImageFont.truetype(r"C:\Windows\Fonts\segoeuib.ttf", 22)
            f_sub = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 15)
        except Exception:
            f_title = f_sub = ImageFont.load_default()

        # Panel 1: Planta aérea Quai du Louvre (Bouquinistes) + Pont-Neuf Grand Bras (-1075..-965, -475..-240)
        ax0, ax1, az0, az1 = -1075, -965, -475, -240
        aw, ah = ax1 - ax0 + 1, az1 - az0 + 1
        top = np.full((ah, aw, 3), (34, 62, 104), dtype=np.uint8)
        for x in range(ax0, ax1 + 1):
            for z in range(az0, az1 + 1):
                for y in range(74, 48, -1):
                    b = self.get_sim_block(x, y, z)
                    if b == "minecraft:air":
                        continue
                    c = BLOCK_RGB.get(b, (185, 185, 185))
                    shade = min(1.18, 0.80 + max(0, y - 62) * 0.015)
                    top[z - az0, x - ax0] = tuple(min(255, int(v * shade)) for v in c)
                    break
        sc_a = 3.9
        top_im = Image.fromarray(top).resize((int(aw * sc_a), int(ah * sc_a)), Image.Resampling.NEAREST)
        img.paste(top_im, (36, 92))
        draw.rectangle([34, 90, 36 + top_im.width + 2, 92 + top_im.height + 2], outline=(98, 220, 255), width=2)
        draw.text((36, 68), "Planta: Quai du Louvre y Pont-Neuf (12 demi-lunes)", fill=(135, 220, 250), font=f_sub)

        # Panel 2: Alzado lateral Oeste del Pont-Neuf Grand Bras (-462..-245, Y=50..72) mostrando arcos, mascarones y candelabros
        pz0, pz1, py0, py1 = -462, -245, 50, 72
        pr_arr = np.full((py1 - py0 + 1, pz1 - pz0 + 1, 3), (20, 30, 44), dtype=np.uint8)
        for z in range(pz0, pz1 + 1):
            for y in range(py0, py1 + 1):
                for x in range(-1025, -965):
                    b = self.get_sim_block(x, y, z)
                    if b != "minecraft:air":
                        col = BLOCK_RGB.get(b, (215, 200, 155))
                        pr_arr[py1 - y, z - pz0] = col
                        break
        pr_im = Image.fromarray(pr_arr).resize(((pz1 - pz0 + 1) * 5, (py1 - py0 + 1) * 14), Image.Resampling.NEAREST)
        px2 = 36 + top_im.width + 36
        img.paste(pr_im, (px2, 92))
        draw.rectangle([px2 - 2, 90, px2 + pr_im.width + 2, 92 + pr_im.height + 2], outline=(245, 200, 92), width=2)
        draw.text((px2, 68), "Alzado Oeste Pont-Neuf Grand Bras: 7 arcos · mascarones · demi-lunes · candelabros 5 brazos", fill=(248, 224, 150), font=f_sub)

        # Panel 3: Alzado Quai du Louvre Bouquinistes (-1072..-1000, Y=52..72) desde el río mirando al Norte
        qx0, qx1, qy0, qy1 = -1072, -1000, 52, 72
        q_arr = np.full((qy1 - qy0 + 1, qx1 - qx0 + 1, 3), (20, 30, 44), dtype=np.uint8)
        for x in range(qx0, qx1 + 1):
            for y in range(qy0, qy1 + 1):
                for z in range(-450, -472, -1):
                    b = self.get_sim_block(x, y, z)
                    if b != "minecraft:air":
                        q_arr[qy1 - y, x - qx0] = BLOCK_RGB.get(b, (200, 195, 170))
                        break
        q_im = Image.fromarray(q_arr).resize(((qx1 - qx0 + 1) * 14, (qy1 - qy0 + 1) * 15), Image.Resampling.NEAREST)
        img.paste(q_im, (px2, 460))
        draw.rectangle([px2 - 2, 458, px2 + q_im.width + 2, 460 + q_im.height + 2], outline=(108, 232, 160), width=2)
        draw.text((px2, 436), "Alzado Sur desde el Sena: 3 concesiones (12 cajas vert wagon) · Pelles Starck · esquina Pont-Neuf", fill=(140, 240, 180), font=f_sub)

        ok_cnt = sum(1 for v in bfs["targets"].values() if v["ok"])
        draw.text((36, 16), "PLACAS #3 y #4 — LES BOUQUINISTES DE LA SEINE & LE PONT-NEUF (SAINT-GERMAIN-L'AUXERROIS)", fill=(248, 232, 182), font=f_title)
        draw.text(
            (36, 44),
            f"Vóxeles nuevos/mejorados: {len(self.voxels):,} | Carteles Pelle: {len(self.display_entities)} | BFS Peatonal: {ok_cnt}/{len(bfs['targets'])} | Guías: Henriette Moreau & Maître Guillaume Marchant",
            fill=(155, 228, 192),
            font=f_sub,
        )
        img.save(ELEVATIONS_PNG, format="PNG")
        return ELEVATIONS_PNG

    def render_isometric_3d(self) -> Path:
        w_img, h_img = 1800, 1120
        canvas = np.full((h_img, w_img, 3), (15, 21, 30), dtype=np.uint8)
        zbuf = np.full((h_img, w_img), -1e9, dtype=np.float32)

        sx0, sx1, sz0, sz1 = -1074, -966, -472, -252
        pts: list[tuple[int, int, int, tuple[int, int, int]]] = []
        for (x, y, z), blk in self.voxels.items():
            b = base_block_id(blk)
            if b == "minecraft:air" or not (sx0 <= x <= sx1 and sz0 <= z <= sz1):
                continue
            pts.append((x, y, z, BLOCK_RGB.get(b, (205, 195, 160))))
        # Añadir contexto de agua/pavimento de la zona para encuadre nítido
        for x in range(sx0, sx1 + 1, 2):
            for z in range(sz0, sz1 + 1, 2):
                if (x, 52, z) not in self.voxels and self.world.get_block(x, 52, z) == "minecraft:water":
                    pts.append((x, 52, z, (44, 106, 180)))

        cx, cz = -1012.0, -395.0
        ox, oy = 900, 620
        for x, y, z, (r, g, b) in pts:
            rx = x - cx
            rz = z - cz
            ry = y - 62.0
            sx = int(round(ox + (rx + rz * 0.72) * 3.8))
            sy = int(round(oy + (-rx * 0.42 + rz * 0.44) * 2.5 - ry * 4.5))
            depth = (-rx + rz) + ry * 0.35
            if not (2 <= sx < w_img - 5 and 2 <= sy < h_img - 5):
                continue
            shade = min(1.18, 0.80 + ry * 0.009)
            col_top = (min(255, int(r * shade)), min(255, int(g * shade)), min(255, int(b * shade)))
            col_side = (max(0, int(col_top[0] * 0.80)), max(0, int(col_top[1] * 0.80)), max(0, int(col_top[2] * 0.80)))
            for py in range(sy, min(h_img, sy + 4)):
                c_use = col_top if py < sy + 2 else col_side
                for px in range(sx, min(w_img, sx + 4)):
                    if depth > zbuf[py, px]:
                        zbuf[py, px] = depth
                        canvas[py, px] = c_use

        img = Image.fromarray(canvas)
        draw = ImageDraw.Draw(img)
        try:
            f_title = ImageFont.truetype(r"C:\Windows\Fonts\segoeuib.ttf", 23)
            f_sub = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 15)
        except Exception:
            f_title = f_sub = ImageFont.load_default()
        draw.text((36, 20), "VISTA 3D ISOMÉTRICA — BOUQUINISTES DEL QUAI DU LOUVRE & PONT-NEUF (GRAND BRAS)", fill=(248, 232, 182), font=f_title)
        draw.text((36, 50), "12 cajas vert wagon sobre el pretil · 12 bastiones demi-lunes con bancos y candelabros de 5 brazos · Mascarones", fill=(140, 222, 250), font=f_sub)
        img.save(ISO_3D_PNG, format="PNG")
        return ISO_3D_PNG


def _snbt_str_val(text: str) -> str:
    return _snbt_str(text)


def _summon_npc_cmd(npc_id: str) -> tuple[str, str] | None:
    if not CHRONICLE_FILE.is_file():
        return None
    chron = json.loads(CHRONICLE_FILE.read_text(encoding="utf-8"))
    npcs = {n["id"]: n for n in chron.get("npcs", []) if isinstance(n, dict) and n.get("id")}
    cfg = npcs.get(npc_id)
    if not cfg:
        return None
    pos = cfg["pos"]
    x, y, z = float(pos["x"]), float(pos["y"]), float(pos["z"])
    yaw = float(pos.get("yaw", 0.0))
    prof = str(cfg.get("profession", "MASON")).lower()
    biome = str(cfg.get("biome_type", "PLAINS")).lower()
    color = str(cfg.get("color", "gold")).lower()
    dname = str(cfg.get("display_name", npc_id))
    nbt = (
        f'{{CustomName:{{text:{_snbt_str_val(dname)},color:{_snbt_str_val(color)},bold:1b}},'
        f'CustomNameVisible:1b,NoAI:1b,Invulnerable:1b,Silent:1b,PersistenceRequired:1b,'
        f'Rotation:[{yaw:.1f}f,0.0f],'
        f'VillagerData:{{profession:"minecraft:{prof}",type:"minecraft:{biome}",level:3}},'
        f'Tags:["paris_npc_id_{npc_id}","paris_chronicle_npc"]}}'
    )
    cmd = f"execute unless entity @e[tag=paris_npc_id_{npc_id}] run summon minecraft:villager {x:.2f} {y:.2f} {z:.2f} {nbt}"
    return dname, cmd


def inject_live(builder: Plaque34PontNeufBouquinistesBuilder, batch_size: int = 12288) -> None:
    health = mc_bridge.request_json("/mcp/health")
    print(f"[Live OK] Minecraft {health.get('mc_version')} | Jugadores: {health.get('players')}")

    # 1. Wave1: Quai du Louvre + Bouquinistes + Pelles
    zones = [
        ("Wave1_Quai_Louvre_Bouquinistes", -1088, -960, -496, -432, builder.waves.get("Wave1_Bouquinistes_Quai_du_Louvre", {})),
        ("Wave2_Pont_Neuf_Grand_Bras", -1040, -960, -480, -240, builder.waves.get("Wave2_Pont_Neuf_Architecture_Hero", {})),
    ]
    total_sent = 0
    for zname, fx0, fx1, fz0, fz1, wmap in zones:
        if not wmap:
            continue
        mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
        mc_bridge.request_json("/mcp/command", {"command": f"forceload add {fx0} {fz0} {fx1} {fz1}"})
        time.sleep(0.35)
        items = sorted(wmap.items(), key=lambda kv: (kv[0][1], kv[0][0], kv[0][2]))
        payload = [{"x": x, "y": y, "z": z, "block": blk} for (x, y, z), blk in items]
        for i in range(0, len(payload), batch_size):
            mc_bridge.request_json("/mcp/set_blocks", {"blocks": payload[i : i + batch_size]}, timeout=60.0)
        total_sent += len(payload)
        print(f"  [Live] {zname:32s}: {len(payload):,} bloques OK", flush=True)

    # 2. Carteles Pelle Starck de Bouquinistes (-1016,-462) y Pont-Neuf (-1005,-463)
    mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
    mc_bridge.request_json("/mcp/command", {"command": "forceload add -1040 -480 -992 -448"})
    time.sleep(0.3)
    for cleanup_cmd in (
        "execute positioned -1016 64 -462 if entity @e[tag=paris_history_plaque,distance=..6] run kill @e[tag=paris_history_plaque,distance=..6]",
        "kill @e[tag=paris_pont_neuf_hero]",
    ):
        try:
            mc_bridge.request_json("/mcp/command", {"command": cleanup_cmd})
        except mc_bridge.BridgeConnectionError:
            pass

    for d in builder.display_entities:
        res = mc_bridge.request_json(
            "/mcp/command",
            {"command": f"summon minecraft:text_display {d['x']:.2f} {d['y']:.2f} {d['z']:.2f} {d['nbt']}"},
        )
        if not res.get("ok"):
            raise RuntimeError(f"Error al colocar Pelle Starck {d['title']}: {res}")
    print(f"  [Live] Carteles Pelle Starck creados: {len(builder.display_entities)}", flush=True)

    # 3. Guías NPC (Henriette Moreau + Maître Guillaume Marchant)
    for npc_id in ("bouquinistes", "pont_neuf"):
        built = _summon_npc_cmd(npc_id)
        if built:
            dname, cmd = built
            res = mc_bridge.request_json("/mcp/command", {"command": cmd})
            print(f"  [Live] Guía NPC {dname} ({npc_id}): ok={res.get('ok')}", flush=True)

    mc_bridge.request_json("/mcp/command", {"command": "forceload remove all"})
    save_res = mc_bridge.request_json("/mcp/save", {})
    if not save_res.get("saved"):
        raise RuntimeError(f"Error en /mcp/save: {save_res}")
    print(f"=== FASE B BOUQUINISTES + PONT-NEUF EN VIVO ({total_sent:,} bloques + /mcp/save OK) ===")


def main() -> None:
    ap = argparse.ArgumentParser(description="Fase B Placas #3 y #4: Les bouquinistes de la Seine + Le Pont-Neuf")
    grp = ap.add_mutually_exclusive_group()
    grp.add_argument("--dry-run", action="store_true", help="Valida bloques, BFS 3D, auditoría 3D y genera vistas previas.")
    grp.add_argument("--live", action="store_true", help="Inyecta en Minecraft y guarda con /mcp/save.")
    args = ap.parse_args()

    world = aq.AnvilWorld(aq.DEFAULT_OVERWORLD_DIR)
    builder = Plaque34PontNeufBouquinistesBuilder(world)
    builder.build_all()
    bfs_ok, bfs = builder.verify_walkability()
    signs_ok, sign_issues = builder.verify_3d_signs()
    p_elev = builder.render_elevations(bfs)
    p_iso = builder.render_isometric_3d()

    print("=" * 84)
    print(
        f"PLACAS #3/#4 VALIDACIÓN | Vóxeles: {len(builder.voxels):,} | "
        f"Pelles displays: {len(builder.display_entities)} | Defectos 3D simulados: {len(sign_issues)}"
    )
    print(f"Alzados:  {p_elev}")
    print(f"Vista 3D: {p_iso}")
    for k, info in bfs["targets"].items():
        print(f"  BFS {k:28s}: {'OK' if info['ok'] else 'FAIL'} | pos={info['pos']} | pasos={info['steps']}")
    if sign_issues:
        for iss in sign_issues:
            print(f"  [SIGN 3D ISSUE - {iss['source']}] {iss['flags']} {iss['pos']} -> {iss['text']}")
    print("=" * 84)

    if not bfs_ok:
        raise SystemExit("Fallo de conectividad peatonal BFS 3D en Pont-Neuf / Bouquinistes.")
    if not signs_ok:
        raise SystemExit(f"Fallo de auditoría 3D: {len(sign_issues)} defectos simulados.")

    if not args.live:
        print("[Dry-Run OK] CERO bloques modificados en Minecraft. BFS y Auditoría 3D al 100%.")
        return
    inject_live(builder)


if __name__ == "__main__":
    main()
