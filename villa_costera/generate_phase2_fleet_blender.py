#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Proyecto Villa Costera — Ampliación de Flota Marítima en Blender 5.3.

Esculpe 5 nuevas embarcaciones originales de distintos tipos y escalas exactas 1:1
(1 unidad Blender = 1 bloque Minecraft, materiales mc_<block_id>):
  1. mercante_grande.obj   (altura 24 -> 25b, eslora ~38, flotación Z=4.0 -> Y=62)
  2. pesquero_bonitero.obj (altura 13 -> 14b, eslora ~18, flotación Z=2.0 -> Y=62)
  3. velero_balandro.obj   (altura 13 -> 14b, eslora ~12, flotación Z=2.0 -> Y=62)
  4. falucho_costero.obj   (altura 8  -> 9b,  eslora ~10, flotación Z=1.0 -> Y=62)
  5. chalupa_remos.obj     (altura 3  -> 4b,  eslora ~7,  flotación Z=1.0 -> Y=62)

Guarda además villa_costera_fleet_scene.blend como escena de referencia.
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
    "mc_white_concrete": (0.86, 0.88, 0.89, 1.0),
    "mc_quartz_block": (0.92, 0.90, 0.86, 1.0),
    "mc_red_concrete": (0.65, 0.14, 0.14, 1.0),
    "mc_blue_concrete": (0.16, 0.22, 0.60, 1.0),
    "mc_light_blue_concrete": (0.20, 0.56, 0.80, 1.0),
    "mc_cyan_concrete": (0.10, 0.48, 0.55, 1.0),
    "mc_green_concrete": (0.26, 0.36, 0.16, 1.0),
    "mc_yellow_concrete": (0.92, 0.68, 0.14, 1.0),
    "mc_orange_concrete": (0.86, 0.39, 0.08, 1.0),
    "mc_black_concrete": (0.07, 0.08, 0.10, 1.0),
    "mc_oak_planks": (0.64, 0.51, 0.30, 1.0),
    "mc_spruce_planks": (0.45, 0.33, 0.19, 1.0),
    "mc_dark_oak_planks": (0.27, 0.18, 0.10, 1.0),
    "mc_spruce_log": (0.25, 0.17, 0.09, 1.0),
    "mc_deepslate_bricks": (0.26, 0.27, 0.29, 1.0),
    "mc_copper_block": (0.75, 0.42, 0.31, 1.0),
    "mc_oxidized_copper": (0.31, 0.64, 0.52, 1.0),
    "mc_gold_block": (0.96, 0.80, 0.22, 1.0),
    "mc_hay_block": (0.78, 0.68, 0.24, 1.0),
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


def add_thick_surface_grid(bm: bmesh.types.BMesh, grid: list[list[Vector]], thickness: float = 0.42) -> None:
    nu, nv = len(grid), len(grid[0])
    normals: list[list[Vector]] = []
    for i in range(nu):
        row_n = []
        for j in range(nv):
            i0, i1 = max(0, i - 1), min(nu - 1, i + 1)
            j0, j1 = max(0, j - 1), min(nv - 1, j + 1)
            du = grid[i1][j] - grid[i0][j]
            dv = grid[i][j1] - grid[i][j0]
            n = du.cross(dv)
            n = Vector((0.0, 1.0, 0.0)) if n.length < 1e-6 else n.normalized()
            row_n.append(n)
        normals.append(row_n)

    half = thickness * 0.5
    front = [[bm.verts.new(grid[i][j] + normals[i][j] * half) for j in range(nv)] for i in range(nu)]
    back = [[bm.verts.new(grid[i][j] - normals[i][j] * half) for j in range(nv)] for i in range(nu)]
    for i in range(nu - 1):
        for j in range(nv - 1):
            bm.faces.new((front[i][j], front[i + 1][j], front[i + 1][j + 1], front[i][j + 1]))
            bm.faces.new((back[i][j], back[i][j + 1], back[i + 1][j + 1], back[i + 1][j]))
    for i in range(nu - 1):
        bm.faces.new((front[i][0], back[i][0], back[i + 1][0], front[i + 1][0]))
        bm.faces.new((front[i][nv - 1], front[i + 1][nv - 1], back[i + 1][nv - 1], back[i][nv - 1]))
    for j in range(nv - 1):
        bm.faces.new((front[0][j], front[0][j + 1], back[0][j + 1], back[0][j]))
        bm.faces.new((front[nu - 1][j], back[nu - 1][j], back[nu - 1][j + 1], front[nu - 1][j + 1]))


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
# 1. Gran Mercante Costero "El Cantábrico" (altura exact. 24 -> 25b, eslora ~38, flotación Z=4)
# ---------------------------------------------------------------------------

def build_mercante_grande() -> list[bpy.types.Object]:
    objs: list[bpy.types.Object] = []
    half_len = 18.8

    def merc_w(s: float) -> float:
        if s >= 0.45:
            t = (s - 0.45) / 0.55
            return 5.2 * (max(0.0, 1.0 - t ** 1.65) ** 0.55)
        if s <= -0.60:
            t = (-0.60 - s) / 0.40
            return 5.2 * (0.48 + 0.52 * (max(0.0, 1.0 - t ** 2.0) ** 0.55))
        return 5.2

    def merc_sheer(s: float) -> float:
        base = 6.9
        if s > 0.62:
            base += 1.6 * ((s - 0.62) / 0.38)
        elif s < -0.65:
            base += 1.0 * ((-0.65 - s) / 0.35)
        return base

    def hull_band(f0: float, f1: float, mat_name: str, obj_name: str) -> bpy.types.Object:
        bm = bmesh.new()
        rings = []
        for iu in range(28):
            s = -1.0 + 2.0 * iu / 27.0
            u = s * half_len
            mw = max(0.35, merc_w(s))
            sh = merc_sheer(s)
            kz = 0.0 + 1.4 * max(0.0, s - 0.65) ** 1.4
            zlo = kz + (sh - kz) * f0
            zhi = kz + (sh - kz) * f1
            ring = []
            for iv in range(6):
                z = zlo + (zhi - zlo) * (iv / 5.0)
                fh = (z - kz) / max(0.5, sh - kz)
                w = max(0.2, mw * (fh ** 0.32))
                ring.append(Vector((u, w, z)))
            for iv in range(5, -1, -1):
                z = zlo + (zhi - zlo) * (iv / 5.0)
                fh = (z - kz) / max(0.5, sh - kz)
                w = max(0.2, mw * (fh ** 0.32))
                ring.append(Vector((u, -w, z)))
            rings.append(ring)
        add_lofted_rings(bm, rings, cap_bottom=True, cap_top=True)
        return make_obj_from_bm(obj_name, bm, mat_name)

    # Casco: cobre sumergido -> franja roja flotación -> casco negro -> borda blanca
    objs.append(hull_band(0.0, 0.44, "mc_copper_block", "Merc_01_ObraVivaCobre"))
    objs.append(hull_band(0.41, 0.61, "mc_red_concrete", "Merc_02_LineaRoja"))
    objs.append(hull_band(0.58, 0.93, "mc_black_concrete", "Merc_03_CascoNegro"))
    objs.append(hull_band(0.91, 1.0, "mc_white_concrete", "Merc_04_BordaBlanca"))

    # Cubierta principal de carga en roble (z ≈ 6.1) + castillos proa/popa
    bm = bmesh.new()
    for iu in range(22):
        s = -0.92 + 1.84 * iu / 21.0
        w = merc_w(s) * 0.78
        dz = 7.4 if (s > 0.68 or s < -0.72) else 6.1
        add_box(bm, Vector((s * half_len, 0.0, dz)), Vector((1.7, w * 2.0, 0.65)))
    objs.append(make_obj_from_bm("Merc_05_Cubierta", bm, "mc_oak_planks"))

    # Bodegas y carga en cubiertas proa (u=+6..+11) y popa (u=-12..-8)
    bm_spruce = bmesh.new()
    bm_cyan = bmesh.new()
    bm_hay = bmesh.new()
    for cx, cy, cw, cd, ch in ((9.5, -1.8, 3.2, 2.4, 2.0), (5.5, 1.6, 3.0, 2.2, 1.9), (-10.2, -1.5, 3.0, 2.3, 2.0)):
        add_box(bm_spruce, Vector((cx, cy, 6.4 + ch * 0.5)), Vector((cw, cd, ch)))
    for cx, cy, cw, cd, ch in ((9.5, 1.7, 3.2, 2.3, 2.2), (-10.2, 1.6, 3.0, 2.2, 2.0)):
        add_box(bm_cyan, Vector((cx, cy, 6.4 + ch * 0.5)), Vector((cw, cd, ch)))
    add_box(bm_hay, Vector((5.8, -1.7, 7.2)), Vector((2.6, 2.0, 1.6)))
    add_box(bm_hay, Vector((-13.4, 0.0, 7.2)), Vector((2.2, 2.2, 1.5)))
    objs.append(make_obj_from_bm("Merc_06_CargaMadera", bm_spruce, "mc_spruce_planks"))
    objs.append(make_obj_from_bm("Merc_07_ContenedoresCian", bm_cyan, "mc_cyan_concrete"))
    objs.append(make_obj_from_bm("Merc_08_PacasMercancia", bm_hay, "mc_hay_block"))

    # Superestructura central escalonada blanca (u = -6.5..+2.0, z = 6.4..14.2)
    bm = bmesh.new()
    add_box(bm, Vector((-2.2, 0.0, 8.1)), Vector((8.6, 7.6, 3.2)))
    add_box(bm, Vector((-2.4, 0.0, 11.1)), Vector((6.6, 6.4, 2.6)))
    # Alas laterales del puente
    add_box(bm, Vector((-0.6, 0.0, 13.0)), Vector((3.4, 8.8, 1.4)))
    add_box(bm, Vector((-0.6, 0.0, 14.3)), Vector((3.0, 5.2, 0.8)))
    objs.append(make_obj_from_bm("Merc_09_PuenteBlanco", bm, "mc_white_concrete"))

    # Viseras y cubiertas oscuras de puente
    bm = bmesh.new()
    add_box(bm, Vector((-2.2, 0.0, 9.8)), Vector((9.0, 8.0, 0.45)))
    add_box(bm, Vector((-2.4, 0.0, 12.4)), Vector((7.0, 6.8, 0.45)))
    objs.append(make_obj_from_bm("Merc_10_ViserasOscuras", bm, "mc_dark_oak_planks"))

    # Puente acristalado panorámico
    bm = bmesh.new()
    add_box(bm, Vector((-0.4, 0.0, 13.4)), Vector((3.6, 5.5, 1.3)))
    objs.append(make_obj_from_bm("Merc_11_CristalPuente", bm, "mc_light_blue_stained_glass"))

    # Chimenea vintage inclinada (roja + aro dorado + corona negra)
    bm_red = bmesh.new()
    add_cylinder_segment(bm_red, Vector((-5.2, 0.0, 12.2)), Vector((-6.0, 0.0, 16.4)), 1.35, 1.15, segs=12)
    objs.append(make_obj_from_bm("Merc_12_ChimeneaRoja", bm_red, "mc_red_concrete"))

    bm_gold = bmesh.new()
    add_cylinder_segment(bm_gold, Vector((-5.85, 0.0, 15.4)), Vector((-6.0, 0.0, 16.2)), 1.24, 1.20, segs=12)
    add_box(bm_gold, Vector((-0.5, 0.0, 24.0)), Vector((0.6, 0.6, 0.6)))
    objs.append(make_obj_from_bm("Merc_13_AroDorado", bm_gold, "mc_gold_block"))

    bm_blk = bmesh.new()
    add_cylinder_segment(bm_blk, Vector((-6.0, 0.0, 16.3)), Vector((-6.3, 0.0, 17.8)), 1.16, 1.05, segs=12)
    objs.append(make_obj_from_bm("Merc_14_TopeChimenea", bm_blk, "mc_black_concrete"))

    # Dos mástiles grúa de carga (proa u=+12.2 y centro u=-0.5, tope z=24.0 exacto)
    bm_masts = bmesh.new()
    add_cylinder_segment(bm_masts, Vector((-0.5, 0.0, 14.3)), Vector((-0.5, 0.0, 24.0)), 0.45, 0.25, segs=8)
    add_cylinder_segment(bm_masts, Vector((12.4, 0.0, 6.2)), Vector((12.4, 0.0, 19.2)), 0.48, 0.26, segs=8)
    add_cylinder_segment(bm_masts, Vector((12.4, 0.0, 17.0)), Vector((12.4, 3.6, 17.0)), 0.22, 0.20, segs=6)
    add_cylinder_segment(bm_masts, Vector((12.4, 0.0, 17.0)), Vector((12.4, -3.6, 17.0)), 0.22, 0.20, segs=6)
    # Plumas oblicuas hacia cubiertas de carga
    add_cylinder_segment(bm_masts, Vector((12.4, 0.0, 8.5)), Vector((7.0, 1.5, 16.5)), 0.28, 0.20, segs=6)
    add_cylinder_segment(bm_masts, Vector((-4.5, 0.0, 12.2)), Vector((-10.8, -1.6, 16.5)), 0.28, 0.20, segs=6)
    objs.append(make_obj_from_bm("Merc_15_MastilesCarga", bm_masts, "mc_spruce_log"))

    # Portillas y luces cálidas del puente y cubiertas
    bm_glow = bmesh.new()
    add_box(bm_glow, Vector((-0.4, 0.0, 13.4)), Vector((2.6, 4.4, 0.9)))
    for px in (-10.0, -4.0, 2.0, 8.0):
        add_box(bm_glow, Vector((px, 4.9, 5.6)), Vector((0.7, 0.7, 0.7)))
        add_box(bm_glow, Vector((px, -4.9, 5.6)), Vector((0.7, 0.7, 0.7)))
    add_box(bm_glow, Vector((16.5, 0.0, 8.5)), Vector((0.7, 0.7, 0.7)))
    objs.append(make_obj_from_bm("Merc_16_Luces", bm_glow, "mc_glowstone"))

    rotate_objects(objs, 14.0)
    return objs


# ---------------------------------------------------------------------------
# 2. Bonitero Cantábrico Mediano "Virgen del Mar" (altura exact. 13 -> 14b, eslora ~18, flotación Z=2)
# ---------------------------------------------------------------------------

def build_pesquero_bonitero() -> list[bpy.types.Object]:
    objs: list[bpy.types.Object] = []
    half_len = 8.8

    def bon_w(s: float) -> float:
        if s >= 0.0:
            return 3.05 * (max(0.0, 1.0 - s ** 1.75) ** 0.52)
        return 3.05 * (0.58 + 0.42 * (max(0.0, 1.0 - abs(s) ** 2.2) ** 0.6))

    def bon_sheer(s: float) -> float:
        return 3.7 + 0.45 * (s ** 2) + (1.15 * max(0.0, s - 0.35) / 0.65)

    def bon_band(f0: float, f1: float, mat_name: str, obj_name: str) -> bpy.types.Object:
        bm = bmesh.new()
        rings = []
        for iu in range(18):
            s = -1.0 + 2.0 * iu / 17.0
            u = s * half_len
            mw = max(0.28, bon_w(s))
            sh = bon_sheer(s)
            kz = 0.0 + 0.8 * max(0.0, s - 0.6) ** 1.4
            zlo = kz + (sh - kz) * f0
            zhi = kz + (sh - kz) * f1
            ring = []
            for iv in range(5):
                z = zlo + (zhi - zlo) * (iv / 4.0)
                fh = (z - kz) / max(0.4, sh - kz)
                w = max(0.16, mw * (fh ** 0.38))
                ring.append(Vector((u, w, z)))
            for iv in range(4, -1, -1):
                z = zlo + (zhi - zlo) * (iv / 4.0)
                fh = (z - kz) / max(0.4, sh - kz)
                w = max(0.16, mw * (fh ** 0.38))
                ring.append(Vector((u, -w, z)))
            rings.append(ring)
        add_lofted_rings(bm, rings, cap_bottom=True, cap_top=True)
        return make_obj_from_bm(obj_name, bm, mat_name)

    objs.append(bon_band(0.0, 0.54, "mc_red_concrete", "Bon_01_ObraVivaRoja"))
    objs.append(bon_band(0.50, 0.82, "mc_green_concrete", "Bon_02_CascoVerde"))
    objs.append(bon_band(0.78, 0.93, "mc_white_concrete", "Bon_03_FranjaBlanca"))
    objs.append(bon_band(0.90, 1.0, "mc_oak_planks", "Bon_04_RegalaRoble"))

    bm = bmesh.new()
    for iu in range(12):
        s = -0.86 + 1.72 * iu / 11.0
        w = bon_w(s) * 0.72
        dz = 4.15 if s > 0.35 else 3.25
        add_box(bm, Vector((s * half_len, 0.0, dz)), Vector((1.55, w * 2.0, 0.55)))
    objs.append(make_obj_from_bm("Bon_05_Cubierta", bm, "mc_oak_planks"))

    # Puente adelantado blanco + chimenea amarilla + pórtico trasero
    bm = bmesh.new()
    add_box(bm, Vector((2.2, 0.0, 5.7)), Vector((3.8, 3.6, 3.0)))
    add_box(bm, Vector((2.2, 0.0, 7.6)), Vector((3.2, 3.2, 1.0)))
    objs.append(make_obj_from_bm("Bon_06_PuenteBlanco", bm, "mc_white_concrete"))

    bm = bmesh.new()
    add_box(bm, Vector((2.6, 0.0, 6.7)), Vector((3.2, 3.8, 0.8)))
    objs.append(make_obj_from_bm("Bon_07_CristalPuente", bm, "mc_light_blue_stained_glass"))

    bm = bmesh.new()
    add_cylinder_segment(bm, Vector((-0.6, 0.0, 5.2)), Vector((-1.0, 0.0, 8.6)), 0.72, 0.58, segs=8)
    objs.append(make_obj_from_bm("Bon_08_ChimeneaAmarilla", bm, "mc_yellow_concrete"))

    # Pórtico en A en popa + mástil del puente hasta Z=13.0 exacto
    bm = bmesh.new()
    add_cylinder_segment(bm, Vector((-6.2, -2.1, 3.5)), Vector((-6.6, 0.0, 8.4)), 0.30, 0.25, segs=6)
    add_cylinder_segment(bm, Vector((-6.2, 2.1, 3.5)), Vector((-6.6, 0.0, 8.4)), 0.30, 0.25, segs=6)
    add_cylinder_segment(bm, Vector((1.8, 0.0, 8.0)), Vector((1.4, 0.0, 13.0)), 0.28, 0.16, segs=6)
    objs.append(make_obj_from_bm("Bon_09_PorticoYMastil", bm, "mc_deepslate_bricks"))

    # Cajas de pesca en cubierta de popa
    bm = bmesh.new()
    add_box(bm, Vector((-3.5, 1.0, 3.9)), Vector((1.6, 1.2, 1.0)))
    add_box(bm, Vector((-3.8, -1.1, 3.9)), Vector((1.6, 1.2, 1.0)))
    objs.append(make_obj_from_bm("Bon_10_CajasPesca", bm, "mc_spruce_planks"))

    bm = bmesh.new()
    add_box(bm, Vector((2.4, 0.0, 6.7)), Vector((2.2, 2.4, 0.7)))
    add_box(bm, Vector((-6.6, 0.0, 8.7)), Vector((0.6, 0.6, 0.6)))
    objs.append(make_obj_from_bm("Bon_11_Faroles", bm, "mc_glowstone"))

    rotate_objects(objs, -45.0)
    return objs


# ---------------------------------------------------------------------------
# 3. Balandro Velero Ligero "Espuma" (altura exact. 13 -> 14b, eslora ~12, flotación Z=2)
# ---------------------------------------------------------------------------

def build_velero_balandro() -> list[bpy.types.Object]:
    objs: list[bpy.types.Object] = []
    half_len = 5.9

    def bal_w(s: float) -> float:
        return 2.15 * (max(0.0, 1.0 - abs(s) ** 1.85) ** 0.55) if s >= 0 else 2.15 * (0.45 + 0.55 * (1.0 - abs(s) ** 2.2) ** 0.6)

    def bal_band(f0: float, f1: float, mat_name: str, obj_name: str) -> bpy.types.Object:
        bm = bmesh.new()
        rings = []
        for iu in range(14):
            s = -1.0 + 2.0 * iu / 13.0
            u = s * half_len
            mw = max(0.22, bal_w(s))
            sh = 3.15 + 0.55 * (s ** 2)
            kz = 0.0 + 0.65 * max(0.0, s - 0.5) ** 1.4
            zlo = kz + (sh - kz) * f0
            zhi = kz + (sh - kz) * f1
            ring = []
            for iv in range(4):
                z = zlo + (zhi - zlo) * (iv / 3.0)
                fh = (z - kz) / max(0.4, sh - kz)
                w = max(0.14, mw * (fh ** 0.45))
                ring.append(Vector((u, w, z)))
            for iv in range(3, -1, -1):
                z = zlo + (zhi - zlo) * (iv / 3.0)
                fh = (z - kz) / max(0.4, sh - kz)
                w = max(0.14, mw * (fh ** 0.45))
                ring.append(Vector((u, -w, z)))
            rings.append(ring)
        add_lofted_rings(bm, rings, cap_bottom=True, cap_top=True)
        return make_obj_from_bm(obj_name, bm, mat_name)

    objs.append(bal_band(0.0, 0.75, "mc_blue_concrete", "Bal_01_CascoAzul"))
    objs.append(bal_band(0.72, 1.0, "mc_white_concrete", "Bal_02_BordaBlanca"))

    bm = bmesh.new()
    for iu in range(8):
        s = -0.80 + 1.60 * iu / 7.0
        add_box(bm, Vector((s * half_len, 0.0, 2.75)), Vector((1.4, bal_w(s) * 1.4, 0.5)))
    objs.append(make_obj_from_bm("Bal_03_Cubierta", bm, "mc_oak_planks"))

    bm = bmesh.new()
    add_cylinder_segment(bm, Vector((0.3, 0.0, 2.7)), Vector((-0.1, 0.0, 13.0)), 0.25, 0.14, segs=6)
    add_cylinder_segment(bm, Vector((0.2, 0.0, 4.1)), Vector((-4.8, 0.0, 4.3)), 0.20, 0.16, segs=6)
    objs.append(make_obj_from_bm("Bal_04_MastilYBotavara", bm, "mc_spruce_log"))

    # Vela Marconi mayor + foque curvos
    bm_sail = bmesh.new()
    bm_trim = bmesh.new()
    main_grid: list[list[Vector]] = []
    for i in range(9):
        ti = i / 8.0
        p_luff = Vector((0.2, 0.0, 4.2)).lerp(Vector((-0.1, 0.0, 12.7)), ti)
        p_leech = Vector((-4.7, 0.0, 4.3)).lerp(Vector((-0.2, 0.0, 12.7)), ti)
        row = []
        for j in range(6):
            tj = j / 5.0
            pt = p_luff.lerp(p_leech, tj)
            pt.y += 0.95 * math.sin(math.pi * ti) * math.sin(math.pi * tj)
            row.append(pt)
        main_grid.append(row)
    add_thick_surface_grid(bm_sail, main_grid, thickness=0.38)

    jib_grid: list[list[Vector]] = []
    for i in range(7):
        ti = i / 6.0
        p_luff = Vector((5.5, 0.0, 3.6)).lerp(Vector((0.0, 0.0, 11.4)), ti)
        p_leech = Vector((1.0, 0.0, 3.6)).lerp(Vector((0.0, 0.0, 11.4)), ti)
        row = []
        for j in range(5):
            tj = j / 4.0
            pt = p_luff.lerp(p_leech, tj)
            pt.y += 0.65 * math.sin(math.pi * ti) * math.sin(math.pi * tj)
            row.append(pt)
        jib_grid.append(row)
    add_thick_surface_grid(bm_sail, jib_grid, thickness=0.36)
    objs.append(make_obj_from_bm("Bal_05_VelasBlancas", bm_sail, "mc_white_concrete"))

    stripe = [row[1:4] for row in main_grid[2:5]]
    for r in stripe:
        for k in range(len(r)):
            r[k] = r[k] + Vector((0.0, 0.24, 0.0))
    add_thick_surface_grid(bm_trim, stripe, thickness=0.36)
    objs.append(make_obj_from_bm("Bal_06_FranjaCeleste", bm_trim, "mc_light_blue_concrete"))

    bm = bmesh.new()
    add_box(bm, Vector((4.8, 0.0, 3.6)), Vector((0.55, 0.55, 0.55)))
    objs.append(make_obj_from_bm("Bal_07_Farol", bm, "mc_glowstone"))

    rotate_objects(objs, 35.0)
    return objs


# ---------------------------------------------------------------------------
# 4. Falucho Pesquero Pequeño "Brisa" (altura exact. 8 -> 9b, eslora ~10, flotación Z=1)
# ---------------------------------------------------------------------------

def build_falucho_costero() -> list[bpy.types.Object]:
    objs: list[bpy.types.Object] = []
    half_len = 4.9

    def fal_w(s: float) -> float:
        return 1.95 * (max(0.0, 1.0 - abs(s) ** 1.75) ** 0.55)

    bm_hull = bmesh.new()
    bm_trim = bmesh.new()
    for iu in range(12):
        s = -1.0 + 2.0 * iu / 11.0
        u = s * half_len
        w = max(0.35, fal_w(s))
        sh = 2.3 + 0.55 * (s ** 2)
        add_box(bm_hull, Vector((u, 0.0, 0.9)), Vector((0.95, w * 1.9, 1.8)))
        add_box(bm_trim, Vector((u, 0.0, sh - 0.15)), Vector((0.95, w * 2.0, 0.6)))
    objs.append(make_obj_from_bm("Fal_01_CascoTurquesa", bm_hull, "mc_cyan_concrete"))
    objs.append(make_obj_from_bm("Fal_02_BordaRoble", bm_trim, "mc_oak_planks"))

    bm = bmesh.new()
    add_cylinder_segment(bm, Vector((0.5, 0.0, 1.8)), Vector((0.2, 0.0, 8.0)), 0.24, 0.15, segs=6)
    add_cylinder_segment(bm, Vector((3.2, 0.0, 3.5)), Vector((-3.2, 0.0, 7.6)), 0.18, 0.14, segs=6)
    objs.append(make_obj_from_bm("Fal_03_Mastil", bm, "mc_spruce_log"))

    bm = bmesh.new()
    sail_g: list[list[Vector]] = []
    for i in range(6):
        ti = i / 5.0
        p0 = Vector((3.0, 0.0, 3.5)).lerp(Vector((-3.0, 0.0, 7.5)), ti)
        p1 = Vector((3.0, 0.0, 3.5)).lerp(Vector((-1.5, 0.0, 3.9)), ti)
        sail_g.append([p0.lerp(p1, j / 4.0) + Vector((0.0, 0.65 * math.sin(math.pi * ti) * math.sin(math.pi * j / 4.0), 0.0)) for j in range(5)])
    add_thick_surface_grid(bm, sail_g, thickness=0.36)
    objs.append(make_obj_from_bm("Fal_04_Vela", bm, "mc_quartz_block"))

    bm = bmesh.new()
    add_box(bm, Vector((-2.0, 0.0, 2.2)), Vector((1.2, 1.2, 0.8)))
    objs.append(make_obj_from_bm("Fal_05_Cajas", bm, "mc_spruce_planks"))

    bm = bmesh.new()
    add_box(bm, Vector((4.1, 0.0, 3.0)), Vector((0.55, 0.55, 0.55)))
    objs.append(make_obj_from_bm("Fal_06_Farol", bm, "mc_glowstone"))

    rotate_objects(objs, -72.0)
    return objs


# ---------------------------------------------------------------------------
# 5. Chalupa de Remos (altura exact. 3 -> 4b, eslora ~7, flotación Z=1)
# ---------------------------------------------------------------------------

def build_chalupa_remos() -> list[bpy.types.Object]:
    objs: list[bpy.types.Object] = []
    half_len = 3.3

    bm_hull = bmesh.new()
    bm_stripe = bmesh.new()
    bm_seats = bmesh.new()
    for iu in range(9):
        s = -1.0 + 2.0 * iu / 8.0
        w = max(0.35, 1.45 * (max(0.0, 1.0 - abs(s) ** 1.7) ** 0.55))
        add_box(bm_hull, Vector((s * half_len, 0.0, 0.7)), Vector((0.85, w * 1.9, 1.4)))
        add_box(bm_stripe, Vector((s * half_len, 0.0, 1.65)), Vector((0.85, w * 2.0, 0.45)))
    # Remos cruzados + bancos interiores
    add_box(bm_seats, Vector((0.0, 0.0, 1.5)), Vector((1.2, 1.8, 0.45)))
    add_cylinder_segment(bm_seats, Vector((0.4, 0.5, 1.8)), Vector((-1.4, 2.4, 1.1)), 0.16, 0.16, segs=6)
    add_cylinder_segment(bm_seats, Vector((0.4, -0.5, 1.8)), Vector((-1.4, -2.4, 1.1)), 0.16, 0.16, segs=6)
    objs.append(make_obj_from_bm("Chal_01_CascoMadera", bm_hull, "mc_spruce_planks"))
    objs.append(make_obj_from_bm("Chal_02_FileteRojo", bm_stripe, "mc_red_concrete"))
    objs.append(make_obj_from_bm("Chal_03_BancosYRemos", bm_seats, "mc_oak_planks"))

    bm = bmesh.new()
    add_box(bm, Vector((2.6, 0.0, 2.75)), Vector((0.5, 0.5, 0.5)))
    objs.append(make_obj_from_bm("Chal_04_Farolillo", bm, "mc_glowstone"))

    rotate_objects(objs, 15.0)
    return objs


def main() -> None:
    clear_scene()
    specs = [
        ("mercante_grande.obj", build_mercante_grande, Vector((-2.0, -50.0, -4.0))),     # (178, 58, -40)
        ("pesquero_bonitero.obj", build_pesquero_bonitero, Vector((24.0, -44.0, -2.0))), # (204, 60, -46)
        ("velero_balandro.obj", build_velero_balandro, Vector((-27.0, -42.0, -2.0))),    # (153, 60, -48)
        ("falucho_costero.obj", build_falucho_costero, Vector((15.0, -14.0, -1.0))),     # (195, 61, -76)
        ("chalupa_remos.obj", build_chalupa_remos, Vector((-6.0, -10.0, -1.0))),         # (174, 61, -80)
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

    blend_path = OUT_DIR / "villa_costera_fleet_scene.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
    print(f"[Blender] Escena de flota guardada: {blend_path}")


if __name__ == "__main__":
    main()
