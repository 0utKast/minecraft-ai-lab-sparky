#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Proyecto Villa Costera — Phase 1: Custom 3D Coastal Amphitheater Terrain Sculptor.
Runs in Blender 5.3 headless to generate:
  - villa_costera/villa_costera_terrain.blend (master architectural workspace)
  - villa_costera/villa_costera_terrain.obj + .mtl
  - villa_costera/terrain_plan.json (world heights, zones, and named plot coordinates)
"""

import json
import math
from pathlib import Path

import bmesh
import bpy

CENTER_X = 180
CENTER_Z = -90
GRID_SIZE = 112
HALF = GRID_SIZE // 2
SEA_LEVEL = 62
OUT_DIR = Path(r"c:\proyectos_python\Mods_Minecraft\villa_costera")


def smoothstep(edge0: float, edge1: float, x: float) -> float:
    if edge1 == edge0:
        return 0.0
    t = max(0.0, min(1.0, (x - edge0) / (edge1 - edge0)))
    return t * t * (3.0 - 2.0 * t)


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def value_noise(x: float, z: float, seed: int = 42) -> float:
    """Deterministic smooth 2D value noise in [-1, 1]."""
    def hash2(ix: int, iz: int) -> float:
        n = (ix * 374761393 + iz * 668265263 + seed * 1442695041) & 0x7FFFFFFF
        n = (n ^ (n >> 13)) * 1274126177
        n = n ^ (n >> 16)
        return ((n & 0xFFFF) / 32767.5) - 1.0

    ix = math.floor(x)
    iz = math.floor(z)
    fx = x - ix
    fz = z - iz
    ux = fx * fx * (3.0 - 2.0 * fx)
    uz = fz * fz * (3.0 - 2.0 * fz)

    v00 = hash2(ix, iz)
    v10 = hash2(ix + 1, iz)
    v01 = hash2(ix, iz + 1)
    v11 = hash2(ix + 1, iz + 1)
    return lerp(lerp(v00, v10, ux), lerp(v01, v11, ux), uz)


def fbm(x: float, z: float, seed: int = 42) -> float:
    total = 0.0
    amp = 0.55
    freq = 1.0
    for octave in range(4):
        total += amp * value_noise(x * freq, z * freq, seed + octave * 31)
        amp *= 0.5
        freq *= 2.05
    return total


def evaluate_column(dx: float, dz: float) -> tuple[int, str]:
    """Computes sculpted height and urban zone at local offset (dx, dz) around (CENTER_X, CENTER_Z)."""
    n_low = fbm(dx * 0.045, dz * 0.045, seed=101)
    n_med = fbm(dx * 0.11, dz * 0.11, seed=202)
    angle = math.atan2(dz, dx)

    # Organic peninsula silhouette with two southern arms embracing the bay
    arm_boost = 0.0
    if dz > 0:
        if dx < -8:
            arm_boost = 8.0 * math.exp(-((dx + 27.0) ** 2) / 140.0)
        elif dx > 8:
            arm_boost = 8.0 * math.exp(-((dx - 28.0) ** 2) / 140.0)

    r_eff = math.hypot(dx * 0.96, (dz + 4.0) * 1.02) - arm_boost - n_low * 5.0 - 2.0 * math.sin(angle * 3.0)

    # Base island profile descending organically into the surrounding ocean
    island_mask = 1.0 - smoothstep(32.0, 52.0, r_eff)
    north_rise = 12.0 * smoothstep(-2.0, -38.0, dz) * (1.0 - smoothstep(30.0, 48.0, abs(dx)))
    base_h = lerp(55.5, 65.5 + north_rise + n_low * 5.0 + n_med * 2.2, island_mask)

    # 1. Crescent Harbor Bay carved in South center, opening straight to ocean
    bay_dx = dx - 1.0 + n_low * 2.5
    bay_dz = dz - 17.0
    bay_dist = math.hypot(bay_dx / 16.5, bay_dz / 17.0)
    if dz > 2.0:
        south_open = smoothstep(2.0, 12.0, dz) * (1.0 - smoothstep(14.0, 22.0, abs(dx - 1.0)))
    else:
        south_open = 0.0
    bay_mask = max(1.0 - smoothstep(0.62, 1.08, bay_dist), south_open * 0.85)
    harbor_depth = 56.0 + n_med * 1.2
    h = lerp(base_h, harbor_depth, bay_mask)

    # 2. Cabo del Faro (West headland overlooking harbor entrance)
    faro_d = math.hypot((dx + 27.5) / 9.5, (dz - 17.5) / 9.5)
    faro_m = 1.0 - smoothstep(0.42, 1.02, faro_d)
    h = lerp(h, 74.0 + n_med * 0.6 * (1.0 - faro_m), faro_m)

    # 3. Punta del Muelle (East natural stone breakwater arm)
    east_d = math.hypot((dx - 28.5) / 9.0, (dz - 14.5) / 9.0)
    east_m = 1.0 - smoothstep(0.40, 1.02, east_d)
    h = lerp(h, 68.0 + n_med * 0.8 * (1.0 - east_m), east_m)

    # 4. Sandy Cove Beach (West bay shore, crescent hugging the water)
    beach_d = math.hypot((dx + 13.5) / 8.5, (dz - 9.0) / 8.0) + n_med * 0.08
    beach_m = 1.0 - smoothstep(0.45, 1.05, beach_d)
    beach_target = lerp(64.0, 61.5, smoothstep(-16.0, -7.0, dx) * 0.5 + smoothstep(4.0, 13.0, dz) * 0.5)
    h = lerp(h, beach_target, beach_m * 0.92)

    # 5. Waterfront Quay / Paseo Marítimo (rounded organic curve meeting the bay)
    quay_d = ((abs(dx - 8.0) / 15.0) ** 4 + (abs(dz - 1.5) / 6.2) ** 4) ** 0.25 + n_med * 0.06
    quay_m = 1.0 - smoothstep(0.68, 1.08, quay_d)
    h = lerp(h, 64.0, quay_m)

    # 6. Mid-Town Amphitheater Terraces (Barrio Oeste & Barrio Este - soft rounded terraces)
    west_d = math.hypot((dx + 20.0) / 10.5, (dz + 12.0) / 8.8) + n_med * 0.07
    west_m = 1.0 - smoothstep(0.60, 1.06, west_d)
    h = lerp(h, 69.0, west_m)

    east_town_d = math.hypot((dx - 22.0) / 10.5, (dz + 12.0) / 8.8) + n_med * 0.07
    east_town_m = 1.0 - smoothstep(0.60, 1.06, east_town_d)
    h = lerp(h, 69.0, east_town_m)

    # Gentle central grand ramp/stair slope connecting Quay (z=1, y=64) to Plaza Mayor (z=-14, y=75)
    if -14.0 <= dz <= -4.0 and abs(dx - 1.0) <= 6.5:
        ramp_t = smoothstep(-4.0, -14.0, dz)
        ramp_m = 1.0 - smoothstep(3.5, 6.4, abs(dx - 1.0))
        h = lerp(h, lerp(64.5, 75.0, ramp_t), ramp_m * 0.9)

    # 7. Plaza Mayor / Acropolis Plateau (rounded superellipse acropolis, Y=75)
    plaza_d = ((abs(dx) / 15.0) ** 4 + (abs(dz + 22.5) / 9.0) ** 4) ** 0.25 + n_med * 0.05
    plaza_m = 1.0 - smoothstep(0.68, 1.08, plaza_d)
    h = lerp(h, 75.0, plaza_m)

    # 8. Northern Coastal Ridge (dramatic scenic backdrop, dz=-47..-33)
    ridge_d = math.hypot(dx / 30.0, (dz + 39.0) / 9.0)
    ridge_m = (1.0 - smoothstep(0.35, 1.05, ridge_d)) * (1.0 - plaza_m)
    ridge_target = 85.0 + n_low * 6.5 + n_med * 3.0
    h = lerp(h, ridge_target, ridge_m * 0.78)

    # Ensure outer perimeter tapers smoothly back to untouched sea bottom
    outer_falloff = smoothstep(47.0, 54.5, math.hypot(dx, dz))
    h = lerp(h, 55.5, outer_falloff)

    final_h = int(round(h))

    # Assign semantic urban zone
    if final_h < SEA_LEVEL:
        zone = "sea_water"
    elif beach_m > 0.45 and final_h <= 64:
        zone = "sand_beach"
    elif plaza_m > 0.72:
        zone = "plaza_acropolis"
    elif faro_m > 0.55:
        zone = "faro_headland"
    elif quay_m > 0.65:
        zone = "harbor_quay"
    elif west_m > 0.62 or east_town_m > 0.62:
        zone = "town_terrace"
    elif ridge_m > 0.35:
        zone = "north_ridge"
    else:
        zone = "coastal_slope"

    return final_h, zone


def make_mat(name: str, rgba: tuple[float, float, float]):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (rgba[0], rgba[1], rgba[2], 1.0)
    return mat


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    origin_x = CENTER_X - HALF
    origin_z = CENTER_Z - HALF

    heights: list[list[int]] = []
    zones: list[list[str]] = []

    for iz in range(GRID_SIZE):
        h_row: list[int] = []
        z_row: list[str] = []
        dz = iz - HALF
        for ix in range(GRID_SIZE):
            dx = ix - HALF
            fh, zn = evaluate_column(float(dx), float(dz))
            h_row.append(fh)
            z_row.append(zn)
        heights.append(h_row)
        zones.append(z_row)

    # Build real Blender 3D terrain mesh with zone materials
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)

    mats = {
        "sea_water": make_mat("mc_light_blue_concrete", (0.14, 0.42, 0.78)),
        "sand_beach": make_mat("mc_sand", (0.88, 0.80, 0.54)),
        "plaza_acropolis": make_mat("mc_polished_andesite", (0.58, 0.59, 0.58)),
        "harbor_quay": make_mat("mc_cobblestone", (0.48, 0.48, 0.49)),
        "faro_headland": make_mat("mc_stone_bricks", (0.45, 0.47, 0.44)),
        "town_terrace": make_mat("mc_moss_block", (0.36, 0.58, 0.28)),
        "north_ridge": make_mat("mc_green_concrete", (0.24, 0.46, 0.22)),
        "coastal_slope": make_mat("mc_grass_block", (0.34, 0.62, 0.26)),
    }
    mat_names = list(mats.keys())
    mat_idx = {k: i for i, k in enumerate(mat_names)}

    mesh = bpy.data.meshes.new("VillaCosteraTerrainMesh")
    bm = bmesh.new()
    grid_verts: list[list[bmesh.types.BMVert]] = []
    for iz in range(GRID_SIZE):
        row = []
        for ix in range(GRID_SIZE):
            dx = ix - HALF
            dz = iz - HALF
            y_vis = max(SEA_LEVEL, heights[iz][ix]) - SEA_LEVEL
            # Blender Z-up -> (dx, -dz, y_vis) so export Y-up gives exact Minecraft coords
            row.append(bm.verts.new((float(dx), float(-dz), float(y_vis))))
        grid_verts.append(row)

    for iz in range(GRID_SIZE - 1):
        for ix in range(GRID_SIZE - 1):
            v00 = grid_verts[iz][ix]
            v10 = grid_verts[iz][ix + 1]
            v11 = grid_verts[iz + 1][ix + 1]
            v01 = grid_verts[iz + 1][ix]
            f = bm.faces.new((v00, v10, v11, v01))
            f.material_index = mat_idx.get(zones[iz][ix], 0)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()

    terrain_obj = bpy.data.objects.new("VillaCosteraTerrain", mesh)
    for k in mat_names:
        terrain_obj.data.materials.append(mats[k])
    bpy.context.collection.objects.link(terrain_obj)

    blend_path = OUT_DIR / "villa_costera_terrain.blend"
    obj_path = OUT_DIR / "villa_costera_terrain.obj"
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.wm.obj_export(
        filepath=str(obj_path),
        export_selected_objects=True,
        export_materials=True,
        export_triangulated_mesh=True,
        up_axis="Y",
        forward_axis="NEGATIVE_Z",
    )

    plan_doc = {
        "center_x": CENTER_X,
        "center_z": CENTER_Z,
        "origin_x": origin_x,
        "origin_z": origin_z,
        "size": GRID_SIZE,
        "sea_level": SEA_LEVEL,
        "landmarks": {
            "PLAZA_MAYOR": {"x": CENTER_X, "y": 75, "z": CENTER_Z - 22, "desc": "Explanada central alta (27x17, Y=75)"},
            "IGLESIA": {"x": CENTER_X - 8, "y": 75, "z": CENTER_Z - 26, "desc": "Solar Iglesia Costera frente a Plaza Mayor"},
            "AYUNTAMIENTO": {"x": CENTER_X + 8, "y": 75, "z": CENTER_Z - 26, "desc": "Solar Ayuntamiento frente a Plaza Mayor"},
            "FARO": {"x": CENTER_X - 27, "y": 74, "z": CENTER_Z + 17, "desc": "Cabo del Faro occidental (Y=74)"},
            "PUNTA_MUELLE": {"x": CENTER_X + 28, "y": 68, "z": CENTER_Z + 14, "desc": "Espigón rocoso oriental"},
            "PUERTO": {"x": CENTER_X + 8, "y": 64, "z": CENTER_Z + 2, "desc": "Paseo Marítimo y muelles del puerto (Y=64)"},
            "PLAYA": {"x": CENTER_X - 13, "y": 63, "z": CENTER_Z + 9, "desc": "Cala de arena dorada"},
            "BARRIO_OESTE": {"x": CENTER_X - 20, "y": 69, "z": CENTER_Z - 12, "desc": "Terraza residencial oeste (Y=69)"},
            "BARRIO_ESTE": {"x": CENTER_X + 22, "y": 69, "z": CENTER_Z - 12, "desc": "Terraza residencial este (Y=69)"},
        },
        "heights": heights,
        "zones": zones,
    }
    plan_path = OUT_DIR / "terrain_plan.json"
    plan_path.write_text(json.dumps(plan_doc), encoding="utf-8")
    print(f"GENERATED_VILLA_COSTERA: blend={blend_path} obj={obj_path} plan={plan_path}")


if __name__ == "__main__":
    main()
