#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Proyecto Villa Costera — Fase 4: 5 Tipologías de Casas Costeras en Blender 5.3.

Escala exacta 1:1 (mesh_height = target_height - 1), materiales mc_<block_id>,
fachada frontal orientada hacia -Y (Blender) y puertas abiertas al ras (z=0..3)
para que tanto jugadores como aldeanos entren libremente:
  1. casa_marinera_azul.obj     (altura 10 -> 11b, zócalo piedra, balcón y tejado curvo)
  2. casa_torreon_terracota.obj (altura 12 -> 13b, torrecilla cilíndrica y chapitel cobre)
  3. casa_porticada_cala.obj    (altura 9  -> 10b, pérgola de madera y bóveda terracota)
  4. taberna_del_puerto.obj     (altura 11 -> 12b, arcos bajos, piso volado y escudo dorado)
  5. panaderia_costera.obj      (altura 11 -> 12b, toldo de cobre y chimenea-horno curva)

Guarda además villa_costera_phase4_scene.blend.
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
    "mc_white_concrete": (0.87, 0.89, 0.90, 1.0),
    "mc_smooth_sandstone": (0.86, 0.79, 0.62, 1.0),
    "mc_terracotta": (0.60, 0.36, 0.26, 1.0),
    "mc_blue_concrete": (0.16, 0.22, 0.60, 1.0),
    "mc_oak_planks": (0.64, 0.51, 0.30, 1.0),
    "mc_spruce_planks": (0.45, 0.33, 0.19, 1.0),
    "mc_dark_oak_planks": (0.27, 0.18, 0.10, 1.0),
    "mc_spruce_log": (0.25, 0.17, 0.09, 1.0),
    "mc_oxidized_copper": (0.31, 0.64, 0.52, 1.0),
    "mc_gold_block": (0.96, 0.80, 0.22, 1.0),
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
        if name == "mc_glowstone" and "Emission Color" in bsdf.inputs:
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


def add_cylinder_segment(bm: bmesh.types.BMesh, p0: Vector, p1: Vector, r0: float, r1: float, segs: int = 10) -> None:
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


def add_vault_roof(bm: bmesh.types.BMesh, half_x: float, half_y: float, z_base: float, arch_h: float) -> None:
    rings = []
    n_arc = 10
    for yy in (-half_y, -half_y * 0.33, half_y * 0.33, half_y):
        ring = []
        for i in range(n_arc + 1):
            a = math.pi * i / n_arc
            ring.append(Vector((-half_x * math.cos(a), yy, z_base + arch_h * math.sin(a))))
        for i in range(n_arc, -1, -1):
            a = math.pi * i / n_arc
            ring.append(Vector((-(half_x - 0.85) * math.cos(a), yy, (z_base - 0.1) + (arch_h - 0.75) * math.sin(a))))
        rings.append(ring)
    add_lofted_rings(bm, rings, cap_bottom=True, cap_top=True)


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
# 1. Casa Marinera Azul (altura 10.0 -> 11b, 8x7)
# ---------------------------------------------------------------------------

def build_casa_marinera_azul() -> list[bpy.types.Object]:
    objs: list[bpy.types.Object] = []

    # Zócalo piedra abierto en puerta (-1.0..+1.0, y=-3.0, z=0..2.8)
    bm_st = bmesh.new()
    add_box(bm_st, Vector((-3.3, 0.0, 1.1)), Vector((1.0, 6.2, 2.2)))
    add_box(bm_st, Vector((3.3, 0.0, 1.1)), Vector((1.0, 6.2, 2.2)))
    add_box(bm_st, Vector((0.0, 2.6, 1.1)), Vector((7.4, 1.0, 2.2)))
    add_box(bm_st, Vector((-2.2, -2.6, 1.1)), Vector((2.6, 1.0, 2.2)))
    add_box(bm_st, Vector((2.2, -2.6, 1.1)), Vector((2.6, 1.0, 2.2)))
    objs.append(make_obj_from_bm("Mar_01_Zocalo", bm_st, "mc_stone_bricks"))

    # Muros encalados huecos (z=2.0..7.3)
    bm_wh = bmesh.new()
    add_box(bm_wh, Vector((-3.2, 0.0, 4.7)), Vector((0.9, 6.0, 5.2)))
    add_box(bm_wh, Vector((3.2, 0.0, 4.7)), Vector((0.9, 6.0, 5.2)))
    add_box(bm_wh, Vector((0.0, 2.5, 4.7)), Vector((7.2, 0.9, 5.2)))
    add_box(bm_wh, Vector((0.0, -2.5, 5.2)), Vector((7.2, 0.9, 4.4)))
    add_box(bm_wh, Vector((-2.2, -2.5, 2.6)), Vector((2.4, 0.9, 1.6)))
    add_box(bm_wh, Vector((2.2, -2.5, 2.6)), Vector((2.4, 0.9, 1.6)))
    objs.append(make_obj_from_bm("Mar_02_MurosBlancos", bm_wh, "mc_white_concrete"))

    # Balcón y vigas madera
    bm_wd = bmesh.new()
    add_box(bm_wd, Vector((0.0, -3.5, 3.7)), Vector((4.6, 1.4, 0.5)))
    add_box(bm_wd, Vector((0.0, -4.1, 4.3)), Vector((4.6, 0.4, 0.8)))
    objs.append(make_obj_from_bm("Mar_03_Balcon", bm_wd, "mc_spruce_planks"))

    # Marcos azul marino y ventanas luminosas
    bm_bl = bmesh.new()
    add_box(bm_bl, Vector((-2.3, -2.9, 5.6)), Vector((1.4, 0.5, 1.8)))
    add_box(bm_bl, Vector((2.3, -2.9, 5.6)), Vector((1.4, 0.5, 1.8)))
    add_box(bm_bl, Vector((0.0, -2.9, 5.6)), Vector((1.2, 0.5, 1.8)))
    objs.append(make_obj_from_bm("Mar_04_Azul", bm_bl, "mc_blue_concrete"))

    bm_gl = bmesh.new()
    add_box(bm_gl, Vector((-2.3, -2.95, 5.6)), Vector((0.9, 0.55, 1.3)))
    add_box(bm_gl, Vector((2.3, -2.95, 5.6)), Vector((0.9, 0.55, 1.3)))
    objs.append(make_obj_from_bm("Mar_05_Cristal", bm_gl, "mc_light_blue_stained_glass"))

    # Cubierta abovedada terracota (z=7.2..10.0 exacto)
    bm_rf = bmesh.new()
    add_vault_roof(bm_rf, 4.0, 3.3, 7.2, 2.8)
    objs.append(make_obj_from_bm("Mar_06_Tejado", bm_rf, "mc_terracotta"))

    bm_gw = bmesh.new()
    add_box(bm_gw, Vector((0.0, 0.0, 6.2)), Vector((1.1, 1.1, 0.7)))
    add_box(bm_gw, Vector((1.4, -3.1, 2.4)), Vector((0.55, 0.55, 0.55)))
    objs.append(make_obj_from_bm("Mar_07_Luz", bm_gw, "mc_glowstone"))
    return objs


# ---------------------------------------------------------------------------
# 2. Casa Torreón Terracota (altura 12.0 -> 13b, torrecilla cilíndrica en esquina)
# ---------------------------------------------------------------------------

def build_casa_torreon() -> list[bpy.types.Object]:
    objs: list[bpy.types.Object] = []

    bm_sn = bmesh.new()
    add_box(bm_sn, Vector((-3.2, 0.0, 3.6)), Vector((0.9, 6.2, 7.2)))
    add_box(bm_sn, Vector((3.2, 0.0, 3.6)), Vector((0.9, 6.2, 7.2)))
    add_box(bm_sn, Vector((0.0, 2.6, 3.6)), Vector((7.2, 0.9, 7.2)))
    add_box(bm_sn, Vector((0.0, -2.6, 5.1)), Vector((7.2, 0.9, 4.2)))
    add_box(bm_sn, Vector((-2.2, -2.6, 1.6)), Vector((2.4, 0.9, 3.2)))
    add_box(bm_sn, Vector((2.2, -2.6, 1.6)), Vector((2.4, 0.9, 3.2)))
    objs.append(make_obj_from_bm("Tor_01_Arenisca", bm_sn, "mc_smooth_sandstone"))

    # Torrecilla cilíndrica esquina NO (-2.8, +2.2, z=0..9.6) + zócalo
    bm_wh = bmesh.new()
    add_cylinder_segment(bm_wh, Vector((-2.8, 2.2, 0.0)), Vector((-2.8, 2.2, 9.6)), 1.9, 1.65, segs=10)
    objs.append(make_obj_from_bm("Tor_02_TorreonBlanco", bm_wh, "mc_white_concrete"))

    bm_rf = bmesh.new()
    add_vault_roof(bm_rf, 4.0, 3.3, 7.1, 2.6)
    objs.append(make_obj_from_bm("Tor_03_TejadoTerracota", bm_rf, "mc_terracotta"))

    bm_cp = bmesh.new()
    add_cylinder_segment(bm_cp, Vector((-2.8, 2.2, 9.4)), Vector((-2.8, 2.2, 11.6)), 1.95, 0.25, segs=10)
    objs.append(make_obj_from_bm("Tor_04_ChapitelCobre", bm_cp, "mc_oxidized_copper"))

    bm_gd = bmesh.new()
    add_cylinder_segment(bm_gd, Vector((-2.8, 2.2, 11.4)), Vector((-2.8, 2.2, 12.0)), 0.28, 0.14, segs=6)
    objs.append(make_obj_from_bm("Tor_05_RemateOro", bm_gd, "mc_gold_block"))

    bm_gl = bmesh.new()
    add_box(bm_gl, Vector((1.8, -2.8, 5.2)), Vector((1.3, 0.6, 1.6)))
    add_box(bm_gl, Vector((-1.8, -2.8, 5.2)), Vector((1.3, 0.6, 1.6)))
    objs.append(make_obj_from_bm("Tor_06_Ventanas", bm_gl, "mc_light_blue_stained_glass"))

    bm_gw = bmesh.new()
    add_box(bm_gw, Vector((0.0, 0.0, 6.2)), Vector((1.1, 1.1, 0.7)))
    add_box(bm_gw, Vector((1.4, -3.1, 2.4)), Vector((0.55, 0.55, 0.55)))
    objs.append(make_obj_from_bm("Tor_07_Luz", bm_gw, "mc_glowstone"))
    return objs


# ---------------------------------------------------------------------------
# 3. Casa Porticada de la Cala (altura 9.0 -> 10b, pérgola frontal de madera)
# ---------------------------------------------------------------------------

def build_casa_porticada_cala() -> list[bpy.types.Object]:
    objs: list[bpy.types.Object] = []

    bm_wh = bmesh.new()
    add_box(bm_wh, Vector((-3.2, 0.5, 3.1)), Vector((0.9, 5.4, 6.2)))
    add_box(bm_wh, Vector((3.2, 0.5, 3.1)), Vector((0.9, 5.4, 6.2)))
    add_box(bm_wh, Vector((0.0, 2.7, 3.1)), Vector((7.2, 0.9, 6.2)))
    add_box(bm_wh, Vector((0.0, -1.7, 4.6)), Vector((7.2, 0.9, 3.2)))
    add_box(bm_wh, Vector((-2.2, -1.7, 1.5)), Vector((2.4, 0.9, 3.0)))
    add_box(bm_wh, Vector((2.2, -1.7, 1.5)), Vector((2.4, 0.9, 3.0)))
    objs.append(make_obj_from_bm("Cala_01_Muros", bm_wh, "mc_white_concrete"))

    # Pérgola frontal en troncos y tablones (-Y = -3.4)
    bm_lg = bmesh.new()
    for px in (-2.9, 2.9):
        add_box(bm_lg, Vector((px, -3.4, 1.8)), Vector((0.75, 0.75, 3.6)))
    objs.append(make_obj_from_bm("Cala_02_PostesPergola", bm_lg, "mc_spruce_log"))

    bm_wd = bmesh.new()
    add_box(bm_wd, Vector((0.0, -2.6, 3.7)), Vector((6.8, 2.2, 0.55)))
    objs.append(make_obj_from_bm("Cala_03_TejadoPergola", bm_wd, "mc_oak_planks"))

    bm_rf = bmesh.new()
    add_vault_roof(bm_rf, 4.0, 3.0, 6.1, 2.9)  # tope z = 9.0 exacto!
    objs.append(make_obj_from_bm("Cala_04_Boveda", bm_rf, "mc_terracotta"))

    bm_gw = bmesh.new()
    add_box(bm_gw, Vector((0.0, 0.5, 5.2)), Vector((1.0, 1.0, 0.6)))
    add_box(bm_gw, Vector((-2.5, -3.4, 2.8)), Vector((0.55, 0.55, 0.55)))
    objs.append(make_obj_from_bm("Cala_05_Luz", bm_gw, "mc_glowstone"))
    return objs


# ---------------------------------------------------------------------------
# 4. Taberna del Puerto "El Ancla Dorada" (altura 11.0 -> 12b, entramado y piso volado)
# ---------------------------------------------------------------------------

def build_taberna_puerto() -> list[bpy.types.Object]:
    objs: list[bpy.types.Object] = []

    bm_st = bmesh.new()
    add_box(bm_st, Vector((-3.5, 0.0, 1.8)), Vector((1.0, 6.4, 3.6)))
    add_box(bm_st, Vector((3.5, 0.0, 1.8)), Vector((1.0, 6.4, 3.6)))
    add_box(bm_st, Vector((0.0, 2.7, 1.8)), Vector((7.8, 1.0, 3.6)))
    add_box(bm_st, Vector((-2.4, -2.7, 1.8)), Vector((2.6, 1.0, 3.6)))
    add_box(bm_st, Vector((2.4, -2.7, 1.8)), Vector((2.6, 1.0, 3.6)))
    objs.append(make_obj_from_bm("Tab_01_PlantaPiedra", bm_st, "mc_stone_bricks"))

    bm_wh = bmesh.new()
    add_box(bm_wh, Vector((-3.8, 0.0, 5.5)), Vector((0.9, 7.0, 3.8)))
    add_box(bm_wh, Vector((3.8, 0.0, 5.5)), Vector((0.9, 7.0, 3.8)))
    add_box(bm_wh, Vector((0.0, 3.0, 5.5)), Vector((8.4, 0.9, 3.8)))
    add_box(bm_wh, Vector((0.0, -3.0, 5.5)), Vector((8.4, 0.9, 3.8)))
    objs.append(make_obj_from_bm("Tab_02_PlantaAlta", bm_wh, "mc_white_concrete"))

    bm_wd = bmesh.new()
    for vx in (-3.9, 0.0, 3.9):
        add_box(bm_wd, Vector((vx, -3.3, 5.5)), Vector((0.6, 0.5, 4.0)))
    add_box(bm_wd, Vector((0.0, -3.3, 3.7)), Vector((8.6, 0.65, 0.55)))
    objs.append(make_obj_from_bm("Tab_03_Entramado", bm_wd, "mc_dark_oak_planks"))

    bm_dp = bmesh.new()
    add_vault_roof(bm_dp, 4.4, 3.7, 7.3, 3.1)
    objs.append(make_obj_from_bm("Tab_04_TejadoPizarra", bm_dp, "mc_deepslate_bricks"))

    bm_cp = bmesh.new()
    add_box(bm_cp, Vector((0.0, 0.0, 10.4)), Vector((2.4, 7.0, 0.6)))
    objs.append(make_obj_from_bm("Tab_05_CrestaCobre", bm_cp, "mc_oxidized_copper"))

    bm_gd = bmesh.new()
    add_box(bm_gd, Vector((2.0, -3.6, 4.3)), Vector((0.9, 0.6, 0.9)))
    add_box(bm_gd, Vector((0.0, 0.0, 10.85)), Vector((0.45, 0.45, 0.35)))
    objs.append(make_obj_from_bm("Tab_06_AnclaOro", bm_gd, "mc_gold_block"))

    bm_gw = bmesh.new()
    add_box(bm_gw, Vector((0.0, 0.0, 3.2)), Vector((1.3, 1.3, 0.7)))
    add_box(bm_gw, Vector((-1.6, -3.3, 2.5)), Vector((0.6, 0.6, 0.6)))
    objs.append(make_obj_from_bm("Tab_07_Luz", bm_gw, "mc_glowstone"))
    return objs


# ---------------------------------------------------------------------------
# 5. Panadería Costera / Horno Artesanal (altura 11.0 -> 12b, chimenea curva)
# ---------------------------------------------------------------------------

def build_panaderia_costera() -> list[bpy.types.Object]:
    objs: list[bpy.types.Object] = []

    bm_sn = bmesh.new()
    add_box(bm_sn, Vector((-3.2, 0.0, 3.5)), Vector((0.9, 6.2, 7.0)))
    add_box(bm_sn, Vector((3.2, 0.0, 3.5)), Vector((0.9, 6.2, 7.0)))
    add_box(bm_sn, Vector((0.0, 2.6, 3.5)), Vector((7.2, 0.9, 7.0)))
    add_box(bm_sn, Vector((0.0, -2.6, 5.0)), Vector((7.2, 0.9, 4.0)))
    add_box(bm_sn, Vector((-2.2, -2.6, 1.5)), Vector((2.4, 0.9, 3.0)))
    add_box(bm_sn, Vector((2.2, -2.6, 1.5)), Vector((2.4, 0.9, 3.0)))
    objs.append(make_obj_from_bm("Pan_01_Arenisca", bm_sn, "mc_smooth_sandstone"))

    # Toldo delantero cobre oxidado
    bm_cp = bmesh.new()
    add_box(bm_cp, Vector((0.0, -3.5, 3.5)), Vector((5.8, 1.6, 0.55)), (-0.25, 0.0, 0.0))
    objs.append(make_obj_from_bm("Pan_02_ToldoCobre", bm_cp, "mc_oxidized_copper"))

    # Chimenea-horno escultórica lateral (+X=+3.6) hasta z=11.0 exacto!
    bm_dp = bmesh.new()
    add_cylinder_segment(bm_dp, Vector((3.6, 1.2, 0.0)), Vector((3.6, 1.2, 4.2)), 1.4, 1.05, segs=8)
    add_cylinder_segment(bm_dp, Vector((3.6, 1.2, 4.2)), Vector((3.6, 1.2, 11.0)), 0.95, 0.65, segs=8)
    objs.append(make_obj_from_bm("Pan_03_ChimeneaHorno", bm_dp, "mc_deepslate_bricks"))

    bm_rf = bmesh.new()
    add_vault_roof(bm_rf, 4.0, 3.3, 6.9, 2.8)
    objs.append(make_obj_from_bm("Pan_04_Boveda", bm_rf, "mc_terracotta"))

    bm_gl = bmesh.new()
    add_box(bm_gl, Vector((-1.8, -2.8, 5.3)), Vector((1.4, 0.55, 1.5)))
    add_box(bm_gl, Vector((1.8, -2.8, 5.3)), Vector((1.4, 0.55, 1.5)))
    objs.append(make_obj_from_bm("Pan_05_Ventanas", bm_gl, "mc_light_blue_stained_glass"))

    bm_gw = bmesh.new()
    add_box(bm_gw, Vector((0.0, 0.0, 5.8)), Vector((1.1, 1.1, 0.7)))
    add_box(bm_gw, Vector((3.4, 0.0, 1.2)), Vector((0.8, 0.8, 0.8)))
    objs.append(make_obj_from_bm("Pan_06_HogarLuz", bm_gw, "mc_glowstone"))
    return objs


def main() -> None:
    clear_scene()
    specs = [
        ("casa_marinera_azul.obj", build_casa_marinera_azul, Vector((-27.0, -11.0, 0.0))),
        ("casa_torreon_terracota.obj", build_casa_torreon, Vector((-10.0, -11.0, 0.0))),
        ("casa_porticada_cala.obj", build_casa_porticada_cala, Vector((-27.0, 1.0, 0.0))),
        ("taberna_del_puerto.obj", build_taberna_puerto, Vector((-12.0, 0.0, 0.0))),
        ("panaderia_costera.obj", build_panaderia_costera, Vector((12.0, -11.0, 0.0))),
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

    blend_path = OUT_DIR / "villa_costera_phase4_scene.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
    print(f"[Blender] Escena Fase 4 guardada: {blend_path}")


if __name__ == "__main__":
    main()
