#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Auditor automático barrio a barrio (quartiers) para París Monumental (MC 26.3).

Comprueba offline sobre el guardado real `Paris_monumental`:
  1. Cobertura espacial del polígono oficial del quartier (4x4 celdas y chunks 16x16),
     detectando huecos sin construir (`unbuilt`), agua, parques, calles/plazas y edificios,
     cruzando las zonas vacías con calles OSM cercanas y generando mapa PNG.
  2. Auditoría física real en bloques y entidades (`entities/*.mca`):
     - Anclaje y espacio libre de cada `Pelle Starck` y cada guía (`villager`).
     - Revisión de TODOS los `minecraft:text_display` dentro del quartier para detectar
       carteles incrustados (`EMBEDDED`) o colgando en el aire (`FLOATING`).
     - Aviso de proximidad entre placas cercanas (< 20 bloques).
  3. Auditoría multimedia, crónica (`placas_historia.json`) y licencias abiertas
     (`ATTRIBUTION_LICENSES.md` + `media/media_catalog.json`).
  4. Actualización del expediente JSON del quartier en `paris_notre_dame/quartiers/`.

Uso:
  python paris_notre_dame/audit_quartier.py --quartier 1 --save-dossier --render-map
"""

from __future__ import annotations

import argparse
import datetime as dt
import gzip
import io
import json
import math
import os
import re
import struct
import sys
import unicodedata
import zlib
from collections import deque
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

REPO_ROOT = Path(__file__).resolve().parent.parent
PARIS_DIR = Path(__file__).resolve().parent
DATA_DIR = PARIS_DIR / "data"
QUARTIERS_FILE = DATA_DIR / "paris_quartiers_mc.json"
PLAQUES_ALL_FILE = DATA_DIR / "panneaux_histoire_paris_all.json"
CHRONICLE_FILE = PARIS_DIR / "chronicles" / "placas_historia.json"
MEDIA_CATALOG_FILE = PARIS_DIR / "media" / "media_catalog.json"
LICENSES_FILE = PARIS_DIR / "ATTRIBUTION_LICENSES.md"
QUARTIERS_OUT_DIR = PARIS_DIR / "quartiers"

DEFAULT_OVERWORLD_DIR = Path(
    r"C:\Users\educa\AppData\Roaming\PrismLauncher\instances\Minecraft 26.3\minecraft\saves\Paris_monumental\dimensions\minecraft\overworld"
)

sys.path.insert(0, str(PARIS_DIR))
import paris_coords  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


# ---------------------------------------------------------------------------
# Utilidades generales
# ---------------------------------------------------------------------------

def slugify_quartier(name: str) -> str:
    norm = unicodedata.normalize("NFKD", name)
    ascii_s = "".join(ch for ch in norm if not unicodedata.combining(ch))
    ascii_s = ascii_s.lower()
    ascii_s = re.sub(r"\bl['’]\s*", "", ascii_s)
    ascii_s = re.sub(r"\bd['’]\s*", "", ascii_s)
    ascii_s = re.sub(r"[^a-z0-9]+", "_", ascii_s).strip("_")
    return ascii_s


def point_in_polygon(x: float, z: float, ring: list[list[float]]) -> bool:
    inside = False
    n = len(ring)
    j = n - 1
    for i in range(n):
        xi, zi = ring[i]
        xj, zj = ring[j]
        if ((zi > z) != (zj > z)) and (x < (xj - xi) * (z - zi) / (zj - zi + 1e-12) + xi):
            inside = not inside
        j = i
    return inside


def normalize_title(s: str) -> str:
    norm = unicodedata.normalize("NFKD", s or "")
    ascii_s = "".join(ch for ch in norm if not unicodedata.combining(ch)).lower()
    return re.sub(r"[^a-z0-9]+", " ", ascii_s).strip()


def extract_plain_text(comp: Any) -> str:
    if comp is None:
        return ""
    if isinstance(comp, str):
        s = comp.strip()
        if s.startswith("{") and ("text" in s or "extra" in s):
            try:
                return extract_plain_text(json.loads(s))
            except Exception:
                return comp
        return comp
    if isinstance(comp, dict):
        parts: list[str] = []
        if "text" in comp and comp["text"] is not None:
            parts.append(str(comp["text"]))
        if "translate" in comp and comp["translate"] is not None:
            parts.append(str(comp["translate"]))
        if isinstance(comp.get("extra"), list):
            for item in comp["extra"]:
                parts.append(extract_plain_text(item))
        return "".join(parts)
    if isinstance(comp, list):
        return "".join(extract_plain_text(item) for item in comp)
    return str(comp)


# ---------------------------------------------------------------------------
# Lector binario NBT + Anvil MC 26.3 (region & entities)
# ---------------------------------------------------------------------------

def parse_nbt(buf: bytes) -> dict[str, Any]:
    pos = 0
    mv = memoryview(buf)

    def rd(fmt: str) -> Any:
        nonlocal pos
        sz = struct.calcsize(fmt)
        val = struct.unpack_from(fmt, mv, pos)
        pos += sz
        return val[0] if len(val) == 1 else val

    def rd_str() -> str:
        nonlocal pos
        n = rd(">H")
        s = bytes(mv[pos : pos + n]).decode("utf-8", "replace")
        pos += n
        return s

    def rd_pay(tag_type: int) -> Any:
        nonlocal pos
        if tag_type == 1:
            return rd(">b")
        if tag_type == 2:
            return rd(">h")
        if tag_type == 3:
            return rd(">i")
        if tag_type == 4:
            return rd(">q")
        if tag_type == 5:
            return rd(">f")
        if tag_type == 6:
            return rd(">d")
        if tag_type == 7:
            n = rd(">i")
            val = bytes(mv[pos : pos + n])
            pos += n
            return val
        if tag_type == 8:
            return rd_str()
        if tag_type == 9:
            elem_type = rd(">B")
            n = rd(">i")
            if elem_type == 0 or n <= 0:
                return []
            return [rd_pay(elem_type) for _ in range(n)]
        if tag_type == 10:
            out: dict[str, Any] = {}
            while True:
                ct = rd(">B")
                if ct == 0:
                    break
                name = rd_str()
                out[name] = rd_pay(ct)
            return out
        if tag_type == 11:
            n = rd(">i")
            val = struct.unpack_from(f">{n}i", mv, pos) if n > 0 else ()
            pos += 4 * n
            return val
        if tag_type == 12:
            n = rd(">i")
            val = struct.unpack_from(f">{n}q", mv, pos) if n > 0 else ()
            pos += 8 * n
            return val
        raise ValueError(f"Tipo NBT no soportado: {tag_type}")

    root_type = rd(">B")
    if root_type == 0:
        return {}
    _ = rd_str()
    return rd_pay(root_type)


def _palette_name(entry: Any) -> str:
    if isinstance(entry, str):
        return entry
    if isinstance(entry, dict):
        return str(entry.get("id") or entry.get("Name") or entry.get("") or "minecraft:air")
    return "minecraft:air"


class AnvilWorld:
    """Lector offline rápido y cacheado de regiones y entidades MC 26.3."""

    def __init__(self, overworld_dir: Path) -> None:
        self.overworld_dir = overworld_dir
        self.region_dir = overworld_dir / "region"
        self.entities_dir = overworld_dir / "entities"
        if not self.region_dir.is_dir():
            raise FileNotFoundError(f"No existe carpeta de regiones: {self.region_dir}")
        self._mca_bytes: dict[tuple[str, int, int], bytes | None] = {}
        self._chunk_sections: dict[tuple[int, int], dict[int, tuple[list[str], tuple[int, ...] | None]] | None] = {}

    def _load_mca(self, kind: str, rx: int, rz: int) -> bytes | None:
        key = (kind, rx, rz)
        if key not in self._mca_bytes:
            folder = self.region_dir if kind == "region" else self.entities_dir
            p = folder / f"r.{rx}.{rz}.mca"
            self._mca_bytes[key] = p.read_bytes() if p.is_file() else None
        return self._mca_bytes[key]

    def _read_raw_chunk(self, kind: str, cx: int, cz: int) -> dict[str, Any] | None:
        rx, rz = cx >> 5, cz >> 5
        data = self._load_mca(kind, rx, rz)
        if not data or len(data) < 8192:
            return None
        idx = (cx & 31) + (cz & 31) * 32
        loc = struct.unpack_from(">I", data, idx * 4)[0]
        if loc == 0:
            return None
        sector_off = (loc >> 8) * 4096
        if sector_off + 5 > len(data):
            return None
        length, comp = struct.unpack_from(">IB", data, sector_off)
        if length <= 1 or sector_off + 4 + length > len(data):
            return None
        payload = data[sector_off + 5 : sector_off + 4 + length]
        if comp == 2:
            raw = zlib.decompress(payload)
        elif comp == 1:
            raw = gzip.GzipFile(fileobj=io.BytesIO(payload)).read()
        elif comp == 3:
            raw = payload
        else:
            raise ValueError(f"Compresión Anvil no soportada: {comp} en ({cx}, {cz})")
        return parse_nbt(raw)

    def _get_chunk_sections(self, cx: int, cz: int) -> dict[int, tuple[list[str], tuple[int, ...] | None]] | None:
        ckey = (cx, cz)
        if ckey in self._chunk_sections:
            return self._chunk_sections[ckey]
        ch = self._read_raw_chunk("region", cx, cz)
        if ch is None:
            self._chunk_sections[ckey] = None
            return None
        sec_map: dict[int, tuple[list[str], tuple[int, ...] | None]] = {}
        for sec in ch.get("sections", []):
            if not isinstance(sec, dict) or "Y" not in sec:
                continue
            bs = sec.get("block_states")
            if not isinstance(bs, dict):
                continue
            pal_raw = bs.get("palette", [])
            pal = [_palette_name(p) for p in pal_raw] or ["minecraft:air"]
            data_arr = bs.get("data")
            sec_map[int(sec["Y"])] = (pal, data_arr)
        self._chunk_sections[ckey] = sec_map
        return sec_map

    def has_chunk(self, cx: int, cz: int) -> bool:
        return self._get_chunk_sections(cx, cz) is not None

    def get_block(self, x: int, y: int, z: int) -> str:
        cx, cz = x >> 4, z >> 4
        secs = self._get_chunk_sections(cx, cz)
        if secs is None:
            return "minecraft:void_air"
        sy = y >> 4
        entry = secs.get(sy)
        if entry is None:
            return "minecraft:air"
        pal, data_arr = entry
        if len(pal) <= 1 or data_arr is None:
            return pal[0]
        bits = max(4, (len(pal) - 1).bit_length())
        per_long = 64 // bits
        block_idx = ((y & 15) << 8) | ((z & 15) << 4) | (x & 15)
        long_idx = block_idx // per_long
        if long_idx >= len(data_arr):
            return "minecraft:air"
        bit_off = (block_idx % per_long) * bits
        val = ((data_arr[long_idx] & 0xFFFFFFFFFFFFFFFF) >> bit_off) & ((1 << bits) - 1)
        if val >= len(pal):
            return "minecraft:air"
        return pal[val]

    def chunk_palette_blocks(self, cx: int, cz: int, min_sy: int = 3, max_sy: int = 7) -> set[str]:
        secs = self._get_chunk_sections(cx, cz)
        if not secs:
            return set()
        out: set[str] = set()
        for sy in range(min_sy, max_sy + 1):
            if sy in secs:
                out.update(secs[sy][0])
        return out

    def iter_entities_in_bbox(
        self, min_x: float, max_x: float, min_z: float, max_z: float
    ) -> list[dict[str, Any]]:
        cmin_x, cmax_x = math.floor(min_x) >> 4, math.floor(max_x) >> 4
        cmin_z, cmax_z = math.floor(min_z) >> 4, math.floor(max_z) >> 4
        entities: list[dict[str, Any]] = []
        for cx in range(cmin_x, cmax_x + 1):
            for cz in range(cmin_z, cmax_z + 1):
                ech = self._read_raw_chunk("entities", cx, cz)
                if not ech:
                    continue
                for ent in ech.get("Entities", []):
                    pos = ent.get("Pos")
                    if not pos or len(pos) < 3:
                        continue
                    ex, ey, ez = float(pos[0]), float(pos[1]), float(pos[2])
                    if min_x <= ex <= max_x and min_z <= ez <= max_z:
                        entities.append(ent)
        return entities


# ---------------------------------------------------------------------------
# Clasificación de bloques y cobertura espacial (Fase A)
# ---------------------------------------------------------------------------

SUBSTRATE_ONLY = {
    "minecraft:air",
    "minecraft:cave_air",
    "minecraft:void_air",
    "minecraft:bedrock",
    "minecraft:stone",
    "minecraft:dirt",
    "minecraft:grass_block",
}

NON_SOLID_FOR_SIGNS = {
    "minecraft:air",
    "minecraft:cave_air",
    "minecraft:void_air",
    "minecraft:light",
    "minecraft:water",
    "minecraft:short_grass",
    "minecraft:tall_grass",
    "minecraft:poppy",
    "minecraft:dandelion",
    "minecraft:blue_orchid",
    "minecraft:allium",
    "minecraft:azure_bluet",
    "minecraft:oxeye_daisy",
    "minecraft:cornflower",
    "minecraft:lily_of_the_valley",
    "minecraft:torch",
    "minecraft:wall_torch",
    "minecraft:soul_torch",
    "minecraft:lantern",
    "minecraft:soul_lantern",
    "minecraft:iron_bars",
    "minecraft:chain",
    "minecraft:vine",
}


def is_solid_blocking_sign(block_id: str) -> bool:
    if block_id in NON_SOLID_FOR_SIGNS:
        return False
    if any(
        k in block_id
        for k in (
            "_wall",
            "_fence",
            "_sign",
            "glass",
            "_leaves",
            "_pane",
            "_bars",
            "_slab",
            "ladder",
            "banner",
            "flower_pot",
            "carpet",
        )
    ):
        return False
    return True


def is_support_block(block_id: str) -> bool:
    return block_id not in {
        "minecraft:air",
        "minecraft:cave_air",
        "minecraft:void_air",
        "minecraft:light",
        "minecraft:water",
        "minecraft:short_grass",
        "minecraft:tall_grass",
    }


def is_water_block(b: str) -> bool:
    return b == "minecraft:water"


def is_tree_or_park_block(b: str) -> bool:
    return (
        "_leaves" in b
        or "_log" in b
        or b in {
            "minecraft:poppy",
            "minecraft:dandelion",
            "minecraft:cornflower",
            "minecraft:allium",
            "minecraft:oxeye_daisy",
            "minecraft:rose_bush",
            "minecraft:peony",
            "minecraft:lilac",
            "minecraft:azalea_leaves",
            "minecraft:flowering_azalea_leaves",
            "minecraft:podzol",
            "minecraft:moss_block",
        }
    )


def classify_cell(world: AnvilWorld, gx: int, gz: int, chunk_has_built: bool) -> str:
    """Clasifica una celda 4x4 (gx..gx+3, gz..gz+3) dentro del mundo."""
    cx, cz = gx >> 4, gz >> 4
    if not world.has_chunk(cx, cz):
        return "unbuilt"

    sample_pts = [(gx + 1, gz + 1), (gx + 2, gz + 2), (gx + 3, gz + 1), (gx + 1, gz + 3)]
    has_water = False
    has_building = False
    has_park = False
    has_urban_surface = False
    only_superflat = True

    for sx, sz in sample_pts:
        # Altura de edificio / monumento artificial en Y=67..118
        for y in range(118, 66, -2):
            b = world.get_block(sx, y, sz)
            if b in {"minecraft:air", "minecraft:cave_air", "minecraft:void_air", "minecraft:light"}:
                continue
            only_superflat = False
            if is_tree_or_park_block(b):
                has_park = True
            else:
                has_building = True
                break
        if has_building:
            break

        # Capas urbanas bajas Y=50..66
        col_64_66 = [world.get_block(sx, y, sz) for y in (66, 65, 64)]
        col_63 = world.get_block(sx, 63, sz)
        col_52 = world.get_block(sx, 52, sz)
        col_62 = world.get_block(sx, 62, sz)

        if any(is_water_block(b) for b in col_64_66) or is_water_block(col_63) or is_water_block(col_52):
            has_water = True
            only_superflat = False
            continue

        for b in col_64_66:
            if b not in {
                "minecraft:air",
                "minecraft:cave_air",
                "minecraft:light",
                "minecraft:short_grass",
                "minecraft:tall_grass",
            }:
                only_superflat = False
                if is_tree_or_park_block(b):
                    has_park = True
                else:
                    has_urban_surface = True

        if col_63 != "minecraft:grass_block" or col_62 not in {"minecraft:dirt", "minecraft:stone"}:
            only_superflat = False
            if col_63 not in {"minecraft:air", "minecraft:cave_air", "minecraft:void_air"}:
                if is_tree_or_park_block(col_63):
                    has_park = True
                else:
                    has_urban_surface = True
            elif col_63 == "minecraft:air":
                # Terrazas fluviales hundidas junto al Sena (p.ej. Square du Vert-Galant en y=55..58)
                for sy_low in (58, 56, 55):
                    blow = world.get_block(sx, sy_low, sz)
                    if blow not in {"minecraft:air", "minecraft:cave_air", "minecraft:void_air", "minecraft:water", "minecraft:light"}:
                        if blow == "minecraft:grass_block" or is_tree_or_park_block(blow):
                            has_park = True
                        else:
                            has_urban_surface = True
                        break

    if has_building:
        return "building"
    if has_water:
        return "water"
    if has_park:
        return "park"
    if has_urban_surface:
        return "street_plaza"
    if only_superflat:
        return "park_lawn" if chunk_has_built else "unbuilt"
    return "unbuilt"


def _load_osm_road_index() -> list[tuple[float, float, str]]:
    """Extrae una muestra de calles con nombre de los JSON OSM ya descargados."""
    roads: list[tuple[float, float, str]] = []
    for p in sorted(DATA_DIR.glob("osm_*.json")):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        nodes: dict[int, tuple[float, float]] = {}
        for el in d.get("elements", []):
            if el.get("type") == "node" and "lat" in el and "lon" in el:
                nodes[int(el["id"])] = (float(el["lat"]), float(el["lon"]))
        for el in d.get("elements", []):
            if el.get("type") != "way":
                continue
            tags = el.get("tags", {})
            if "highway" not in tags or "name" not in tags:
                continue
            nds = el.get("nodes", [])
            if not nds:
                continue
            mid = nds[len(nds) // 2]
            if mid in nodes:
                mx, mz = paris_coords.latlon_to_mc(*nodes[mid])
                roads.append((mx, mz, str(tags["name"])))
    return roads


def find_nearby_osm_roads(
    cx_mc: float, cz_mc: float, roads: list[tuple[float, float, str]], max_dist: float = 160.0, limit: int = 5
) -> list[str]:
    scored: dict[str, float] = {}
    for rx, rz, name in roads:
        dist = math.hypot(rx - cx_mc, rz - cz_mc)
        if dist <= max_dist:
            if name not in scored or dist < scored[name]:
                scored[name] = dist
    return [name for name, _ in sorted(scored.items(), key=lambda kv: kv[1])[:limit]]


def group_unbuilt_clusters(
    cell_grid: dict[tuple[int, int], str], osm_roads: list[tuple[float, float, str]]
) -> list[dict[str, Any]]:
    unbuilt_keys = {k for k, v in cell_grid.items() if v == "unbuilt"}
    visited: set[tuple[int, int]] = set()
    clusters: list[dict[str, Any]] = []

    for seed in sorted(unbuilt_keys):
        if seed in visited:
            continue
        q = deque([seed])
        visited.add(seed)
        comp: list[tuple[int, int]] = []
        while q:
            ux, uz = q.popleft()
            comp.append((ux, uz))
            for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nb = (ux + dx, uz + dz)
                if nb in unbuilt_keys and nb not in visited:
                    visited.add(nb)
                    q.append(nb)
        if len(comp) < 4:
            # Ignorar microceldas aisladas (< 64 bloques2) en bordes de malla
            continue
        xs = [c[0] * 4 for c in comp]
        zs = [c[1] * 4 for c in comp]
        min_x, max_x = min(xs), max(xs) + 3
        min_z, max_z = min(zs), max(zs) + 3
        mid_x, mid_z = (min_x + max_x) / 2.0, (min_z + max_z) / 2.0
        lat, lon = paris_coords.mc_to_latlon(mid_x, mid_z)
        clusters.append(
            {
                "cells": len(comp),
                "approx_area_blocks2": len(comp) * 16,
                "min_x": min_x,
                "max_x": max_x,
                "min_z": min_z,
                "max_z": max_z,
                "center_mc": [round(mid_x, 1), round(mid_z, 1)],
                "center_latlon": [round(lat, 6), round(lon, 6)],
                "nearby_osm_streets": find_nearby_osm_roads(mid_x, mid_z, osm_roads),
            }
        )

    clusters.sort(key=lambda c: c["cells"], reverse=True)
    return clusters


# ---------------------------------------------------------------------------
# Auditoría física de placas, NPCs y rótulos + Multimedia
# ---------------------------------------------------------------------------

def is_occluding_sign_block(block_id: str) -> bool:
    return block_id not in {
        "minecraft:air",
        "minecraft:cave_air",
        "minecraft:void_air",
        "minecraft:light",
        "minecraft:water",
    }


POST_OR_FIXTURE_BLOCKS = {
    "minecraft:dark_prismarine",
    "minecraft:gray_concrete",
    "minecraft:green_concrete",
    "minecraft:iron_bars",
    "minecraft:lantern",
    "minecraft:soul_lantern",
    "minecraft:sea_lantern",
    "minecraft:chain",
}


def _is_post_head(block_id: str) -> bool:
    return (
        block_id in POST_OR_FIXTURE_BLOCKS
        or "_wall" in block_id
        or "_fence" in block_id
        or "_slab" in block_id
    )


def audit_single_text_display_3d(world: AnvilWorld, ent: dict[str, Any]) -> dict[str, Any]:
    """Audita en 3D la superficie, oclusión frontal, soporte trasero y voladizo de un text_display."""
    pos = ent.get("Pos", [0.0, 0.0, 0.0])
    ex, ey, ez = float(pos[0]), float(pos[1]), float(pos[2])
    raw_field = ent.get("text", ent.get("Text", ""))
    raw_json_flag = isinstance(raw_field, str) and raw_field.lstrip().startswith("{")
    txt_raw = extract_plain_text(raw_field)
    lines = [ln for ln in txt_raw.splitlines() if ln.strip()] or ["X"]
    txt_clean = txt_raw.replace("\n", " | ").strip()

    tags = [str(t) for t in (ent.get("Tags") or [])]
    billboard = str(ent.get("billboard", "fixed")).lower()
    rot = ent.get("Rotation", [0.0, 0.0])
    yaw = float(rot[0]) if rot else 0.0

    # Ignorar burbujas flotantes dinámicas de NPCs (ej. billboard center/vertical o tag de diálogo)
    if billboard != "fixed" or any("bubble" in t or "dialogue" in t or "speech" in t for t in tags) or "En el atrio de Notre-Dame" in txt_clean:
        return {
            "pos": [round(ex, 2), round(ey, 2), round(ez, 2)],
            "yaw": round(yaw, 1),
            "text": txt_clean[:90],
            "flags": [],
            "skipped_bubble": True,
        }

    tr = ent.get("transformation")
    sc = tr.get("scale", [1.0, 1.0, 1.0]) if isinstance(tr, dict) else [1.0, 1.0, 1.0]
    sx, sy = float(sc[0]), float(sc[1])

    max_ch = max(len(ln) for ln in lines)
    half_w = max(0.30, min(1.80, (max_ch * 6.0 * 0.025 * sx) * 0.5))
    h_blk = max(0.35, min(1.80, len(lines) * 10.0 * 0.025 * sy))

    rad = math.radians(yaw)
    nx, nz = -math.sin(rad), math.cos(rad)
    lx, lz = -nz, nx

    # 1. CLIPPED: cualquier punto del rectángulo 2D de la placa intercepta un bloque sólido/opaco
    clipped_blocks: set[str] = set()
    n_u = max(3, int(round((2.0 * half_w) / 0.25)) + 1)
    n_v = max(2, int(round(h_blk / 0.30)) + 1)
    for iu in range(n_u):
        u = -half_w + (2.0 * half_w) * (iu / max(1, n_u - 1))
        for iv in range(n_v):
            v = 0.08 + max(0.05, h_blk - 0.12) * (iv / max(1, n_v - 1))
            b = world.get_block(math.floor(ex + u * lx), math.floor(ey + v), math.floor(ez + u * lz))
            if is_occluding_sign_block(b):
                clipped_blocks.add(b.removeprefix("minecraft:"))

    # 2. FRONT_OCCLUDED: cualquier punto a 0.40, 0.95 y 1.50 m delante bloqueado
    front_blocks: set[str] = set()
    for d in (0.40, 0.95, 1.50):
        for u in (-half_w * 0.72, 0.0, half_w * 0.72):
            b = world.get_block(
                math.floor(ex + u * lx + d * nx),
                math.floor(ey + h_blk * 0.45),
                math.floor(ez + u * lz + d * nz),
            )
            if is_occluding_sign_block(b):
                front_blocks.add(b.removeprefix("minecraft:"))

    # 3. NO_BACKING: soporte detrás del centro (-0.12..-0.40 en -normal) o farol colgante encima
    back_blocks_center: list[str] = []
    for d in (0.12, 0.25, 0.40):
        for dv in (0.0, 0.30, -0.30):
            b = world.get_block(math.floor(ex - d * nx), math.floor(ey + dv), math.floor(ez - d * nz))
            if is_support_block(b):
                back_blocks_center.append(b)
    if not back_blocks_center:
        above_b = world.get_block(math.floor(ex), math.floor(ey + 1.0), math.floor(ez))
        if above_b in {"minecraft:lantern", "minecraft:soul_lantern", "minecraft:iron_bars", "minecraft:chain"}:
            back_blocks_center.append(above_b)

    has_back = bool(back_blocks_center)

    # 4. CORNER_OVERHANG: en placas montadas sobre muro de edificio, verificar que ningún extremo sobresalga al vacío
    overhang_side: str | None = None
    if has_back and half_w >= 0.45 and not any(_is_post_head(b) for b in back_blocks_center):
        # Confirmar que detrás es un muro continuo (al menos 2 puntos contiguos) y no un poste aislado
        mid_l = any(
            is_support_block(world.get_block(math.floor(ex - 0.30 * lx - d * nx), math.floor(ey + 0.15), math.floor(ez - 0.30 * lz - d * nz)))
            for d in (0.12, 0.28, 0.42)
        )
        mid_r = any(
            is_support_block(world.get_block(math.floor(ex + 0.30 * lx - d * nx), math.floor(ey + 0.15), math.floor(ez + 0.30 * lz - d * nz)))
            for d in (0.12, 0.28, 0.42)
        )
        if mid_l or mid_r:
            wing_u = max(0.25, half_w - 0.15)
            wing_l_ok = any(
                is_support_block(world.get_block(math.floor(ex - wing_u * lx - d * nx), math.floor(ey + 0.15), math.floor(ez - wing_u * lz - d * nz)))
                for d in (0.12, 0.28, 0.45)
            )
            wing_r_ok = any(
                is_support_block(world.get_block(math.floor(ex + wing_u * lx - d * nx), math.floor(ey + 0.15), math.floor(ez + wing_u * lz - d * nz)))
                for d in (0.12, 0.28, 0.45)
            )
            if not wing_l_ok and not wing_r_ok:
                overhang_side = "both"
            elif not wing_l_ok:
                overhang_side = "left"
            elif not wing_r_ok:
                overhang_side = "right"

    flags: list[str] = []
    if clipped_blocks:
        flags.append("CLIPPED:" + ",".join(sorted(clipped_blocks)))
    if front_blocks:
        flags.append("FRONT_OCCLUDED:" + ",".join(sorted(front_blocks)))
    if not has_back:
        flags.append("NO_BACKING")
    if overhang_side:
        flags.append(f"CORNER_OVERHANG:{overhang_side}")
    if raw_json_flag:
        flags.append("RAW_JSON_TEXT")

    return {
        "pos": [round(ex, 2), round(ey, 2), round(ez, 2)],
        "yaw": round(yaw, 1),
        "half_w": round(half_w, 2),
        "h_blk": round(h_blk, 2),
        "text": txt_clean[:90],
        "flags": flags,
        "clipped_blocks": sorted(clipped_blocks),
        "front_blocks": sorted(front_blocks),
    }


def audit_entities_and_signs(
    world: AnvilWorld, quartier: dict[str, Any]
) -> dict[str, Any]:
    poly = quartier["poly"]
    min_x, max_x = float(quartier["min_x"]) - 4, float(quartier["max_x"]) + 4
    min_z, max_z = float(quartier["min_z"]) - 4, float(quartier["max_z"]) + 4
    entities = world.iter_entities_in_bbox(min_x, max_x, min_z, max_z)

    text_entities: list[dict[str, Any]] = []
    villagers: list[dict[str, Any]] = []

    for ent in entities:
        eid = str(ent.get("id", ""))
        pos = ent.get("Pos", [0.0, 0.0, 0.0])
        ex, ey, ez = float(pos[0]), float(pos[1]), float(pos[2])
        if not point_in_polygon(ex, ez, poly):
            continue
        if eid == "minecraft:text_display":
            text_entities.append(ent)
        elif eid == "minecraft:villager":
            raw_cn = ent.get("CustomName", "")
            cname = extract_plain_text(raw_cn).strip()
            villagers.append(
                {
                    "x": ex,
                    "y": ey,
                    "z": ez,
                    "name": cname,
                    "raw_json_name": isinstance(raw_cn, str) and raw_cn.lstrip().startswith("{"),
                }
            )

    issues_3d: list[dict[str, Any]] = []
    embedded: list[dict[str, Any]] = []
    floating: list[dict[str, Any]] = []
    clipped_count = 0
    front_occluded_count = 0
    no_backing_count = 0
    overhang_count = 0
    ok_count = 0

    for ent in text_entities:
        res = audit_single_text_display_3d(world, ent)
        flags = res["flags"]
        if not flags:
            ok_count += 1
            continue
        issues_3d.append(res)
        has_clip = any(f.startswith("CLIPPED") for f in flags)
        has_front = any(f.startswith("FRONT_OCCLUDED") for f in flags)
        has_noback = "NO_BACKING" in flags
        has_overhang = any(f.startswith("CORNER_OVERHANG") for f in flags)
        if has_clip:
            clipped_count += 1
            embedded.append({"pos": res["pos"], "block": ",".join(res["clipped_blocks"]), "text": res["text"]})
        if has_front:
            front_occluded_count += 1
        if has_noback:
            no_backing_count += 1
            floating.append({"pos": res["pos"], "block": "no_backing", "text": res["text"]})
        if has_overhang:
            overhang_count += 1

    return {
        "total_text_displays": len(text_entities),
        "ok_text_displays": ok_count,
        "issues_3d_count": len(issues_3d),
        "clipped_count": clipped_count,
        "front_occluded_count": front_occluded_count,
        "no_backing_count": no_backing_count,
        "overhang_count": overhang_count,
        "embedded_count": len(embedded),
        "floating_count": len(floating),
        "sign_issues_3d": issues_3d,
        "embedded_signs": embedded,
        "floating_signs": floating,
        "villagers_in_quartier": villagers,
    }


def audit_plaques_and_media(
    world: AnvilWorld,
    quartier: dict[str, Any],
    villagers: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    q_code = int(quartier["code"])
    q_name = str(quartier["name"])
    poly = quartier["poly"]

    all_plaques_raw = json.loads(PLAQUES_ALL_FILE.read_text(encoding="utf-8"))
    all_plaques = (
        all_plaques_raw["plaques"]
        if isinstance(all_plaques_raw, dict) and "plaques" in all_plaques_raw
        else all_plaques_raw
    )
    q_plaques = [
        p
        for p in all_plaques
        if p.get("quartier_code") == q_code
        or p.get("quartier") == q_name
        or ("mc_x" in p and point_in_polygon(float(p["mc_x"]), float(p["mc_z"]), poly))
    ]

    chronicle = json.loads(CHRONICLE_FILE.read_text(encoding="utf-8")) if CHRONICLE_FILE.is_file() else {}
    stage_targets = chronicle.get("stage_targets", {})
    raw_npcs = chronicle.get("npcs", [])
    if isinstance(raw_npcs, dict):
        npcs_cfg = raw_npcs
    else:
        npcs_cfg = {str(item.get("id")): item for item in raw_npcs if isinstance(item, dict) and item.get("id")}

    catalog = json.loads(MEDIA_CATALOG_FILE.read_text(encoding="utf-8")) if MEDIA_CATALOG_FILE.is_file() else {}
    cat_plaques = catalog.get("plaques", [])

    # Mapa auxiliar por título normalizado (sin robar placas vecinas por proximidad)
    def match_catalog(p: dict[str, Any]) -> dict[str, Any] | None:
        nt = normalize_title(p.get("title", ""))
        if len(nt) < 4:
            return None
        for cp in cat_plaques:
            ct = normalize_title(cp.get("title", ""))
            if nt == ct or nt in ct or ct in nt:
                return cp
        return None

    def match_chronicle_target(p: dict[str, Any], cat_entry: dict[str, Any] | None) -> tuple[str | None, dict[str, Any] | None]:
        if cat_entry and cat_entry.get("id") in stage_targets:
            sid = str(cat_entry["id"])
            return sid, stage_targets[sid]
        nt = normalize_title(p.get("title", ""))
        for sid, tgt in stage_targets.items():
            if nt and nt in normalize_title(tgt.get("label", "")):
                return sid, tgt
        return None, None

    # Proximidad entre placas oficiales del quartier
    proximity_warnings: list[dict[str, Any]] = []
    for i in range(len(q_plaques)):
        for j in range(i + 1, len(q_plaques)):
            p1, p2 = q_plaques[i], q_plaques[j]
            d = math.hypot(float(p1["mc_x"]) - float(p2["mc_x"]), float(p1["mc_z"]) - float(p2["mc_z"]))
            if d < 20.0:
                proximity_warnings.append(
                    {
                        "plaque_a": p1.get("title"),
                        "plaque_b": p2.get("title"),
                        "distance_blocks": round(d, 2),
                    }
                )

    results: list[dict[str, Any]] = []
    for idx, p in enumerate(q_plaques, 1):
        cat_entry = match_catalog(p)
        sid, tgt = match_chronicle_target(p, cat_entry)
        npc_cfg = npcs_cfg.get(sid) if sid else None

        # Chequeo físico de Pelle Starck
        pelle_audit: dict[str, Any] = {"present": False}
        if cat_entry and len(cat_entry.get("pelle_pos", [])) == 3:
            px, py, pz = [int(v) for v in cat_entry["pelle_pos"]]
            b_ground = world.get_block(px, py - 1, pz)
            b_base = world.get_block(px, py, pz)
            b_mid = world.get_block(px, py + 1, pz)
            b_top = world.get_block(px, py + 2, pz)
            free_adj = sum(
                1
                for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1))
                if not is_support_block(world.get_block(px + dx, py, pz + dz))
                and not is_support_block(world.get_block(px + dx, py + 1, pz + dz))
            )
            structure_built = any(is_support_block(b) for b in (b_base, b_mid, b_top))
            pelle_audit = {
                "present": True,
                "pos": [px, py, pz],
                "ground_block": b_ground,
                "ground_solid": is_support_block(b_ground),
                "post_blocks": [b_base, b_mid, b_top],
                "structure_built": structure_built,
                "clear_sides": free_adj,
                "ok": is_support_block(b_ground) and structure_built and free_adj >= 1,
            }

        # Chequeo físico de NPC Villager real en mundo
        npc_audit: dict[str, Any] = {"configured": npc_cfg is not None, "spawned": False}
        if tgt:
            tx, ty, tz = float(tgt.get("x", 0)), float(tgt.get("y", 64)), float(tgt.get("z", 0))
            matched_v = None
            best_d = 999.0
            for v in villagers:
                d = math.hypot(v["x"] - tx, v["z"] - tz)
                if d <= 12.0 and d < best_d:
                    best_d = d
                    matched_v = v
            if matched_v:
                vx, vy, vz = math.floor(matched_v["x"]), math.floor(matched_v["y"]), math.floor(matched_v["z"])
                feet_ground = world.get_block(vx, vy - 1, vz)
                body_b = world.get_block(vx, vy, vz)
                head_b = world.get_block(vx, vy + 1, vz)
                npc_audit.update(
                    {
                        "spawned": True,
                        "name": matched_v["name"] or (npc_cfg.get("display_name") if npc_cfg else ""),
                        "pos": [round(matched_v["x"], 2), round(matched_v["y"], 2), round(matched_v["z"], 2)],
                        "distance_from_target": round(best_d, 2),
                        "ground_block": feet_ground,
                        "ground_solid": is_support_block(feet_ground),
                        "space_clear": not is_solid_blocking_sign(body_b) and not is_solid_blocking_sign(head_b),
                        "raw_json_name": bool(matched_v.get("raw_json_name")),
                        "ok": (
                            is_support_block(feet_ground)
                            and not is_solid_blocking_sign(body_b)
                            and not is_solid_blocking_sign(head_b)
                            and not matched_v.get("raw_json_name")
                        ),
                    }
                )
            else:
                npc_audit["expected_pos"] = [tx, ty, tz]

        # Chequeo multimedia
        media_audit: dict[str, Any] = {"in_catalog": cat_entry is not None, "photos": 0, "videos": 0, "valid_videos": 0, "issues": []}
        if cat_entry:
            for item in cat_entry.get("items", []):
                itype = item.get("type")
                fpath = Path(str(item.get("path", "")))
                credit = str(item.get("credit", "")).strip()
                if not credit:
                    media_audit["issues"].append(f"Sin crédito en {item.get('title')}")
                if itype == "image":
                    media_audit["photos"] += 1
                    if not fpath.is_file() or fpath.stat().st_size <= 0:
                        media_audit["issues"].append(f"Imagen faltante: {fpath}")
                elif itype == "video_frames":
                    media_audit["videos"] += 1
                    frames = sorted(fpath.glob("frame_*.png")) if fpath.is_dir() else []
                    if len(frames) >= 40:
                        media_audit["valid_videos"] += 1
                    else:
                        media_audit["issues"].append(f"Clip con < 40 fotogramas ({len(frames)}): {fpath}")
            media_audit["ok"] = media_audit["photos"] >= 1 and len(media_audit["issues"]) == 0
        else:
            media_audit["ok"] = False

        results.append(
            {
                "index": idx,
                "numero": p.get("numero"),
                "title": p.get("title"),
                "location": p.get("location"),
                "mc_pos": [round(float(p["mc_x"]), 1), round(float(p["mc_z"]), 1)],
                "wiki_fr": p.get("wiki_fr"),
                "catalog_id": cat_entry.get("id") if cat_entry else None,
                "pelle_starck": pelle_audit,
                "npc": npc_audit,
                "media": media_audit,
            }
        )

    return results, proximity_warnings


# ---------------------------------------------------------------------------
# Renderizado de mapa de cobertura PNG
# ---------------------------------------------------------------------------

def render_coverage_map(
    out_png: Path,
    quartier: dict[str, Any],
    cell_grid: dict[tuple[int, int], str],
    plaques_audit: list[dict[str, Any]],
    signs_audit: dict[str, Any],
    stats: dict[str, Any],
) -> None:
    min_x = math.floor(quartier["min_x"] / 4.0) * 4 - 24
    max_x = math.ceil(quartier["max_x"] / 4.0) * 4 + 24
    min_z = math.floor(quartier["min_z"] / 4.0) * 4 - 24
    max_z = math.ceil(quartier["max_z"] / 4.0) * 4 + 24

    gx0, gx1 = min_x // 4, max_x // 4
    gz0, gz1 = min_z // 4, max_z // 4
    cell_px = 2
    header_h = 84
    footer_h = 56
    map_w = (gx1 - gx0 + 1) * cell_px
    map_h = (gz1 - gz0 + 1) * cell_px

    img = Image.new("RGB", (map_w, map_h + header_h + footer_h), (24, 27, 34))
    draw = ImageDraw.Draw(img)

    colors = {
        "unbuilt": (214, 52, 52),
        "building": (219, 198, 152),
        "street_plaza": (118, 126, 138),
        "park": (74, 150, 74),
        "park_lawn": (106, 174, 96),
        "water": (45, 114, 189),
    }

    for (gx, gz), cls in cell_grid.items():
        px = (gx - gx0) * cell_px
        py = header_h + (gz - gz0) * cell_px
        col = colors.get(cls, (90, 90, 90))
        draw.rectangle([px, py, px + cell_px - 1, py + cell_px - 1], fill=col)

    def mc_to_px(mx: float, mz: float) -> tuple[float, float]:
        return ((mx / 4.0) - gx0) * cell_px, header_h + ((mz / 4.0) - gz0) * cell_px

    # Contorno oficial del quartier en amarillo dorado
    poly_pts = [mc_to_px(px, pz) for px, pz in quartier["poly"]]
    if len(poly_pts) >= 3:
        draw.line(poly_pts + [poly_pts[0]], fill=(255, 224, 92), width=3)

    # Anomalías 3D de carteles (CLIPPED/FRONT_OCCLUDED naranja, NO_BACKING/CORNER_OVERHANG magenta)
    for iss in signs_audit.get("sign_issues_3d", []):
        sx, sz = iss["pos"][0], iss["pos"][2]
        px, py = mc_to_px(sx, sz)
        col = (255, 140, 0) if any(f.startswith(("CLIPPED", "FRONT_OCCLUDED")) for f in iss["flags"]) else (255, 64, 214)
        draw.rectangle([px - 2, py - 2, px + 2, py + 2], fill=col)

    try:
        font_title = ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", 22)
        font_sub = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 14)
        font_tag = ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", 13)
    except Exception:
        font_title = ImageFont.load_default()
        font_sub = ImageFont.load_default()
        font_tag = ImageFont.load_default()

    # Placas oficiales numeradas #1..#N
    placed_labels: list[tuple[float, float]] = []
    for p in plaques_audit:
        mx, mz = p["mc_pos"]
        px, py = mc_to_px(mx, mz)
        active = p["pelle_starck"]["present"] and p["npc"]["spawned"]
        fill_c = (46, 214, 118) if active else (255, 255, 255)
        draw.ellipse([px - 7, py - 7, px + 7, py + 7], fill=fill_c, outline=(18, 22, 28), width=2)
        dy_off = -8
        for ox, oy in placed_labels:
            if abs(px - ox) < 120 and abs((py + dy_off) - oy) < 14:
                dy_off -= 16
        placed_labels.append((px, py + dy_off))
        lbl_txt = f"#{p['index']} {p['title'][:22]}"
        tx = min(px + 10, map_w - len(lbl_txt) * 7 - 8)
        draw.text((tx, py + dy_off), lbl_txt, fill=(255, 255, 255), font=font_tag)

    # Cabecera
    draw.rectangle([0, 0, map_w, header_h], fill=(18, 22, 29))
    draw.text(
        (16, 12),
        f"AUDITORÍA FASE A — Q{int(quartier['code']):02d}: {quartier['name']} ({quartier['arr_label']})",
        fill=(245, 200, 92),
        font=font_title,
    )
    draw.text(
        (16, 46),
        (
            f"Cobertura construida: {stats['built_pct']:.1f}% ({stats['built_cells']}/{stats['total_cells']} celdas 4x4) · "
            f"Chunks completos/parciales: {stats['built_chunks']}/{stats['total_chunks']} ({stats['built_chunks_pct']:.1f}%) · "
            f"Carteles: {signs_audit['total_text_displays']} (Incrustados={signs_audit['embedded_count']}, Flotantes={signs_audit['floating_count']})"
        ),
        fill=(220, 228, 238),
        font=font_sub,
    )

    # Leyenda inferior
    fy = header_h + map_h
    draw.rectangle([0, fy, map_w, fy + footer_h], fill=(18, 22, 29))
    legend = [
        ((219, 198, 152), "Edificios"),
        ((118, 126, 138), "Calles / Plazas"),
        ((74, 150, 74), "Parques / Árboles"),
        ((45, 114, 189), "Sena / Agua"),
        ((214, 52, 52), "Sin construir (unbuilt)"),
        ((46, 214, 118), "Placa activa"),
        ((255, 255, 255), "Placa pendiente"),
        ((255, 140, 0), "Cartel incrustado"),
        ((255, 64, 214), "Cartel flotante"),
    ]
    lx = 16
    for col, txt in legend:
        draw.rectangle([lx, fy + 18, lx + 14, fy + 32], fill=col, outline=(255, 255, 255))
        draw.text((lx + 20, fy + 17), txt, fill=(230, 234, 240), font=font_sub)
        lx += 28 + len(txt) * 8

    out_png.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_png)


# ---------------------------------------------------------------------------
# Ejecución principal
# ---------------------------------------------------------------------------

def run_audit(quartier_code: int, overworld_dir: Path, save_dossier: bool, render_map: bool) -> dict[str, Any]:
    qdata = json.loads(QUARTIERS_FILE.read_text(encoding="utf-8"))
    matches = [q for q in qdata["quartiers"] if int(q["code"]) == quartier_code]
    if not matches:
        raise SystemExit(f"No existe el quartier {quartier_code} en {QUARTIERS_FILE}")
    quartier = matches[0]
    poly = quartier["poly"]
    slug = slugify_quartier(quartier["name"])

    world = AnvilWorld(overworld_dir)

    # 1. Cobertura por celdas 4x4 dentro del polígono
    gx_min = math.floor(quartier["min_x"] / 4.0)
    gx_max = math.ceil(quartier["max_x"] / 4.0)
    gz_min = math.floor(quartier["min_z"] / 4.0)
    gz_max = math.ceil(quartier["max_z"] / 4.0)

    chunk_built_cache: dict[tuple[int, int], bool] = {}

    def is_chunk_built(cx: int, cz: int) -> bool:
        ck = (cx, cz)
        if ck not in chunk_built_cache:
            pal = world.chunk_palette_blocks(cx, cz, min_sy=3, max_sy=7)
            chunk_built_cache[ck] = bool(pal - SUBSTRATE_ONLY)
        return chunk_built_cache[ck]

    cell_grid: dict[tuple[int, int], str] = {}
    chunks_in_poly: dict[tuple[int, int], list[str]] = {}
    counts: dict[str, int] = {}

    for gx in range(gx_min, gx_max + 1):
        wx = gx * 4
        cx = wx >> 4
        for gz in range(gz_min, gz_max + 1):
            wz = gz * 4
            if not point_in_polygon(wx + 2.0, wz + 2.0, poly):
                continue
            cz = wz >> 4
            cls = classify_cell(world, wx, wz, is_chunk_built(cx, cz))
            cell_grid[(gx, gz)] = cls
            counts[cls] = counts.get(cls, 0) + 1
            chunks_in_poly.setdefault((cx, cz), []).append(cls)

    total_cells = len(cell_grid)
    unbuilt_cells = counts.get("unbuilt", 0)
    built_cells = total_cells - unbuilt_cells
    total_chunks = len(chunks_in_poly)
    built_chunks = sum(1 for classes in chunks_in_poly.values() if any(c != "unbuilt" for c in classes))

    stats = {
        "total_cells": total_cells,
        "built_cells": built_cells,
        "unbuilt_cells": unbuilt_cells,
        "built_pct": round((built_cells / total_cells) * 100.0, 2) if total_cells else 0.0,
        "total_chunks": total_chunks,
        "built_chunks": built_chunks,
        "built_chunks_pct": round((built_chunks / total_chunks) * 100.0, 2) if total_chunks else 0.0,
        "breakdown": counts,
    }

    osm_roads = _load_osm_road_index()
    unbuilt_clusters = group_unbuilt_clusters(cell_grid, osm_roads)

    # 2. Carteles y entidades reales
    signs_audit = audit_entities_and_signs(world, quartier)

    # 3. Placas oficiales + NPCs + Multimedia + Licencias
    plaques_audit, proximity_warnings = audit_plaques_and_media(world, quartier, signs_audit["villagers_in_quartier"])
    licenses_text = LICENSES_FILE.read_text(encoding="utf-8") if LICENSES_FILE.is_file() else ""
    licenses_ok = "Wikimedia Commons" in licenses_text and "ODbL 1.0" in licenses_text

    # 4. Guardar mapa e informe
    out_json = QUARTIERS_OUT_DIR / f"q{quartier_code:02d}_{slug}.json"
    out_png = QUARTIERS_OUT_DIR / f"q{quartier_code:02d}_{slug}_coverage.png"

    prev_manual: dict[str, dict[str, Any]] = {}
    if out_json.is_file():
        try:
            old = json.loads(out_json.read_text(encoding="utf-8"))
            for op in old.get("plaques", []):
                prev_manual[str(op.get("title", ""))] = {
                    "hero_3d_status": op.get("hero_3d_status"),
                    "aprobada_usuario": op.get("aprobada_usuario"),
                    "notas": op.get("notas"),
                }
        except Exception:
            pass

    COMPLETE_HERO_IDS = {
        "chatelet",
        "eclairage_public",
        "bouquinistes",
        "pont_neuf",
        "vert_galant",
        "place_ecole",
        "chapelle_saint_eloi",
        "quai_orfevres",
        "saint_eustache",
        "les_halles",
        "bourse_de_commerce",
        "colonne_astrologique",
        "fontaine_innocents",
        "saint_leu_saint_gilles",
        "rue_saint_honore",
        "rue_ferronnerie",
        "caisse_epargne",
        "galerie_vero_dodat",
        "oratoire_du_louvre",
        "hospice_quinze_vingts",
        "banque_de_france",
        "hotel_lully",
        "porte_saint_honore",
        "eglise_saint_roch",
        "mort_de_moliere",
        "olympe_de_gouges",
    }
    for pa in plaques_audit:
        prev = prev_manual.get(str(pa["title"]), {})
        cid = pa["catalog_id"]
        if cid in COMPLETE_HERO_IDS and pa.get("pelle_starck", {}).get("structure_built"):
            auto_status = "complete"
        else:
            auto_status = "pending"
        rank = {"pending": 0, "street_furniture_only": 1, "complete": 2}
        prev_status = prev.get("hero_3d_status") or "pending"
        pa["hero_3d_status"] = auto_status if rank.get(auto_status, 0) >= rank.get(prev_status, 0) else prev_status
        pa["aprobada_usuario"] = bool(prev.get("aprobada_usuario", False))
        if prev.get("notas"):
            pa["notas"] = prev["notas"]

    dossier = {
        "quartier_code": quartier_code,
        "quartier_name": quartier["name"],
        "arrondissement": quartier["arr_label"],
        "audited_at": dt.datetime.now().isoformat(timespec="seconds"),
        "overworld_dir": str(overworld_dir),
        "bounds_mc": {
            "min_x": quartier["min_x"],
            "max_x": quartier["max_x"],
            "min_z": quartier["min_z"],
            "max_z": quartier["max_z"],
        },
        "phase_a_coverage": stats,
        "unbuilt_clusters": unbuilt_clusters,
        "signs_and_entities_audit": {
            "total_text_displays": signs_audit["total_text_displays"],
            "ok_text_displays": signs_audit["ok_text_displays"],
            "issues_3d_count": signs_audit["issues_3d_count"],
            "clipped_count": signs_audit["clipped_count"],
            "front_occluded_count": signs_audit["front_occluded_count"],
            "no_backing_count": signs_audit["no_backing_count"],
            "overhang_count": signs_audit["overhang_count"],
            "embedded_count": signs_audit["embedded_count"],
            "floating_count": signs_audit["floating_count"],
            "sign_issues_3d": signs_audit["sign_issues_3d"],
            "embedded_signs": signs_audit["embedded_signs"],
            "floating_signs": signs_audit["floating_signs"],
            "villager_count": len(signs_audit["villagers_in_quartier"]),
        },
        "proximity_warnings": proximity_warnings,
        "licenses_section_ok": licenses_ok,
        "plaques": plaques_audit,
    }

    if render_map:
        render_coverage_map(out_png, quartier, cell_grid, plaques_audit, signs_audit, stats)
    if save_dossier:
        QUARTIERS_OUT_DIR.mkdir(parents=True, exist_ok=True)
        out_json.write_text(json.dumps(dossier, indent=2, ensure_ascii=False), encoding="utf-8")

    # Resumen legible en consola
    print(f"=== AUDITORÍA QUARTIER {quartier_code:02d}: {quartier['name']} ({quartier['arr_label']}) ===")
    print(
        f"Fase A · Cobertura: {stats['built_pct']:.1f}% celdas 4x4 ({stats['built_cells']}/{stats['total_cells']}) | "
        f"Chunks: {stats['built_chunks']}/{stats['total_chunks']} ({stats['built_chunks_pct']:.1f}%)"
    )
    print(f"Desglose bloques 4x4: {stats['breakdown']}")
    print(f"Zonas sin construir (>=4 celdas): {len(unbuilt_clusters)}")
    for idx, cl in enumerate(unbuilt_clusters[:10], 1):
        print(
            f"  HUECO #{idx}: {cl['cells']} celdas (~{cl['approx_area_blocks2']} m2 MC) "
            f"X=[{cl['min_x']}..{cl['max_x']}] Z=[{cl['min_z']}..{cl['max_z']}] "
            f"OSM={', '.join(cl['nearby_osm_streets']) or '-'}"
        )
    print(
        f"Carteles 3D (text_display): {signs_audit['total_text_displays']} totales | "
        f"OK={signs_audit['ok_text_displays']} | Defectos_3D={signs_audit['issues_3d_count']} "
        f"(Clipped={signs_audit['clipped_count']}, Front={signs_audit['front_occluded_count']}, "
        f"NoBack={signs_audit['no_backing_count']}, Overhang={signs_audit['overhang_count']})"
    )
    for iss in signs_audit["sign_issues_3d"][:25]:
        print(f"  [{','.join(iss['flags'])}] {iss['pos']} yaw={iss['yaw']} -> {iss['text']}")
    if proximity_warnings:
        print("Avisos de proximidad (< 20 bloques):")
        for pw in proximity_warnings:
            print(f"  * {pw['plaque_a']} <-> {pw['plaque_b']}: {pw['distance_blocks']} bloques")
    print(f"Licencias abiertas ATTRIBUTION_LICENSES.md: {'OK' if licenses_ok else 'FALTANTE'}")
    print("Placas oficiales del quartier:")
    for pa in plaques_audit:
        ps_ok = "OK" if pa["pelle_starck"].get("ok") else ("NO" if not pa["pelle_starck"].get("present") else "WARN")
        np_ok = "OK" if pa["npc"].get("ok") else ("NO" if not pa["npc"].get("spawned") else "WARN")
        md_ok = f"{pa['media']['photos']}F/{pa['media']['valid_videos']}V" if pa["media"]["in_catalog"] else "NO"
        print(
            f"  #{pa['index']} {pa['title']} ({pa['mc_pos'][0]}, {pa['mc_pos'][1]}) | "
            f"3D={pa['hero_3d_status']} | Pelle={ps_ok} | NPC={np_ok} | Media={md_ok}"
        )
    if save_dossier:
        print(f"Dossier guardado: {out_json}")
    if render_map:
        print(f"Mapa guardado:    {out_png}")

    return dossier


def run_all_paris_signs_audit(overworld_dir: Path) -> list[dict[str, Any]]:
    world = AnvilWorld(overworld_dir)
    ents = world.iter_entities_in_bbox(-3850, 600, -2500, 400)
    tds = [e for e in ents if e.get("id") == "minecraft:text_display"]
    issues: list[dict[str, Any]] = []
    for e in tds:
        res = audit_single_text_display_3d(world, e)
        if res["flags"]:
            issues.append(res)
    print(f"=== AUDITORÍA 3D GLOBAL DE PLACAS EN TODO PARÍS ({len(tds)} text_display) ===")
    print(f"OK={len(tds) - len(issues)} | Con defectos 3D={len(issues)}")
    for iss in issues:
        print(f"  [{','.join(iss['flags'])}] {iss['pos']} yaw={iss['yaw']} -> {iss['text']}")
    return issues


def main() -> None:
    ap = argparse.ArgumentParser(description="Auditor de barrios (quartiers) de París Monumental")
    ap.add_argument("--quartier", type=int, default=None, help="Código numérico del quartier (1 = Saint-Germain-l'Auxerrois)")
    ap.add_argument("--all-paris-signs", action="store_true", help="Auditar en 3D todos los text_display del mundo construido")
    ap.add_argument("--world", type=Path, default=DEFAULT_OVERWORLD_DIR, help="Ruta a dimensions/minecraft/overworld")
    ap.add_argument("--save-dossier", action="store_true", help="Guardar expediente JSON en paris_notre_dame/quartiers/")
    ap.add_argument("--render-map", action="store_true", help="Generar mapa PNG de cobertura en paris_notre_dame/quartiers/")
    args = ap.parse_args()
    if args.all_paris_signs:
        run_all_paris_signs_audit(args.world)
        if args.quartier is None:
            return
    if args.quartier is None:
        ap.error("Indica --quartier N o --all-paris-signs")
    run_audit(args.quartier, args.world, args.save_dossier, args.render_map)


if __name__ == "__main__":
    main()
