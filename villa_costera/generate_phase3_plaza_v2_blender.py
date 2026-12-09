#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Proyecto Villa Costera — Fase 3 v2: Gran Plaza Mayor Abierta en U en Blender 5.3.

Diseña 4 activos con portadas y soportales realmente transitables (paso plano al nivel
de la plaza, sin losas que bloqueen) y orientación hacia el centro de la Gran Plaza:
  1. iglesia_costera_v2.obj      (altura 30 -> 31b, rotada +90° -> mira al Este +X)
  2. ayuntamiento_costero_v2.obj (altura 21 -> 22b, sin rotar  -> mira al Sur +Z)
  3. lonja_porticada.obj         (altura 13 -> 14b, rotada -90° -> mira al Oeste -X)
  4. fuente_plaza_v2.obj         (altura 6  -> 7b,  bordillo bajo 1b + agua + astrolabio)

Guarda también villa_costera_phase3_v2_scene.blend.
"""

from __future__ import annotations

import math
from pathlib import Path
import bpy
import bmesh
from mathutils import Euler, Matrix, Vector

OUT_DIR = Path(r"c:\proyectos_python\Mods_Minecraft\villa_costera")
MODELS_DIR = OUT_DIR / "models"
MODELS_DIR.mkdir(parents=True, exist_ok=True)


def clear_scene() -> None:
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for mesh in list(bpy.data.meshes):
        bpy.data.meshes.remove(mesh, do_unlink=True)
    for mat in list(bpy.data.materials):
        bpy.data.materials.remove(mat, do_unlink=True)


_PALETTE_RGBA: dict[str, tuple[float, float, float, float]] = {
    "mc_stone_bricks": (0.48, 0.48, 0.49, 1.0),
    "mc_deepslate_bricks": (0.26, 0.27, 0.29, 1.0),
    "mc_polished_andesite": (0.55, 0.56, 0.56, 1.0),
    "mc_white_concrete": (0.87, 0.89, 0.90, 1.0),
    "mc_quartz_block": (0.93, 0.91, 0.87, 1.0),
    "mc_smooth_sandstone": (0.86, 0.79, 0.62, 1.0),
    "mc_terracotta": (0.60, 0.36, 0.26, 1.0),
    "mc_red_concrete": (0.66, 0.14, 0.14, 1.0),
    "mc_oak_planks": (0.64, 0.51, 0.30, 1.0),
    "mc_spruce_planks": (0.45, 0.33, 0.19, 1.0),
    "mc_dark_oak_planks": (0.27, 0.18, 0.10, 1.0),
    "mc_oxidized_copper": (0.31, 0.64, 0.52, 1.0),
    "mc_gold_block": (0.96, 0.80, 0.22, 1.0),
    "mc_sea_lantern": (0.72, 0.92, 0.89, 1.0),
    "mc_glowstone": (0.95, 0.74, 0.34, 1.0),
    "mc_light_blue_stained_glass": (0.45, 0.76, 0.95, 1.0),
}


def get_mat(name: str) -> bpy.types.Material:
    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    rgba = _PALETTE_RGBA.get(name, (0.6, 0.6, 0.6, 1.0))
    if bsdf is not None:
        bsdf.inputs["Base Color"].default_value = rgba
        if name in ("mc_sea_lantern", "mc_glowstone") and "Emission Color" in bsdf.inputs:
            bsdf.inputs["Emission Color"].default_value = rgba
            bsdf.inputs["Emission Strength"].default_value = 3.5
        elif "copper" in name or "gold" in name:
            bsdf.inputs["Metallic"].default_value = 0.75
            bsdf.inputs["Roughness"].default_value = 0.35
        elif name == "mc_light_blue_stained_glass":
            bsdf.inputs["Roughness"].default_value = 0.12
            if "Alpha" in bsdf.inputs:
                bsdf.inputs["Alpha"].default_value = 0.55
    return mat


def make_obj_from_bm(name: str, bm: bmesh.types.BMesh, mat_name: str) -> bpy.types.Object:
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.data.materials.append(get_mat(mat_name))
    return obj


def add_lofted_rings(bm: bmesh.types.BMesh, rings: list[list[Vector]], cap_bottom: bool = True, cap_top: bool = True) -> None:
    n_seg = len(rings[0])
    v_rings = [[bm.verts.new(pt) for pt in ring] for ring in rings]
    for r_idx in range(len(v_rings) - 1):
        r0 = v_rings[r_idx]
        r1 = v_rings[r_idx + 1]
        for i in range(n_seg):
            j = (i + 1) % n_seg
            bm.faces.new((r0[i], r0[j], r1[j], r1[i]))
    if cap_bottom and len(v_rings[0]) >= 3:
        bm.faces.new(list(reversed(v_rings[0])))
    if cap_top and len(v_rings[-1]) >= 3:
        bm.faces.new(v_rings[-1])


def add_box(bm: bmesh.types.BMesh, center: Vector, size: Vector, rot_euler: tuple[float, float, float] = (0.0, 0.0, 0.0)) -> None:
    mat = Matrix.Translation(center) @ Euler(rot_euler, "XYZ").to_matrix().to_4x4() @ Matrix.Diagonal((size.x, size.y, size.z, 1.0))
    bmesh.ops.create_cube(bm, size=1.0, matrix=mat)


def add_cylinder_segment(bm: bmesh.types.BMesh, p0: Vector, p1: Vector, r0: float, r1: float, segs: int = 12) -> None:
    vec = p1 - p0
    if vec.length < 1e-5:
        return
    z_axis = vec.normalized()
    up = Vector((0.0, 0.0, 1.0)) if abs(z_axis.z) < 0.9 else Vector((1.0, 0.0, 0.0))
    x_axis = up.cross(z_axis).normalized()
    y_axis = z_axis.cross(x_axis).normalized()
    rings = []
    for t, r in ((0.0, r0), (1.0, r1)):
        c = p0.lerp(p1, t)
        rings.append([c + (x_axis * math.cos(2 * math.pi * k / segs) + y_axis * math.sin(2 * math.pi * k / segs)) * r for k in range(segs)])
    add_lofted_rings(bm, rings, cap_bottom=True, cap_top=True)


def add_arch_span_x(
    bm: bmesh.types.BMesh,
    cx: float,
    cy: float,
    z_spring: float,
    radius_x: float,
    radius_z: float,
    depth_y: float,
    thickness: float,
    segs: int = 12,
) -> None:
    for i in range(segs):
        a0 = math.pi * i / segs
        a1 = math.pi * (i + 1) / segs
        am = 0.5 * (a0 + a1)
        px = cx + (radius_x + thickness * 0.5) * math.cos(am)
        pz = z_spring + (radius_z + thickness * 0.5) * math.sin(am)
        dx = abs(math.cos(a1) - math.cos(a0)) * radius_x + thickness * 0.7
        dz = abs(math.sin(a1) - math.sin(a0)) * radius_z + thickness * 0.7
        span = max(dx, dz, 0.9)
        tilt = math.atan2(radius_z * math.cos(am), -radius_x * math.sin(am))
        add_box(bm, Vector((px, cy, pz)), Vector((span, depth_y, thickness)), (0.0, tilt, 0.0))


def rotate_objects(objs: list[bpy.types.Object], angle_deg_z: float) -> None:
    rot = Matrix.Rotation(math.radians(angle_deg_z), 4, "Z")
    for obj in objs:
        obj.data.transform(rot)


def export_group_obj(objs: list[bpy.types.Object], filename: str) -> Path:
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objs:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    out_path = MODELS_DIR / filename
    bpy.ops.wm.obj_export(
        filepath=str(out_path),
        export_selected_objects=True,
        export_materials=True,
        export_uv=False,
        export_triangulated_mesh=True,
        up_axis="Y",
        forward_axis="NEGATIVE_Z",
    )
    return out_path


# ---------------------------------------------------------------------------
# 1. Iglesia Costera v2 (altura 30 -> 31b, rotada +90° -> fachada mira al Este +X)
# ---------------------------------------------------------------------------

def build_iglesia_v2() -> list[bpy.types.Object]:
    objs: list[bpy.types.Object] = []

    # 1. Muros blancos de la nave (dejando portal abierto central x = -1.6..+1.6, z = 0..4.5!)
    bm_white = bmesh.new()
    add_box(bm_white, Vector((-4.8, -0.5, 7.0)), Vector((1.2, 9.8, 8.2)))
    add_box(bm_white, Vector((4.8, -0.5, 7.0)), Vector((1.2, 9.8, 8.2)))
    # Fachada principal (-Y) por encima y a los lados del vano abierto x=-1.6..+1.6
    add_box(bm_white, Vector((0.0, -5.4, 9.8)), Vector((10.6, 1.1, 7.2)))
    add_box(bm_white, Vector((-3.6, -5.4, 4.4)), Vector((3.4, 1.1, 2.8)))
    add_box(bm_white, Vector((3.6, -5.4, 4.4)), Vector((3.4, 1.1, 2.8)))
    # Ábside trasero hueco en muro curvo (+Y)
    for k in range(9):
        a = math.pi * k / 8.0
        px, py = 4.2 * math.cos(a), 4.0 + 3.6 * math.sin(a)
        add_box(bm_white, Vector((px, py, 6.8)), Vector((1.4, 1.4, 7.6)), (0.0, 0.0, a))
    # Fuste campanario en esquina (-4.6, -4.5)
    add_cylinder_segment(bm_white, Vector((-4.6, -4.5, 7.5)), Vector((-4.6, -4.5, 19.0)), 2.25, 1.85, segs=8)
    objs.append(make_obj_from_bm("Igv2_01_MurosBlancos", bm_white, "mc_white_concrete"))

    # 2. Zócalo de sillería (abierto en portada x=-1.6..+1.6!) + campanario abierto + archivolt
    bm_stone = bmesh.new()
    add_box(bm_stone, Vector((-4.9, -0.5, 1.5)), Vector((1.5, 10.2, 3.0)))
    add_box(bm_stone, Vector((4.9, -0.5, 1.5)), Vector((1.5, 10.2, 3.0)))
    add_box(bm_stone, Vector((-3.6, -5.5, 1.5)), Vector((3.4, 1.3, 3.0)))
    add_box(bm_stone, Vector((3.6, -5.5, 1.5)), Vector((3.4, 1.3, 3.0)))
    for k in range(9):
        a = math.pi * k / 8.0
        px, py = 4.35 * math.cos(a), 4.0 + 3.7 * math.sin(a)
        add_box(bm_stone, Vector((px, py, 1.5)), Vector((1.5, 1.5, 3.0)), (0.0, 0.0, a))
    add_cylinder_segment(bm_stone, Vector((-4.6, -4.5, 0.0)), Vector((-4.6, -4.5, 7.8)), 2.55, 2.30, segs=8)
    for dx in (-1.3, 1.3):
        for dy in (-1.3, 1.3):
            add_box(bm_stone, Vector((-4.6 + dx, -4.5 + dy, 21.6)), Vector((0.9, 0.9, 4.8)))
    add_cylinder_segment(bm_stone, Vector((-4.6, -4.5, 23.6)), Vector((-4.6, -4.5, 24.4)), 2.4, 2.5, segs=8)
    add_arch_span_x(bm_stone, 0.0, -5.8, 3.8, 1.7, 2.1, 1.2, 0.9, segs=12)
    objs.append(make_obj_from_bm("Igv2_02_Silleria", bm_stone, "mc_stone_bricks"))

    # 3. Contrafuertes en talud + aro del rosetón
    bm_deep = bmesh.new()
    for yy in (-2.5, 0.4, 3.2):
        for sx in (-1.0, 1.0):
            add_cylinder_segment(bm_deep, Vector((sx * 5.7, yy, 0.0)), Vector((sx * 5.1, yy, 10.6)), 0.65, 0.42, segs=6)
    for ang_deg in (45, 135, 225, 315):
        a = math.radians(ang_deg)
        c = Vector((-4.6, -4.5, 0.0))
        add_cylinder_segment(bm_deep, c + Vector((2.7 * math.cos(a), 2.7 * math.sin(a), 0.0)), c + Vector((2.1 * math.cos(a), 2.1 * math.sin(a), 8.2)), 0.55, 0.35, segs=6)
    add_cylinder_segment(bm_deep, Vector((-4.6, -4.5, 18.6)), Vector((-4.6, -4.5, 19.3)), 1.9, 2.5, segs=8)
    for k in range(16):
        a = 2.0 * math.pi * k / 16.0
        add_box(bm_deep, Vector((2.2 * math.cos(a), -5.95, 10.6 + 2.2 * math.sin(a))), Vector((0.7, 0.8, 0.7)))
    objs.append(make_obj_from_bm("Igv2_03_Pizarra", bm_deep, "mc_deepslate_bricks"))

    # 4. Pilastras y frontón de cuarzo + hojas de puerta abiertas a los lados del vano
    bm_qz = bmesh.new()
    for sx in (-1.0, 1.0):
        add_box(bm_qz, Vector((sx * 5.1, -5.5, 8.0)), Vector((0.9, 1.1, 9.8)))
    add_arch_span_x(bm_qz, 0.0, -5.5, 12.0, 4.7, 3.1, 1.05, 0.95, segs=14)
    objs.append(make_obj_from_bm("Igv2_04_Cuarzo", bm_qz, "mc_quartz_block"))

    bm_door = bmesh.new()
    add_box(bm_door, Vector((-1.95, -5.3, 2.1)), Vector((0.45, 0.95, 4.0)))
    add_box(bm_door, Vector((1.95, -5.3, 2.1)), Vector((0.45, 0.95, 4.0)))
    objs.append(make_obj_from_bm("Igv2_05_HojasPuertaAbiertas", bm_door, "mc_dark_oak_planks"))

    # 5. Bóveda de cañón en terracota + cubierta ábside
    bm_roof = bmesh.new()
    n_arc = 14
    rings_roof = []
    for yy in (-5.7, -3.2, -0.7, 1.8, 4.2):
        ring = []
        for i in range(n_arc + 1):
            a = math.pi * i / n_arc
            ring.append(Vector((-5.5 * math.cos(a), yy, 10.5 + 5.0 * math.sin(a))))
        for i in range(n_arc, -1, -1):
            a = math.pi * i / n_arc
            ring.append(Vector((-4.5 * math.cos(a), yy, 10.3 + 4.1 * math.sin(a))))
        rings_roof.append(ring)
    add_lofted_rings(bm_roof, rings_roof, cap_bottom=True, cap_top=True)
    add_cylinder_segment(bm_roof, Vector((0.0, 4.0, 10.4)), Vector((0.0, 4.0, 13.8)), 4.4, 0.45, segs=16)
    objs.append(make_obj_from_bm("Igv2_06_BovedaTerracota", bm_roof, "mc_terracotta"))

    # 6. Rosetón, vidrieras, cúpulas cobre oxidado, luces y campana/cruz oro
    bm_glass = bmesh.new()
    add_cylinder_segment(bm_glass, Vector((0.0, -6.2, 10.6)), Vector((0.0, -5.6, 10.6)), 1.65, 1.65, segs=12)
    for yy in (-1.2, 1.6):
        for sx in (-4.9, 4.9):
            add_box(bm_glass, Vector((sx, yy, 6.8)), Vector((1.1, 1.2, 3.2)))
    objs.append(make_obj_from_bm("Igv2_07_Vidrieras", bm_glass, "mc_light_blue_stained_glass"))

    bm_red = bmesh.new()
    for k in range(6):
        a = 2.0 * math.pi * k / 6.0
        add_box(bm_red, Vector((1.25 * math.cos(a), -5.98, 10.6 + 1.25 * math.sin(a))), Vector((0.5, 0.6, 0.5)))
    objs.append(make_obj_from_bm("Igv2_08_RosetonRojo", bm_red, "mc_red_concrete"))

    bm_cop = bmesh.new()
    c_rings = []
    for k in range(8):
        t = k / 7.0
        z = 14.8 + t * 4.0
        r = max(0.25, 2.3 * math.cos(t * math.pi * 0.46))
        c_rings.append([Vector((r * math.cos(2 * math.pi * s / 12), 0.4 + r * math.sin(2 * math.pi * s / 12), z)) for s in range(12)])
    add_lofted_rings(bm_cop, c_rings)
    s_rings = []
    for k in range(10):
        t = k / 9.0
        z = 24.3 + t * 4.3
        r = (2.1 + 0.35 * math.sin((t / 0.35) * math.pi)) if t < 0.35 else max(0.20, 2.1 * ((1.0 - (t - 0.35) / 0.65) ** 0.85))
        s_rings.append([Vector((-4.6 + r * math.cos(2 * math.pi * s / 12), -4.5 + r * math.sin(2 * math.pi * s / 12), z)) for s in range(12)])
    add_lofted_rings(bm_cop, s_rings)
    objs.append(make_obj_from_bm("Igv2_09_CupulasCobre", bm_cop, "mc_oxidized_copper"))

    bm_glow = bmesh.new()
    add_box(bm_glow, Vector((0.0, -5.6, 10.6)), Vector((1.1, 0.7, 1.1)))
    add_box(bm_glow, Vector((-2.4, -5.9, 3.2)), Vector((0.6, 0.6, 0.7)))
    add_box(bm_glow, Vector((2.4, -5.9, 3.2)), Vector((0.6, 0.6, 0.7)))
    add_box(bm_glow, Vector((0.0, 0.5, 6.2)), Vector((1.8, 3.6, 0.8)))
    objs.append(make_obj_from_bm("Igv2_10_Luces", bm_glow, "mc_glowstone"))

    bm_gold = bmesh.new()
    add_cylinder_segment(bm_gold, Vector((-4.6, -4.5, 20.9)), Vector((-4.6, -4.5, 22.5)), 0.85, 0.45, segs=8)
    add_cylinder_segment(bm_gold, Vector((-4.6, -4.5, 28.4)), Vector((-4.6, -4.5, 30.0)), 0.35, 0.20, segs=6)
    add_box(bm_gold, Vector((-4.6, -4.5, 29.4)), Vector((1.3, 0.35, 0.35)))
    add_cylinder_segment(bm_gold, Vector((0.0, 0.4, 18.6)), Vector((0.0, 0.4, 20.2)), 0.28, 0.15, segs=6)
    objs.append(make_obj_from_bm("Igv2_11_Oro", bm_gold, "mc_gold_block"))

    rotate_objects(objs, 90.0)  # Fachada principal (-Y) pasa a +X (Este, mirando a la Plaza)
    return objs


# ---------------------------------------------------------------------------
# 2. Ayuntamiento Costero v2 (altura 21 -> 22b, soportal pasante abierto al Sur +Z)
# ---------------------------------------------------------------------------

def build_ayuntamiento_v2() -> list[bpy.types.Object]:
    objs: list[bpy.types.Object] = []

    # 1. Soportales totalmente abiertos al paso (SIN losa de suelo que tape!)
    bm_stone = bmesh.new()
    for px in (-6.5, -2.2, 2.2, 6.5):
        add_box(bm_stone, Vector((px, -4.8, 2.4)), Vector((1.15, 1.15, 4.6)))
    for ax in (-4.35, 0.0, 4.35):
        add_arch_span_x(bm_stone, ax, -4.8, 3.0, 1.55, 1.45, 1.1, 0.85, segs=10)
    # Laterales y muro trasero del edificio (retranqueados dejando galería abierta y = -4.8..-1.8)
    add_box(bm_stone, Vector((0.0, 4.8, 2.4)), Vector((14.0, 1.1, 4.8)))
    add_box(bm_stone, Vector((-6.5, 0.2, 2.4)), Vector((1.15, 9.2, 4.8)))
    add_box(bm_stone, Vector((6.5, 0.2, 2.4)), Vector((1.15, 9.2, 4.8)))
    # Dintel sobre puerta interior abierta (x=-1.5..+1.5, z=0..3.8 libre para entrar al vestíbulo!)
    add_box(bm_stone, Vector((0.0, -1.8, 4.3)), Vector((3.4, 1.0, 1.0)))
    objs.append(make_obj_from_bm("Ayv2_01_SoportalesPiedra", bm_stone, "mc_stone_bricks"))

    # 2. Muros retranqueados del soportal (con contraste arenisca) y planta noble hueca con luz interior
    bm_sand = bmesh.new()
    add_box(bm_sand, Vector((-4.1, -1.8, 2.4)), Vector((4.8, 1.0, 4.8)))
    add_box(bm_sand, Vector((4.1, -1.8, 2.4)), Vector((4.8, 1.0, 4.8)))
    # Planta noble (z = 4.8..10.6)
    add_box(bm_sand, Vector((0.0, -4.8, 7.7)), Vector((13.4, 1.1, 5.6)))
    add_box(bm_sand, Vector((0.0, 4.8, 7.7)), Vector((13.4, 1.1, 5.6)))
    add_box(bm_sand, Vector((-6.4, 0.0, 7.7)), Vector((1.1, 9.6, 5.6)))
    add_box(bm_sand, Vector((6.4, 0.0, 7.7)), Vector((1.1, 9.6, 5.6)))
    add_box(bm_sand, Vector((0.0, 0.0, 5.1)), Vector((13.0, 9.6, 0.6)))
    objs.append(make_obj_from_bm("Ayv2_02_Arenisca", bm_sand, "mc_smooth_sandstone"))

    bm_white = bmesh.new()
    for px in (-6.5, -2.2, 2.2, 6.5):
        add_box(bm_white, Vector((px, -5.0, 7.7)), Vector((0.95, 0.85, 5.6)))
    add_box(bm_white, Vector((0.0, 0.0, 4.9)), Vector((14.2, 10.6, 0.65)))
    add_box(bm_white, Vector((0.0, 0.0, 10.5)), Vector((14.4, 10.8, 0.7)))
    add_box(bm_white, Vector((0.0, -1.5, 16.0)), Vector((3.8, 3.8, 4.4)))
    objs.append(make_obj_from_bm("Ayv2_03_PilastrasBlancas", bm_white, "mc_white_concrete"))

    bm_deep = bmesh.new()
    rings = []
    for k in range(7):
        t = k / 6.0
        z = 10.7 + t * 3.7
        curve = 1.0 - 0.34 * (t ** 0.72)
        hx, hy = 7.4 * curve, 5.6 * curve
        rings.append([Vector((-hx, -hy, z)), Vector((hx, -hy, z)), Vector((hx, hy, z)), Vector((-hx, hy, z))])
    add_lofted_rings(bm_deep, rings, cap_bottom=True, cap_top=True)
    for px in (-6.5, 6.5):
        add_box(bm_deep, Vector((px, -4.8, 0.55)), Vector((1.35, 1.35, 1.1)))
    objs.append(make_obj_from_bm("Ayv2_04_Mansarda", bm_deep, "mc_deepslate_bricks"))

    bm_wood = bmesh.new()
    add_box(bm_wood, Vector((0.0, -6.0, 5.2)), Vector((6.2, 2.0, 0.55)))
    add_box(bm_wood, Vector((0.0, -6.8, 5.9)), Vector((6.2, 0.45, 0.95)))
    add_box(bm_wood, Vector((-2.9, -6.0, 5.9)), Vector((0.45, 2.0, 0.95)))
    add_box(bm_wood, Vector((2.9, -6.0, 5.9)), Vector((0.45, 2.0, 0.95)))
    objs.append(make_obj_from_bm("Ayv2_05_Balcon", bm_wood, "mc_dark_oak_planks"))

    bm_glass = bmesh.new()
    for wx in (-4.3, 0.0, 4.3):
        add_box(bm_glass, Vector((wx, -5.2, 7.8)), Vector((1.8, 0.65, 3.0)))
    objs.append(make_obj_from_bm("Ayv2_06_Ventanales", bm_glass, "mc_light_blue_stained_glass"))

    bm_cop = bmesh.new()
    add_box(bm_cop, Vector((0.0, 0.0, 14.3)), Vector((10.2, 7.6, 0.55)))
    c_rings = []
    for k in range(8):
        t = k / 7.0
        z = 18.1 + t * 2.1
        r = max(0.25, 2.25 * math.cos(t * math.pi * 0.46))
        c_rings.append([Vector((r * math.cos(2 * math.pi * s / 10), -1.5 + r * math.sin(2 * math.pi * s / 10), z)) for s in range(10)])
    add_lofted_rings(bm_cop, c_rings)
    objs.append(make_obj_from_bm("Ayv2_07_CupulaCobre", bm_cop, "mc_oxidized_copper"))

    bm_sea = bmesh.new()
    add_cylinder_segment(bm_sea, Vector((0.0, -3.45, 16.3)), Vector((0.0, -2.85, 16.3)), 1.0, 1.0, segs=12)
    objs.append(make_obj_from_bm("Ayv2_08_EsferaReloj", bm_sea, "mc_sea_lantern"))

    bm_glow = bmesh.new()
    for ax in (-4.35, 0.0, 4.35):
        add_box(bm_glow, Vector((ax, -3.2, 4.4)), Vector((0.7, 0.7, 0.7)))
    add_box(bm_glow, Vector((0.0, 1.2, 4.2)), Vector((1.6, 1.6, 0.7)))
    objs.append(make_obj_from_bm("Ayv2_09_Luces", bm_glow, "mc_glowstone"))

    bm_gold = bmesh.new()
    for k in range(8):
        a = 2.0 * math.pi * k / 8.0
        add_box(bm_gold, Vector((1.15 * math.cos(a), -3.48, 16.3 + 1.15 * math.sin(a))), Vector((0.45, 0.5, 0.45)))
    add_cylinder_segment(bm_gold, Vector((0.0, -1.5, 20.0)), Vector((0.0, -1.5, 21.0)), 0.32, 0.16, segs=6)
    objs.append(make_obj_from_bm("Ayv2_10_Oro", bm_gold, "mc_gold_block"))

    return objs


# ---------------------------------------------------------------------------
# 3. Lonja Porticada del Mercado (altura 13 -> 14b, rotada -90° -> mira al Oeste -X)
# ---------------------------------------------------------------------------

def build_lonja_porticada() -> list[bpy.types.Object]:
    objs: list[bpy.types.Object] = []

    # 1. Columnata de 5 pilares + 4 arcos abiertos en planta baja (sin suelo, paso plano libre!)
    bm_stone = bmesh.new()
    for px in (-6.4, -3.2, 0.0, 3.2, 6.4):
        add_box(bm_stone, Vector((px, -3.6, 2.3)), Vector((1.1, 1.1, 4.5)))
    for ax in (-4.8, -1.6, 1.6, 4.8):
        add_arch_span_x(bm_stone, ax, -3.6, 2.9, 1.15, 1.25, 1.05, 0.8, segs=10)
    # Muro trasero (y=+3.6) y laterales traseros (y=-1.2..+3.6) dejando pasillo abierto al frente!
    add_box(bm_stone, Vector((0.0, 3.6, 2.3)), Vector((13.8, 1.1, 4.6)))
    add_box(bm_stone, Vector((-6.4, 1.2, 2.3)), Vector((1.1, 4.8, 4.6)))
    add_box(bm_stone, Vector((6.4, 1.2, 2.3)), Vector((1.1, 4.8, 4.6)))
    objs.append(make_obj_from_bm("Lonja_01_Soportales", bm_stone, "mc_stone_bricks"))

    # 2. Planta superior en cal blanca + arenisca + faroles galería
    bm_white = bmesh.new()
    add_box(bm_white, Vector((0.0, 0.0, 4.8)), Vector((14.2, 8.6, 0.65)))
    add_box(bm_white, Vector((0.0, -3.5, 7.2)), Vector((13.6, 1.0, 4.2)))
    add_box(bm_white, Vector((0.0, 3.5, 7.2)), Vector((13.6, 1.0, 4.2)))
    add_box(bm_white, Vector((-6.3, 0.0, 7.2)), Vector((1.0, 7.0, 4.2)))
    add_box(bm_white, Vector((6.3, 0.0, 7.2)), Vector((1.0, 7.0, 4.2)))
    objs.append(make_obj_from_bm("Lonja_02_PlantaAlta", bm_white, "mc_white_concrete"))

    bm_sand = bmesh.new()
    for px in (-6.4, -3.2, 0.0, 3.2, 6.4):
        add_box(bm_sand, Vector((px, -3.75, 7.2)), Vector((0.85, 0.8, 4.2)))
    objs.append(make_obj_from_bm("Lonja_03_Pilastras", bm_sand, "mc_smooth_sandstone"))

    # Puestos de madera al fondo de la galería (pegados al muro trasero y=+2.4, dejan libre y=-3.2..+1.5!)
    bm_wood = bmesh.new()
    for mx in (-3.8, 0.0, 3.8):
        add_box(bm_wood, Vector((mx, 2.3, 0.8)), Vector((2.4, 1.1, 1.1)))
    objs.append(make_obj_from_bm("Lonja_04_PuestosMercado", bm_wood, "mc_spruce_planks"))

    bm_glass = bmesh.new()
    for wx in (-4.8, -1.6, 1.6, 4.8):
        add_box(bm_glass, Vector((wx, -3.7, 7.3)), Vector((1.6, 0.65, 2.2)))
        add_box(bm_glass, Vector((wx, 3.7, 7.3)), Vector((1.6, 0.65, 2.2)))
        add_box(bm_glass, Vector((wx, 3.7, 2.4)), Vector((1.4, 0.65, 2.0)))
    objs.append(make_obj_from_bm("Lonja_05_Ventanas", bm_glass, "mc_light_blue_stained_glass"))

    # Cubierta curva en terracota (z = 9.2..11.8) + cupulín en cobre oxidado (z = 11.4..13.0)
    bm_roof = bmesh.new()
    rings = []
    for xx in (-7.2, -3.6, 0.0, 3.6, 7.2):
        ring = []
        for i in range(9):
            a = math.pi * i / 8.0
            ring.append(Vector((xx, -4.4 * math.cos(a), 9.2 + 2.6 * math.sin(a))))
        for i in range(8, -1, -1):
            a = math.pi * i / 8.0
            ring.append(Vector((xx, -3.5 * math.cos(a), 9.0 + 1.8 * math.sin(a))))
        rings.append(ring)
    add_lofted_rings(bm_roof, rings, cap_bottom=True, cap_top=True)
    objs.append(make_obj_from_bm("Lonja_06_TejadoTerracota", bm_roof, "mc_terracotta"))

    bm_cop = bmesh.new()
    add_cylinder_segment(bm_cop, Vector((0.0, 0.0, 11.4)), Vector((0.0, 0.0, 12.6)), 1.5, 0.35, segs=8)
    objs.append(make_obj_from_bm("Lonja_07_CupulinCobre", bm_cop, "mc_oxidized_copper"))

    bm_glow = bmesh.new()
    for ax in (-4.8, -1.6, 1.6, 4.8):
        add_box(bm_glow, Vector((ax, -1.5, 4.2)), Vector((0.65, 0.65, 0.65)))
    objs.append(make_obj_from_bm("Lonja_08_Faroles", bm_glow, "mc_glowstone"))

    bm_gold = bmesh.new()
    add_cylinder_segment(bm_gold, Vector((0.0, 0.0, 12.4)), Vector((0.0, 0.0, 13.0)), 0.28, 0.14, segs=6)
    objs.append(make_obj_from_bm("Lonja_09_RemateOro", bm_gold, "mc_gold_block"))

    rotate_objects(objs, -90.0)  # Fachada principal (-Y) pasa a -X (Oeste, mirando a la Plaza)
    return objs


# ---------------------------------------------------------------------------
# 4. Fuente Ligera "Rosa de los Vientos" v2 (altura 6 -> 7b, bordillo bajo 1b)
# ---------------------------------------------------------------------------

def build_fuente_v2() -> list[bpy.types.Object]:
    objs: list[bpy.types.Object] = []

    # Bordillo bajo de 1 solo bloque (z = 0.0..0.95) para mantener la vista 100% abierta!
    bm_stone = bmesh.new()
    for s in range(8):
        a = 2.0 * math.pi * s / 8.0
        add_box(bm_stone, Vector((2.65 * math.cos(a), 2.65 * math.sin(a), 0.48)), Vector((0.95, 2.25, 0.95)), (0.0, 0.0, a))
    add_cylinder_segment(bm_stone, Vector((0, 0, 0.0)), Vector((0, 0, 2.0)), 0.85, 0.65, segs=8)
    objs.append(make_obj_from_bm("Fuv2_01_PilonBajo", bm_stone, "mc_stone_bricks"))

    bm_qz = bmesh.new()
    add_cylinder_segment(bm_qz, Vector((0, 0, 1.9)), Vector((0, 0, 2.8)), 0.75, 1.55, segs=12)
    add_cylinder_segment(bm_qz, Vector((0, 0, 2.8)), Vector((0, 0, 4.2)), 0.45, 0.38, segs=8)
    add_cylinder_segment(bm_qz, Vector((0, 0, 4.2)), Vector((0, 0, 4.8)), 0.38, 0.95, segs=10)
    objs.append(make_obj_from_bm("Fuv2_02_CalizCuarzo", bm_qz, "mc_quartz_block"))

    bm_cop = bmesh.new()
    for s in range(4):
        a = math.pi / 4.0 + 2.0 * math.pi * s / 4.0
        add_box(bm_cop, Vector((1.05 * math.cos(a), 1.05 * math.sin(a), 1.7)), Vector((0.45, 0.45, 1.0)), (0.0, 0.0, a))
    objs.append(make_obj_from_bm("Fuv2_03_Cobre", bm_cop, "mc_oxidized_copper"))

    bm_sea = bmesh.new()
    add_cylinder_segment(bm_sea, Vector((0, 0, 4.7)), Vector((0, 0, 5.4)), 0.50, 0.50, segs=8)
    objs.append(make_obj_from_bm("Fuv2_04_Luz", bm_sea, "mc_sea_lantern"))

    bm_gold = bmesh.new()
    add_cylinder_segment(bm_gold, Vector((0, 0, 5.3)), Vector((0, 0, 6.0)), 0.30, 0.14, segs=6)
    add_box(bm_gold, Vector((0, 0, 5.65)), Vector((1.1, 0.30, 0.30)))
    add_box(bm_gold, Vector((0, 0, 5.65)), Vector((0.30, 1.1, 0.30)))
    objs.append(make_obj_from_bm("Fuv2_05_Astrolabio", bm_gold, "mc_gold_block"))

    return objs


def main() -> None:
    clear_scene()
    specs = [
        ("iglesia_costera_v2.obj", build_iglesia_v2, Vector((-20.0, 3.0, 1.0))),       # (161, 76, -116)
        ("ayuntamiento_costero_v2.obj", build_ayuntamiento_v2, Vector((1.0, 15.0, 1.0))), # (181, 76, -127)
        ("lonja_porticada.obj", build_lonja_porticada, Vector((22.0, 3.0, 1.0))),      # (203, 76, -116)
        ("fuente_plaza_v2.obj", build_fuente_v2, Vector((1.0, 1.0, 1.0))),             # (181, 76, -113)
    ]

    placed = []
    for fname, builder, off in specs:
        objs = builder()
        out_path = export_group_obj(objs, fname)
        verts_total = sum(len(o.data.vertices) for o in objs)
        faces_total = sum(len(o.data.polygons) for o in objs)
        print(f"[Blender] Exportado {out_path.name}: {len(objs)} partes, {verts_total} vertices, {faces_total} caras")
        placed.append((objs, off))

    for objs, off in placed:
        for obj in objs:
            obj.location = off

    blend_path = OUT_DIR / "villa_costera_phase3_v2_scene.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
    print(f"[Blender] Escena Fase 3 v2 guardada: {blend_path}")


if __name__ == "__main__":
    main()
