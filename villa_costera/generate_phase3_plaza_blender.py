#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Proyecto Villa Costera — Fase 3: Plaza Mayor, Iglesia Costera y Ayuntamiento en Blender 5.3.

Esculpe 4 monumentos arquitectónicos originales (escala exacta 1:1 = 1 bloque Minecraft,
materiales mc_<block_id>, fachadas principales orientadas al Sur -Y Blender = +Z Minecraft):
  1. iglesia_costera.obj       (altura 30 -> 31b, nave abovedada, rosetón, cúpula y campanario)
  2. ayuntamiento_costero.obj  (altura 21 -> 22b, soportales arqueados, balcón, mansarda y torre reloj)
  3. fuente_plaza.obj          (altura 7  -> 8b,  pilón octogonal + cáliz + astrolabio dorado)
  4. arco_mirador.obj          (altura 10 -> 11b, arco-mirador transitable sobre la gran escalinata)

Guarda además villa_costera_phase3_scene.blend como escena de referencia.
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
    "mc_yellow_concrete": (0.92, 0.70, 0.16, 1.0),
    "mc_oak_planks": (0.64, 0.51, 0.30, 1.0),
    "mc_spruce_planks": (0.45, 0.33, 0.19, 1.0),
    "mc_dark_oak_planks": (0.27, 0.18, 0.10, 1.0),
    "mc_copper_block": (0.75, 0.42, 0.31, 1.0),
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
    """Arco en plano XZ (luz abierta a lo largo de X, profundidad en Y)."""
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
# 1. Iglesia Costera "Santa María del Mar" (altura exact. 30.0 -> 31b, fachada Sur -Y)
# ---------------------------------------------------------------------------

def build_iglesia_costera() -> list[bpy.types.Object]:
    objs: list[bpy.types.Object] = []

    # 1. Muros principales blancos de la nave (x = -5.4..+5.4, y = -5.6..+4.0, z = 3.0..11.2)
    # y ábside semicircular al Norte (y = +4.0..+7.8) + cuerpo blanco del campanario en esquina SO
    bm_white = bmesh.new()
    # Muros laterales (dejando hueco interior de la nave y hueco portal Sur)
    add_box(bm_white, Vector((-4.8, -0.8, 7.0)), Vector((1.2, 9.6, 8.2)))
    add_box(bm_white, Vector((4.8, -0.8, 7.0)), Vector((1.2, 9.6, 8.2)))
    # Fachada Sur sobre el portal (z = 4.8..13.5) y lados del portal
    add_box(bm_white, Vector((0.0, -5.6, 9.8)), Vector((10.6, 1.1, 7.4)))
    add_box(bm_white, Vector((-3.5, -5.6, 3.2)), Vector((3.6, 1.1, 4.4)))
    add_box(bm_white, Vector((3.5, -5.6, 3.2)), Vector((3.6, 1.1, 4.4)))
    # Ábside semicircular Norte (centro (0, 3.8), radio 4.4)
    add_cylinder_segment(bm_white, Vector((0.0, 3.8, 2.8)), Vector((0.0, 3.8, 10.6)), 4.4, 4.2, segs=16)
    # Fuste blanco ahusado del campanario en esquina SO (-4.7, -4.7, z = 7.5..19.0)
    add_cylinder_segment(bm_white, Vector((-4.7, -4.7, 7.5)), Vector((-4.7, -4.7, 19.0)), 2.35, 1.95, segs=8)
    objs.append(make_obj_from_bm("Iglesia_01_MurosBlancos", bm_white, "mc_white_concrete"))

    # 2. Basamento de sillería + columnas de campanario + arcos de portada (stone_bricks)
    bm_stone = bmesh.new()
    # Zócalo nave
    add_box(bm_stone, Vector((-4.9, -0.8, 1.5)), Vector((1.6, 10.2, 3.0)))
    add_box(bm_stone, Vector((4.9, -0.8, 1.5)), Vector((1.6, 10.2, 3.0)))
    add_box(bm_stone, Vector((-3.6, -5.7, 1.5)), Vector((3.6, 1.5, 3.0)))
    add_box(bm_stone, Vector((3.6, -5.7, 1.5)), Vector((3.6, 1.5, 3.0)))
    add_cylinder_segment(bm_stone, Vector((0.0, 3.8, 0.0)), Vector((0.0, 3.8, 3.0)), 4.65, 4.45, segs=16)
    # Piso nave sólido z=0..0.8
    add_box(bm_stone, Vector((0.0, -0.8, 0.4)), Vector((9.6, 9.6, 0.8)))
    # Bastión base del campanario (z = 0..7.8)
    add_cylinder_segment(bm_stone, Vector((-4.7, -4.7, 0.0)), Vector((-4.7, -4.7, 7.8)), 2.75, 2.40, segs=8)
    # Cuerpo abierto de campanas (4 pilares esquina + cornisa arriba, z = 19.2..24.2)
    for dx in (-1.35, 1.35):
        for dy in (-1.35, 1.35):
            add_box(bm_stone, Vector((-4.7 + dx, -4.7 + dy, 21.6)), Vector((0.9, 0.9, 4.8)))
    add_cylinder_segment(bm_stone, Vector((-4.7, -4.7, 23.6)), Vector((-4.7, -4.7, 24.4)), 2.45, 2.55, segs=8)
    # Archivolt exterior de portada Sur
    add_arch_span_x(bm_stone, 0.0, -6.1, 3.2, 2.0, 2.4, 1.3, 0.95, segs=12)
    objs.append(make_obj_from_bm("Iglesia_02_SilleriaPiedra", bm_stone, "mc_stone_bricks"))

    # 3. Contrafuertes en talud, zócalos de pizarra y marco del rosetón (deepslate_bricks)
    bm_deep = bmesh.new()
    for yy in (-2.8, 0.2, 3.2):
        for sx in (-1.0, 1.0):
            add_cylinder_segment(bm_deep, Vector((sx * 5.8, yy, 0.0)), Vector((sx * 5.2, yy, 10.6)), 0.72, 0.45, segs=6)
    # Contrafuertes del campanario
    for ang_deg in (45, 135, 225, 315):
        a = math.radians(ang_deg)
        c = Vector((-4.7, -4.7, 0.0))
        add_cylinder_segment(bm_deep, c + Vector((2.9 * math.cos(a), 2.9 * math.sin(a), 0.0)), c + Vector((2.2 * math.cos(a), 2.2 * math.sin(a), 8.2)), 0.60, 0.35, segs=6)
    # Anillo cornisa campanario
    add_cylinder_segment(bm_deep, Vector((-4.7, -4.7, 18.6)), Vector((-4.7, -4.7, 19.3)), 2.0, 2.6, segs=8)
    # Anillo del rosetón en fachada Sur (z = 10.8, y = -6.25)
    for k in range(18):
        a = 2.0 * math.pi * k / 18.0
        add_box(bm_deep, Vector((2.35 * math.cos(a), -6.25, 10.8 + 2.35 * math.sin(a))), Vector((0.75, 0.85, 0.75)))
    objs.append(make_obj_from_bm("Iglesia_03_ContrafuertesPizarra", bm_deep, "mc_deepslate_bricks"))

    # 4. Pilastras y remates de cuarzo + frontón curvo Sur (mc_quartz_block)
    bm_qz = bmesh.new()
    for sx in (-1.0, 1.0):
        add_box(bm_qz, Vector((sx * 5.2, -5.8, 8.0)), Vector((0.95, 1.1, 10.0)))
    # Frontón curvo en lo alto de la fachada Sur
    add_arch_span_x(bm_qz, 0.0, -5.8, 12.2, 4.8, 3.2, 1.1, 1.0, segs=14)
    objs.append(make_obj_from_bm("Iglesia_04_Cuarzo", bm_qz, "mc_quartz_block"))

    # 5. Bóveda de cañón en teja costera terracota (z = 10.5..16.2) + ábside cónico
    bm_roof = bmesh.new()
    n_arc = 14
    rings_roof = []
    for yy in (-6.0, -3.5, -1.0, 1.5, 4.2):
        ring = []
        for i in range(n_arc + 1):
            a = math.pi * i / n_arc
            ring.append(Vector((-5.6 * math.cos(a), yy, 10.6 + 5.2 * math.sin(a))))
        for i in range(n_arc, -1, -1):
            a = math.pi * i / n_arc
            ring.append(Vector((-4.6 * math.cos(a), yy, 10.4 + 4.3 * math.sin(a))))
        rings_roof.append(ring)
    add_lofted_rings(bm_roof, rings_roof, cap_bottom=True, cap_top=True)
    # Tejado cónico del ábside Norte
    add_cylinder_segment(bm_roof, Vector((0.0, 3.8, 10.5)), Vector((0.0, 3.8, 14.2)), 4.6, 0.45, segs=16)
    objs.append(make_obj_from_bm("Iglesia_05_BovedaTerracota", bm_roof, "mc_terracotta"))

    # 6. Puertas de roble oscuro en portal Sur (retranqueadas en y = -5.2)
    bm_door = bmesh.new()
    add_box(bm_door, Vector((0.0, -5.1, 2.4)), Vector((3.2, 0.85, 4.6)))
    objs.append(make_obj_from_bm("Iglesia_06_PortalMadera", bm_door, "mc_dark_oak_planks"))

    # 7. Vidrieras y rosetón azul + detalles rojo/amarillo
    bm_glass = bmesh.new()
    add_cylinder_segment(bm_glass, Vector((0.0, -6.55, 10.8)), Vector((0.0, -5.85, 10.8)), 1.75, 1.75, segs=14)
    # Ventanales laterales altos en nave
    for yy in (-1.3, 1.7):
        for sx in (-5.0, 5.0):
            add_box(bm_glass, Vector((sx, yy, 6.8)), Vector((1.1, 1.2, 3.4)))
    objs.append(make_obj_from_bm("Iglesia_07_Vidrieras", bm_glass, "mc_light_blue_stained_glass"))

    bm_red = bmesh.new()
    for k in range(6):
        a = 2.0 * math.pi * k / 6.0
        add_box(bm_red, Vector((1.35 * math.cos(a), -6.28, 10.8 + 1.35 * math.sin(a))), Vector((0.55, 0.65, 0.55)))
    objs.append(make_obj_from_bm("Iglesia_08_RosetonCarmesi", bm_red, "mc_red_concrete"))

    # 8. Cúpula de crucero + chapitel bulboso del campanario en cobre oxidado
    bm_cop = bmesh.new()
    # Cúpula crucero sobre la bóveda (centro (0, 0.5), z=15.0..19.5)
    c_rings = []
    for k in range(8):
        t = k / 7.0
        z = 15.0 + t * 4.2
        r = max(0.25, 2.4 * math.cos(t * math.pi * 0.46))
        c_rings.append([Vector((r * math.cos(2 * math.pi * s / 12), 0.5 + r * math.sin(2 * math.pi * s / 12), z)) for s in range(12)])
    add_lofted_rings(bm_cop, c_rings)
    # Chapitel bulboso del campanario (-4.7, -4.7, z = 24.3..28.6)
    s_rings = []
    for k in range(10):
        t = k / 9.0
        z = 24.3 + t * 4.3
        if t < 0.35:
            r = 2.15 + 0.35 * math.sin((t / 0.35) * math.pi)
        else:
            u = (t - 0.35) / 0.65
            r = max(0.20, 2.15 * ((1.0 - u) ** 0.85))
        s_rings.append([Vector((-4.7 + r * math.cos(2 * math.pi * s / 12), -4.7 + r * math.sin(2 * math.pi * s / 12), z)) for s in range(12)])
    add_lofted_rings(bm_cop, s_rings)
    objs.append(make_obj_from_bm("Iglesia_09_CupulasCobre", bm_cop, "mc_oxidized_copper"))

    # 9. Luces interiores y rosetón luminoso (glowstone) + campana y cruces doradas (gold_block)
    bm_glow = bmesh.new()
    add_box(bm_glow, Vector((0.0, -5.85, 10.8)), Vector((1.2, 0.8, 1.2)))
    add_box(bm_glow, Vector((-2.3, -6.1, 3.0)), Vector((0.65, 0.65, 0.75)))
    add_box(bm_glow, Vector((2.3, -6.1, 3.0)), Vector((0.65, 0.65, 0.75)))
    add_box(bm_glow, Vector((0.0, 0.0, 5.5)), Vector((2.2, 4.0, 1.0)))
    objs.append(make_obj_from_bm("Iglesia_10_Luces", bm_glow, "mc_glowstone"))

    bm_gold = bmesh.new()
    # Campana dorada dentro del campanario (z = 20.8..22.5)
    add_cylinder_segment(bm_gold, Vector((-4.7, -4.7, 20.9)), Vector((-4.7, -4.7, 22.5)), 0.85, 0.45, segs=8)
    # Cruz y pináculo del campanario hasta z = 30.0 exacto
    add_cylinder_segment(bm_gold, Vector((-4.7, -4.7, 28.4)), Vector((-4.7, -4.7, 30.0)), 0.35, 0.20, segs=6)
    add_box(bm_gold, Vector((-4.7, -4.7, 29.4)), Vector((1.3, 0.35, 0.35)))
    # Remate cúpula crucero
    add_cylinder_segment(bm_gold, Vector((0.0, 0.5, 19.0)), Vector((0.0, 0.5, 20.5)), 0.28, 0.15, segs=6)
    objs.append(make_obj_from_bm("Iglesia_11_CampanaYCruces", bm_gold, "mc_gold_block"))

    return objs


# ---------------------------------------------------------------------------
# 2. Ayuntamiento Costero (altura exact. 21.0 -> 22b, fachada Sur -Y)
# ---------------------------------------------------------------------------

def build_ayuntamiento_costero() -> list[bpy.types.Object]:
    objs: list[bpy.types.Object] = []

    # 1. Soportales arqueados y base de sillería (x = -6.6..+6.6, y = -5.4..+5.0, z = 0..4.8)
    bm_stone = bmesh.new()
    # Suelo porticado
    add_box(bm_stone, Vector((0.0, -0.2, 0.35)), Vector((13.4, 10.6, 0.7)))
    # 4 pilares frontales de los soportales (y = -5.0)
    for px in (-6.0, -2.0, 2.0, 6.0):
        add_box(bm_stone, Vector((px, -5.0, 2.4)), Vector((1.15, 1.15, 4.4)))
    # 3 arcos abiertos al Sur entre los pilares
    for ax in (-4.0, 0.0, 4.0):
        add_arch_span_x(bm_stone, ax, -5.0, 2.6, 1.45, 1.55, 1.1, 0.85, segs=10)
    # Muro trasero y laterales cerrados del soportal (parte de abajo en piedra trasera; muro retranqueado del soportal en arenisca para dar contraste a los 3 arcos)
    add_box(bm_stone, Vector((0.0, 4.6, 2.5)), Vector((13.0, 1.1, 4.8)))
    add_box(bm_stone, Vector((-6.0, 1.2, 2.5)), Vector((1.15, 7.6, 4.8)))
    add_box(bm_stone, Vector((6.0, 1.2, 2.5)), Vector((1.15, 7.6, 4.8)))
    objs.append(make_obj_from_bm("Ayto_01_SoportalesPiedra", bm_stone, "mc_stone_bricks"))

    # 2. Planta noble y muro retranqueado del soportal en arenisca suave (contrasta los 3 arcos de piedra!)
    bm_sand = bmesh.new()
    add_box(bm_sand, Vector((0.0, -0.2, 7.6)), Vector((12.8, 10.2, 5.6)))
    add_box(bm_sand, Vector((-3.8, -2.2, 2.5)), Vector((4.6, 1.0, 4.8)))
    add_box(bm_sand, Vector((3.8, -2.2, 2.5)), Vector((4.6, 1.0, 4.8)))
    objs.append(make_obj_from_bm("Ayto_02_PlantaNobleArenisca", bm_sand, "mc_smooth_sandstone"))

    # 3. Pilastras blancas, cornisas y tambor del torreón del reloj (z = 4.6..18.2)
    bm_white = bmesh.new()
    for px in (-6.1, -2.2, 2.2, 6.1):
        add_box(bm_white, Vector((px, -5.15, 7.7)), Vector((0.95, 0.9, 5.6)))
    add_box(bm_white, Vector((0.0, -0.2, 4.9)), Vector((13.5, 10.8, 0.65)))
    add_box(bm_white, Vector((0.0, -0.2, 10.5)), Vector((13.8, 11.0, 0.7)))
    # Torreón central del reloj (x = -2.0..+2.0, y = -3.8..+0.2, z = 13.8..18.2)
    add_box(bm_white, Vector((0.0, -1.8, 16.0)), Vector((3.8, 3.8, 4.4)))
    objs.append(make_obj_from_bm("Ayto_03_PilastrasYTorreon", bm_white, "mc_white_concrete"))

    # 4. Cubierta curva a la mansarda en pizarra (z = 10.7..14.4)
    bm_deep = bmesh.new()
    rings = []
    for k in range(7):
        t = k / 6.0
        z = 10.7 + t * 3.7
        curve = 1.0 - 0.34 * (t ** 0.72)
        hx = 7.0 * curve
        hy = 5.6 * curve
        rings.append([
            Vector((-hx, -hy - 0.2, z)),
            Vector((hx, -hy - 0.2, z)),
            Vector((hx, hy - 0.2, z)),
            Vector((-hx, hy - 0.2, z)),
        ])
    add_lofted_rings(bm_deep, rings, cap_bottom=True, cap_top=True)
    # Zócalos de esquina en planta baja
    for px in (-6.0, 6.0):
        add_box(bm_deep, Vector((px, -5.0, 0.55)), Vector((1.35, 1.35, 1.1)))
    objs.append(make_obj_from_bm("Ayto_04_MansardaPizarra", bm_deep, "mc_deepslate_bricks"))

    # 5. Balcón consistorial volado y puertas en madera oscura (dark_oak_planks / oak_planks)
    bm_wood = bmesh.new()
    add_box(bm_wood, Vector((0.0, -6.1, 5.1)), Vector((5.8, 2.0, 0.55)))
    add_box(bm_wood, Vector((0.0, -6.9, 5.8)), Vector((5.8, 0.45, 1.0)))
    add_box(bm_wood, Vector((-2.7, -6.1, 5.8)), Vector((0.45, 2.0, 1.0)))
    add_box(bm_wood, Vector((2.7, -6.1, 5.8)), Vector((0.45, 2.0, 1.0)))
    # Puerta principal dentro del soportal
    add_box(bm_wood, Vector((0.0, -2.2, 2.4)), Vector((2.6, 0.8, 4.2)))
    objs.append(make_obj_from_bm("Ayto_05_BalconMadera", bm_wood, "mc_dark_oak_planks"))

    # 6. Ventanales planta noble en cristal azul
    bm_glass = bmesh.new()
    for wx in (-4.1, 0.0, 4.1):
        add_box(bm_glass, Vector((wx, -5.3, 7.6)), Vector((1.7, 0.65, 3.1)))
    for wx in (-4.1, 4.1):
        add_box(bm_glass, Vector((wx, 4.9, 7.6)), Vector((1.7, 0.65, 3.1)))
    objs.append(make_obj_from_bm("Ayto_06_Ventanales", bm_glass, "mc_light_blue_stained_glass"))

    # 7. Cúpula de cobre oxidado del torreón + corona de mansarda (z = 18.1..20.1)
    bm_cop = bmesh.new()
    add_box(bm_cop, Vector((0.0, -0.2, 14.3)), Vector((9.8, 7.8, 0.55)))
    c_rings = []
    for k in range(8):
        t = k / 7.0
        z = 18.1 + t * 2.1
        r = max(0.25, 2.25 * math.cos(t * math.pi * 0.46))
        c_rings.append([Vector((r * math.cos(2 * math.pi * s / 10), -1.8 + r * math.sin(2 * math.pi * s / 10), z)) for s in range(10)])
    add_lofted_rings(bm_cop, c_rings)
    objs.append(make_obj_from_bm("Ayto_07_CupulaCobre", bm_cop, "mc_oxidized_copper"))

    # 8. Reloj luminoso (sea_lantern + bisel gold_block) + luces soportales + pináculo (z = 21.0 exacto)
    bm_sea = bmesh.new()
    add_cylinder_segment(bm_sea, Vector((0.0, -3.75, 16.3)), Vector((0.0, -3.15, 16.3)), 1.0, 1.0, segs=12)
    objs.append(make_obj_from_bm("Ayto_08_EsferaReloj", bm_sea, "mc_sea_lantern"))

    bm_glow = bmesh.new()
    for ax in (-4.0, 0.0, 4.0):
        add_box(bm_glow, Vector((ax, -3.6, 4.2)), Vector((0.75, 0.75, 0.75)))
    add_box(bm_glow, Vector((0.0, -5.6, 6.8)), Vector((0.7, 0.7, 0.7)))
    objs.append(make_obj_from_bm("Ayto_09_Luces", bm_glow, "mc_glowstone"))

    bm_gold = bmesh.new()
    for k in range(8):
        a = 2.0 * math.pi * k / 8.0
        add_box(bm_gold, Vector((1.15 * math.cos(a), -3.78, 16.3 + 1.15 * math.sin(a))), Vector((0.45, 0.5, 0.45)))
    add_cylinder_segment(bm_gold, Vector((0.0, -1.8, 20.0)), Vector((0.0, -1.8, 21.0)), 0.32, 0.16, segs=6)
    objs.append(make_obj_from_bm("Ayto_10_RelojYPinaculoOro", bm_gold, "mc_gold_block"))

    return objs


# ---------------------------------------------------------------------------
# 3. Fuente "Rosa de los Vientos" (altura exact. 7.0 -> 8b, diámetro ~5.8)
# ---------------------------------------------------------------------------

def build_fuente_plaza() -> list[bpy.types.Object]:
    objs: list[bpy.types.Object] = []

    # Pilón octogonal hueco exterior (bordillo z=0..1.3, radio 2.95) + pedestal central
    bm_stone = bmesh.new()
    for s in range(8):
        a = 2.0 * math.pi * s / 8.0
        px, py = 2.75 * math.cos(a), 2.75 * math.sin(a)
        add_box(bm_stone, Vector((px, py, 0.65)), Vector((1.05, 2.35, 1.3)), (0.0, 0.0, a))
    add_cylinder_segment(bm_stone, Vector((0, 0, 0.0)), Vector((0, 0, 2.4)), 1.05, 0.80, segs=8)
    objs.append(make_obj_from_bm("Fuente_01_PilonPiedra", bm_stone, "mc_stone_bricks"))

    bm_qz = bmesh.new()
    # Taza baja y taza alta en cáliz
    add_cylinder_segment(bm_qz, Vector((0, 0, 2.3)), Vector((0, 0, 3.2)), 0.90, 1.75, segs=12)
    add_cylinder_segment(bm_qz, Vector((0, 0, 3.2)), Vector((0, 0, 4.9)), 0.55, 0.45, segs=8)
    add_cylinder_segment(bm_qz, Vector((0, 0, 4.9)), Vector((0, 0, 5.5)), 0.45, 1.05, segs=10)
    objs.append(make_obj_from_bm("Fuente_02_CalizCuarzo", bm_qz, "mc_quartz_block"))

    bm_cop = bmesh.new()
    for s in range(4):
        a = math.pi / 4.0 + 2.0 * math.pi * s / 4.0
        add_box(bm_cop, Vector((1.15 * math.cos(a), 1.15 * math.sin(a), 2.2)), Vector((0.55, 0.55, 1.2)), (0.0, 0.0, a))
    objs.append(make_obj_from_bm("Fuente_03_VolutasCobre", bm_cop, "mc_oxidized_copper"))

    bm_sea = bmesh.new()
    add_cylinder_segment(bm_sea, Vector((0, 0, 5.4)), Vector((0, 0, 6.2)), 0.55, 0.55, segs=8)
    objs.append(make_obj_from_bm("Fuente_04_LuzAgua", bm_sea, "mc_sea_lantern"))

    bm_gold = bmesh.new()
    add_cylinder_segment(bm_gold, Vector((0, 0, 6.1)), Vector((0, 0, 7.0)), 0.35, 0.14, segs=6)
    add_box(bm_gold, Vector((0, 0, 6.55)), Vector((1.2, 0.32, 0.32)))
    add_box(bm_gold, Vector((0, 0, 6.55)), Vector((0.32, 1.2, 0.32)))
    objs.append(make_obj_from_bm("Fuente_05_AstrolabioOro", bm_gold, "mc_gold_block"))

    return objs


# ---------------------------------------------------------------------------
# 4. Arco-Mirador "Puerta del Puerto" (altura exact. 10.0 -> 11b, luz interior 5b ancho)
# ---------------------------------------------------------------------------

def build_arco_mirador() -> list[bpy.types.Object]:
    objs: list[bpy.types.Object] = []

    # Pilares laterales separados en x = -3.9 y +3.9 (dejan X=-2.8..+2.8 = 179..183 totalmente transitable!)
    bm_stone = bmesh.new()
    for sx in (-1.0, 1.0):
        add_box(bm_stone, Vector((sx * 3.9, 0.0, 2.7)), Vector((1.7, 2.4, 5.4)))
    add_arch_span_x(bm_stone, 0.0, 0.0, 5.0, 3.4, 2.8, 2.2, 1.1, segs=12)
    objs.append(make_obj_from_bm("Arco_01_Piedra", bm_stone, "mc_stone_bricks"))

    bm_deep = bmesh.new()
    for sx in (-1.0, 1.0):
        add_box(bm_deep, Vector((sx * 3.9, 0.0, 0.55)), Vector((1.9, 2.6, 1.1)))
        add_box(bm_deep, Vector((sx * 3.9, 0.0, 5.1)), Vector((1.9, 2.6, 0.65)))
    objs.append(make_obj_from_bm("Arco_02_ZocalosPizarra", bm_deep, "mc_deepslate_bricks"))

    bm_qz = bmesh.new()
    add_arch_span_x(bm_qz, 0.0, 0.0, 5.0, 2.9, 2.3, 2.35, 0.75, segs=12)
    objs.append(make_obj_from_bm("Arco_03_MolduraCuarzo", bm_qz, "mc_quartz_block"))

    bm_cop = bmesh.new()
    add_arch_span_x(bm_cop, 0.0, 0.0, 5.2, 4.1, 3.5, 2.6, 0.85, segs=14)
    objs.append(make_obj_from_bm("Arco_04_CresteriaCobre", bm_cop, "mc_oxidized_copper"))

    bm_gold = bmesh.new()
    add_cylinder_segment(bm_gold, Vector((0.0, 0.0, 8.9)), Vector((0.0, 0.0, 10.0)), 0.35, 0.16, segs=6)
    add_box(bm_gold, Vector((0.0, 0.0, 8.3)), Vector((0.9, 2.7, 0.8)))
    objs.append(make_obj_from_bm("Arco_05_ClaveYPinaculoOro", bm_gold, "mc_gold_block"))

    bm_glow = bmesh.new()
    add_box(bm_glow, Vector((0.0, 0.0, 6.8)), Vector((0.65, 0.65, 0.75)))
    objs.append(make_obj_from_bm("Arco_06_FarolCentral", bm_glow, "mc_glowstone"))

    return objs


def main() -> None:
    clear_scene()
    # Coordenadas relativas al centro (180, 75, -112) para la escena .blend de referencia
    specs = [
        ("iglesia_costera.obj", build_iglesia_costera, Vector((-9.0, 6.0, 1.0))),        # (171, 76, -118)
        ("ayuntamiento_costero.obj", build_ayuntamiento_costero, Vector((11.0, 6.0, 1.0))), # (191, 76, -118)
        ("fuente_plaza.obj", build_fuente_plaza, Vector((1.0, -3.0, 1.0))),              # (181, 76, -109)
        ("arco_mirador.obj", build_arco_mirador, Vector((1.0, -12.0, -5.0))),            # (181, 70, -100)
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

    blend_path = OUT_DIR / "villa_costera_phase3_scene.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
    print(f"[Blender] Escena Fase 3 guardada: {blend_path}")


if __name__ == "__main__":
    main()
