#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Proyecto Villa Costera — Fase 2: Generador de Activos Marítimos Escultóricos en Blender 5.3.

Genera 5 modelos originales 3D (escala 1:1 = 1 bloque Minecraft) con materiales exactos
mc_<block_id> y exportación Wavefront (.obj + .mtl) lista para minecraft_mcp/geometry.py:
  1. faro_costero.obj       (altura 32, bastión octogonal + fuste cóncavo con espirales + fresnel + cúpula)
  2. velero_bergantin.obj   (altura 24, eslora ~26, doble curvatura, flotación Z=3, velas hinchadas)
  3. pesquero_costero.obj   (altura 13, eslora ~15, flotación Z=2, cabina curva y vela latina)
  4. grua_portuaria.obj     (altura 14, tambor de piedra, pluma en celosía, carga suspendida)
  5. baliza_espigon.obj     (altura 11, pedestal curvo + arcos luminosos + chapitel de cobre)

Además guarda villa_costera_phase2_scene.blend como escena de referencia para el videotutorial.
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


# ---------------------------------------------------------------------------
# Utilidades Blender 5.3
# ---------------------------------------------------------------------------

def clear_scene() -> None:
    """Limpia objetos, mallas y materiales sin descargar add-ons (nunca usar read_factory_settings)."""
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for mesh in list(bpy.data.meshes):
        bpy.data.meshes.remove(mesh, do_unlink=True)
    for mat in list(bpy.data.materials):
        bpy.data.materials.remove(mat, do_unlink=True)


_MAT_PALETTE_RGBA: dict[str, tuple[float, float, float, float]] = {
    "mc_stone_bricks": (0.48, 0.48, 0.49, 1.0),
    "mc_deepslate_bricks": (0.26, 0.27, 0.29, 1.0),
    "mc_polished_andesite": (0.55, 0.56, 0.56, 1.0),
    "mc_white_concrete": (0.85, 0.87, 0.88, 1.0),
    "mc_quartz_block": (0.92, 0.90, 0.86, 1.0),
    "mc_red_concrete": (0.62, 0.14, 0.14, 1.0),
    "mc_blue_concrete": (0.16, 0.22, 0.58, 1.0),
    "mc_yellow_concrete": (0.92, 0.68, 0.14, 1.0),
    "mc_orange_concrete": (0.86, 0.39, 0.08, 1.0),
    "mc_black_concrete": (0.06, 0.07, 0.09, 1.0),
    "mc_oak_planks": (0.64, 0.51, 0.30, 1.0),
    "mc_spruce_planks": (0.45, 0.33, 0.19, 1.0),
    "mc_dark_oak_planks": (0.27, 0.18, 0.10, 1.0),
    "mc_spruce_log": (0.25, 0.17, 0.09, 1.0),
    "mc_stripped_spruce_log": (0.48, 0.35, 0.21, 1.0),
    "mc_copper_block": (0.75, 0.42, 0.31, 1.0),
    "mc_weathered_copper": (0.42, 0.58, 0.46, 1.0),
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
    rgba = _MAT_PALETTE_RGBA.get(name, (0.6, 0.6, 0.6, 1.0))
    if bsdf is not None:
        bsdf.inputs["Base Color"].default_value = rgba
        if name in ("mc_sea_lantern", "mc_glowstone"):
            if "Emission Color" in bsdf.inputs:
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


def make_obj_from_bm(name: str, bm: bmesh.types.BMesh, mat_name: str, collection=None) -> bpy.types.Object:
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    (collection or bpy.context.scene.collection).objects.link(obj)
    obj.data.materials.append(get_mat(mat_name))
    return obj


def add_lofted_rings(bm: bmesh.types.BMesh, rings: list[list[Vector]], cap_bottom: bool = True, cap_top: bool = True) -> None:
    """Conecta una lista de anillos (mismo número de vértices) en malla cerrada."""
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
    length = vec.length
    if length < 1e-5:
        return
    z_axis = vec.normalized()
    up = Vector((0.0, 0.0, 1.0)) if abs(z_axis.z) < 0.9 else Vector((1.0, 0.0, 0.0))
    x_axis = up.cross(z_axis).normalized()
    y_axis = z_axis.cross(x_axis).normalized()

    rings = []
    for t, r in ((0.0, r0), (1.0, r1)):
        c = p0.lerp(p1, t)
        ring = []
        for k in range(segs):
            a = 2.0 * math.pi * k / segs
            ring.append(c + (x_axis * math.cos(a) + y_axis * math.sin(a)) * r)
        rings.append(ring)
    add_lofted_rings(bm, rings, cap_bottom=True, cap_top=True)


def add_thick_surface_grid(bm: bmesh.types.BMesh, grid: list[list[Vector]], thickness: float = 0.42) -> None:
    """Convierte una sábana 2D de puntos [nu][nv] en volumen estanco de doble cara con grosor."""
    nu = len(grid)
    nv = len(grid[0])
    normals: list[list[Vector]] = []
    for i in range(nu):
        row_n = []
        for j in range(nv):
            i0, i1 = max(0, i - 1), min(nu - 1, i + 1)
            j0, j1 = max(0, j - 1), min(nv - 1, j + 1)
            du = grid[i1][j] - grid[i0][j]
            dv = grid[i][j1] - grid[i][j0]
            n = du.cross(dv)
            if n.length < 1e-6:
                n = Vector((0.0, 1.0, 0.0))
            else:
                n.normalize()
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
    """Exporta la lista de objetos en orden estricto (base -> detalles) a models/<filename>."""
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
# MODELO 1: Faro Costero Original (Altura 32 bloques)
# ---------------------------------------------------------------------------

def build_faro_costero() -> list[bpy.types.Object]:
    objs: list[bpy.types.Object] = []

    # 1. Bastión octogonal acampanado de mampostería (z = 0..7.6)
    bm = bmesh.new()
    rings = []
    for k in range(11):
        t = k / 10.0
        z = t * 7.6
        r = 5.1 * (1.0 - 0.30 * (t ** 0.78))
        ring = []
        for s in range(8):
            a = math.pi / 8.0 + 2.0 * math.pi * s / 8.0
            ring.append(Vector((r * math.cos(a), r * math.sin(a), z)))
        rings.append(ring)
    add_lofted_rings(bm, rings)
    objs.append(make_obj_from_bm("Faro_01_Bastion", bm, "mc_stone_bricks"))

    # 2. Fuste cónico-hiperbólico cóncavo blanco (z = 7.2..22.4)
    bm = bmesh.new()
    rings = []
    for k in range(22):
        t = k / 21.0
        z = 7.2 + t * 15.2
        r = 3.55 * (1.0 - 0.33 * t) + 0.32 * math.sin(math.pi * (1.0 - t)) * (1.0 - t)
        if t > 0.85:
            r += 0.45 * ((t - 0.85) / 0.15) ** 1.4
        ring = []
        for s in range(32):
            a = 2.0 * math.pi * s / 32.0
            ring.append(Vector((r * math.cos(a), r * math.sin(a), z)))
        rings.append(ring)
    add_lofted_rings(bm, rings)
    objs.append(make_obj_from_bm("Faro_02_Fuste", bm, "mc_white_concrete"))

    # 3. Galería mirador circular en voladizo (z = 22.4..23.6)
    bm = bmesh.new()
    add_cylinder_segment(bm, Vector((0, 0, 22.3)), Vector((0, 0, 23.2)), 3.2, 4.35, segs=24)
    add_cylinder_segment(bm, Vector((0, 0, 23.2)), Vector((0, 0, 23.7)), 4.35, 4.25, segs=24)
    objs.append(make_obj_from_bm("Faro_03_GaleriaBase", bm, "mc_polished_andesite"))

    # 4. Contrafuertes curvos + ménsulas + montantes de linterna (deepslate_bricks)
    bm = bmesh.new()
    for s in range(8):
        a = 2.0 * math.pi * s / 8.0
        dir_v = Vector((math.cos(a), math.sin(a), 0.0))
        add_cylinder_segment(bm, dir_v * 5.2 + Vector((0, 0, 0.0)), dir_v * 3.75 + Vector((0, 0, 7.6)), 0.72, 0.45, segs=6)
    # Anillo de ménsulas bajo la galería
    add_cylinder_segment(bm, Vector((0, 0, 21.3)), Vector((0, 0, 22.45)), 2.55, 3.85, segs=16)
    # 6 montantes de la linterna (z = 24.0..28.3)
    for s in range(6):
        a = 2.0 * math.pi * s / 6.0
        p = Vector((2.95 * math.cos(a), 2.95 * math.sin(a), 0.0))
        add_cylinder_segment(bm, p + Vector((0, 0, 23.7)), p + Vector((0, 0, 28.4)), 0.36, 0.32, segs=6)
    objs.append(make_obj_from_bm("Faro_04_RefuerzosDeepslate", bm, "mc_deepslate_bricks"))

    # 5. Portal arqueado de madera + balaustrada de galería (dark_oak_planks)
    bm = bmesh.new()
    # Portal orientado hacia +X/+Y (45°, hacia pueblo y escalera)
    pa = math.radians(40.0)
    pdir = Vector((math.cos(pa), math.sin(pa), 0.0))
    ptan = Vector((-math.sin(pa), math.cos(pa), 0.0))
    base_door = pdir * 4.75
    add_box(bm, base_door + ptan * 1.15 + Vector((0, 0, 2.0)), Vector((1.2, 0.7, 3.8)), (0, 0, pa))
    add_box(bm, base_door - ptan * 1.15 + Vector((0, 0, 2.0)), Vector((1.2, 0.7, 3.8)), (0, 0, pa))
    add_box(bm, base_door + Vector((0, 0, 4.1)), Vector((1.4, 3.1, 0.9)), (0, 0, pa))
    # Balaustrada circular de la galería (16 postes + pasamanos octogonal/circular)
    for s in range(16):
        a = 2.0 * math.pi * s / 16.0
        p0 = Vector((4.05 * math.cos(a), 4.05 * math.sin(a), 23.6))
        add_cylinder_segment(bm, p0, p0 + Vector((0, 0, 1.15)), 0.25, 0.25, segs=6)
    for s in range(24):
        a0 = 2.0 * math.pi * s / 24.0
        a1 = 2.0 * math.pi * (s + 1) / 24.0
        p0 = Vector((4.05 * math.cos(a0), 4.05 * math.sin(a0), 24.75))
        p1 = Vector((4.05 * math.cos(a1), 4.05 * math.sin(a1), 24.75))
        add_cylinder_segment(bm, p0, p1, 0.28, 0.28, segs=6)
    objs.append(make_obj_from_bm("Faro_05_MaderaOscura", bm, "mc_dark_oak_planks"))

    # 6. Doble banda helicoidal carmesí 3D en el fuste (z = 7.8..21.2)
    bm = bmesh.new()
    for offset_ang in (0.0, math.pi):
        steps = 46
        prev_c = None
        for i in range(steps + 1):
            t = i / steps
            z = 7.9 + t * 13.0
            r_shaft = 3.55 * (1.0 - 0.33 * ((z - 7.2) / 15.2)) + 0.15
            ang = offset_ang + t * 1.45 * math.pi
            cur = Vector(((r_shaft + 0.22) * math.cos(ang), (r_shaft + 0.22) * math.sin(ang), z))
            if prev_c is not None:
                add_cylinder_segment(bm, prev_c, cur, 0.62, 0.62, segs=8)
            prev_c = cur
    objs.append(make_obj_from_bm("Faro_06_EspiralesRojas", bm, "mc_red_concrete"))

    # 7. Acristalamiento cilíndrico exterior de la linterna (light_blue_stained_glass)
    bm = bmesh.new()
    add_cylinder_segment(bm, Vector((0, 0, 23.8)), Vector((0, 0, 28.2)), 2.75, 2.70, segs=20)
    objs.append(make_obj_from_bm("Faro_07_CristalLinterna", bm, "mc_light_blue_stained_glass"))

    # 8. Lente de Fresnel luminosa (sea_lantern) + corazón glowstone + ventanas iluminadas
    bm = bmesh.new()
    add_cylinder_segment(bm, Vector((0, 0, 24.3)), Vector((0, 0, 27.8)), 2.1, 2.1, segs=16)
    objs.append(make_obj_from_bm("Faro_08_Fresnel", bm, "mc_sea_lantern"))

    bm = bmesh.new()
    add_cylinder_segment(bm, Vector((0, 0, 24.8)), Vector((0, 0, 27.3)), 1.45, 1.45, segs=12)
    # Farol cálido en el arco de entrada y 3 ventanas en el fuste
    add_box(bm, pdir * 4.8 + Vector((0, 0, 2.2)), Vector((0.9, 1.3, 2.2)), (0, 0, pa))
    for w_idx, (wz, wang) in enumerate(((11.5, 0.4), (15.5, 2.5), (19.0, 4.6))):
        wr = 3.25 - w_idx * 0.25
        wp = Vector((wr * math.cos(wang), wr * math.sin(wang), wz))
        add_box(bm, wp, Vector((0.85, 0.85, 1.5)), (0, 0, wang))
    objs.append(make_obj_from_bm("Faro_09_NucleoLuz", bm, "mc_glowstone"))

    # 9. Cúpula bulbosa en cobre oxidado (z = 28.1..30.9) + nervios + remate dorado (z = 30.8..32.0)
    bm = bmesh.new()
    rings = []
    for k in range(12):
        t = k / 11.0
        z = 28.1 + t * 2.8
        if t < 0.35:
            r = 3.05 + 0.28 * math.sin((t / 0.35) * math.pi)
        else:
            u = (t - 0.35) / 0.65
            r = max(0.25, 3.05 * math.cos(u * math.pi * 0.48))
        ring = []
        for s in range(20):
            a = 2.0 * math.pi * s / 20.0
            ring.append(Vector((r * math.cos(a), r * math.sin(a), z)))
        rings.append(ring)
    add_lofted_rings(bm, rings)
    objs.append(make_obj_from_bm("Faro_10_CupulaCobre", bm, "mc_oxidized_copper"))

    bm = bmesh.new()
    add_cylinder_segment(bm, Vector((0, 0, 30.6)), Vector((0, 0, 32.0)), 0.45, 0.18, segs=8)
    add_box(bm, Vector((0.6, 0.0, 31.65)), Vector((1.1, 0.28, 0.45)))
    objs.append(make_obj_from_bm("Faro_11_PinaculoOro", bm, "mc_gold_block"))

    return objs


# ---------------------------------------------------------------------------
# MODELO 2: Velero Bergantín Clásico (Altura 24, eslora ~26, flotación Z=3.0)
# ---------------------------------------------------------------------------

def build_velero_bergantin() -> list[bpy.types.Object]:
    objs: list[bpy.types.Object] = []
    half_len = 10.6

    def hull_half_width(s: float) -> float:
        # s = -1 stern, +1 bow
        if s >= 0.0:
            return 4.15 * (max(0.0, 1.0 - s ** 1.75) ** 0.55)
        return 4.15 * (0.42 + 0.58 * (1.0 - abs(s) ** 2.2) ** 0.6)

    def hull_sheer_z(s: float) -> float:
        # Altura de borda con arrufo pronunciado y castillo de popa
        base = 5.3 + 0.95 * (s ** 2)
        if s < -0.45:
            base += 1.45 * min(1.0, (-0.45 - s) / 0.25)
        if s > 0.65:
            base += 0.9 * ((s - 0.65) / 0.35)
        return base

    def make_hull_shell(z_frac_lo: float, z_frac_hi: float, mat_name: str, obj_name: str, cap_top: bool = False) -> bpy.types.Object:
        bm = bmesh.new()
        n_long = 22
        n_v = 7
        rings = []
        for iu in range(n_long):
            s = -1.0 + 2.0 * iu / (n_long - 1)
            u = s * half_len
            max_w = max(0.35, hull_half_width(s))
            sheer = hull_sheer_z(s)
            keel_z = 0.0 + 1.4 * max(0.0, s - 0.55) ** 1.5
            z_lo = keel_z + (sheer - keel_z) * z_frac_lo
            z_hi = keel_z + (sheer - keel_z) * z_frac_hi

            ring = []
            # Starboard up, then port down
            for iv in range(n_v):
                tv = iv / (n_v - 1)
                z = z_lo + (z_hi - z_lo) * tv
                frac_h = (z - keel_z) / max(0.5, sheer - keel_z)
                w = max(0.18, max_w * (frac_h ** 0.42))
                ring.append(Vector((u, w, z)))
            for iv in range(n_v - 1, -1, -1):
                tv = iv / (n_v - 1)
                z = z_lo + (z_hi - z_lo) * tv
                frac_h = (z - keel_z) / max(0.5, sheer - keel_z)
                w = max(0.18, max_w * (frac_h ** 0.42))
                ring.append(Vector((u, -w, z)))
            rings.append(ring)
        add_lofted_rings(bm, rings, cap_bottom=True, cap_top=True)
        return make_obj_from_bm(obj_name, bm, mat_name)

    # 1. Obra viva de cobre bajo línea de flotación (z = 0.0..3.0, cubre Z=0..3)
    objs.append(make_hull_shell(0.0, 0.52, "mc_copper_block", "Berg_01_ObraVivaCobre"))

    # 2. Obra muerta oscura del casco (z ≈ 2.8..5.5+)
    objs.append(make_hull_shell(0.48, 0.90, "mc_dark_oak_planks", "Berg_02_CascoOscuro"))

    # 3. Cintón y amura cálida en pícea + borda y cubierta en roble
    objs.append(make_hull_shell(0.86, 1.0, "mc_spruce_planks", "Berg_03_BordaSpruce"))

    bm = bmesh.new()
    # Cubierta principal (z ≈ 4.35) y cubierta del castillo de popa (z ≈ 6.35)
    for iu in range(18):
        s0 = -0.92 + 1.84 * iu / 18.0
        s1 = -0.92 + 1.84 * (iu + 1) / 18.0
        sm = 0.5 * (s0 + s1)
        u0, u1 = s0 * half_len, s1 * half_len
        w = max(0.5, hull_half_width(sm) * 0.85)
        deck_z = 6.35 if sm < -0.50 else 4.35
        add_box(bm, Vector((0.5 * (u0 + u1), 0.0, deck_z)), Vector(((u1 - u0) + 0.15, w * 2.0, 0.65)))
    objs.append(make_obj_from_bm("Berg_04_CubiertaRoble", bm, "mc_oak_planks"))

    # 4. Mástiles inclinados, bauprés, vergas y cofas
    bm = bmesh.new()
    # Palo mayor (u=-1.6, z=4.3..23.5, leve inclinación hacia popa)
    add_cylinder_segment(bm, Vector((-1.6, 0.0, 4.3)), Vector((-2.3, 0.0, 23.4)), 0.52, 0.25, segs=8)
    # Palo trinquete (u=+4.6, z=4.3..20.5)
    add_cylinder_segment(bm, Vector((4.6, 0.0, 4.3)), Vector((4.0, 0.0, 20.5)), 0.48, 0.24, segs=8)
    # Bauprés (u=+9.6..+15.4, z=5.1..8.0)
    add_cylinder_segment(bm, Vector((9.4, 0.0, 5.1)), Vector((15.4, 0.0, 8.2)), 0.40, 0.22, segs=8)
    # Botavara cangreja popa
    add_cylinder_segment(bm, Vector((-1.8, 0.0, 7.2)), Vector((-8.8, 0.0, 8.0)), 0.26, 0.20, segs=6)
    add_cylinder_segment(bm, Vector((-2.0, 0.0, 12.0)), Vector((-8.4, 0.0, 14.5)), 0.24, 0.18, segs=6)
    objs.append(make_obj_from_bm("Berg_05_Mastiles", bm, "mc_spruce_log"))

    bm = bmesh.new()
    # Vergas horizontales (transversales en Y) + cofas de vigía
    for mx, mz, yhalf in ((-1.85, 10.6, 5.6), (-2.05, 16.5, 4.4), (4.4, 9.6, 4.8), (4.2, 15.0, 3.8)):
        add_cylinder_segment(bm, Vector((mx, -yhalf, mz)), Vector((mx, yhalf, mz)), 0.24, 0.20, segs=6)
    add_box(bm, Vector((-1.95, 0.0, 13.8)), Vector((1.7, 2.2, 0.45)))
    add_box(bm, Vector((4.3, 0.0, 12.6)), Vector((1.5, 1.9, 0.45)))
    objs.append(make_obj_from_bm("Berg_06_VergasYCofas", bm, "mc_spruce_planks"))

    # 5. Velas 3D hinchadas por el viento hacia proa (+X) con curvatura doble
    bm_sail = bmesh.new()
    bm_stripe = bmesh.new()

    def build_curved_square_sail(x_top: float, x_bot: float, z_top: float, z_bot: float, half_w_top: float, half_w_bot: float, belly: float) -> None:
        nu, nv = 9, 11
        grid: list[list[Vector]] = []
        for i in range(nu):
            ti = i / (nu - 1)
            z = z_top - (z_top - z_bot) * ti
            x_base = x_top + (x_bot - x_top) * ti
            hw = half_w_top + (half_w_bot - half_w_top) * ti
            row: list[Vector] = []
            for j in range(nv):
                tj = j / (nv - 1)
                y = -hw + 2.0 * hw * tj
                bulge = belly * math.sin(math.pi * ti) * math.sin(math.pi * tj)
                row.append(Vector((x_base + bulge, y, z)))
            grid.append(row)
        add_thick_surface_grid(bm_sail, grid, thickness=0.45)
        # Franja central heráldica carmesí
        stripe_grid = [row[3:8] for row in grid[2:7]]
        for r in stripe_grid:
            for k in range(len(r)):
                r[k] = r[k] + Vector((0.28, 0.0, 0.0))
        add_thick_surface_grid(bm_stripe, stripe_grid, thickness=0.45)

    # Vela mayor + gavia mayor
    build_curved_square_sail(-1.85, -1.75, 10.6, 5.9, 5.2, 5.6, 2.1)
    build_curved_square_sail(-2.05, -1.90, 16.5, 11.4, 4.1, 4.7, 1.7)
    # Vela trinquete + velacho
    build_curved_square_sail(4.40, 4.55, 9.6, 5.7, 4.5, 4.9, 1.9)
    build_curved_square_sail(4.20, 4.35, 15.0, 10.4, 3.6, 4.1, 1.5)

    # Foque triangular en proa (entre trinquete alto y punta del bauprés)
    nu_j, nv_j = 8, 7
    jib_grid: list[list[Vector]] = []
    for i in range(nu_j):
        ti = i / (nu_j - 1)
        p_lead = Vector((4.2, 0.0, 17.5)).lerp(Vector((14.6, 0.0, 7.9)), ti)
        p_trail = Vector((4.2, 0.0, 17.5)).lerp(Vector((7.8, 0.0, 6.2)), ti)
        row = []
        for j in range(nv_j):
            tj = j / (nv_j - 1)
            pt = p_lead.lerp(p_trail, tj)
            bulge_y = 1.2 * math.sin(math.pi * ti) * math.sin(math.pi * tj)
            row.append(pt + Vector((0.3 * math.sin(math.pi * ti), bulge_y, 0.0)))
        jib_grid.append(row)
    add_thick_surface_grid(bm_sail, jib_grid, thickness=0.42)

    # Cangreja de popa curva
    spanker_grid: list[list[Vector]] = []
    for i in range(7):
        ti = i / 6.0
        p_top = Vector((-2.0, 0.0, 12.0)).lerp(Vector((-8.2, 0.0, 14.3)), ti)
        p_bot = Vector((-1.8, 0.0, 7.2)).lerp(Vector((-8.5, 0.0, 7.9)), ti)
        row = []
        for j in range(7):
            tj = j / 6.0
            pt = p_top.lerp(p_bot, tj)
            pt.y += 1.15 * math.sin(math.pi * ti) * math.sin(math.pi * tj)
            row.append(pt)
        spanker_grid.append(row)
    add_thick_surface_grid(bm_sail, spanker_grid, thickness=0.42)

    objs.append(make_obj_from_bm("Berg_07_VelasBlancas", bm_sail, "mc_white_concrete"))

    # Gallardete rojo en el tope del palo mayor
    add_box(bm_stripe, Vector((-3.5, 0.0, 23.3)), Vector((2.6, 0.35, 0.8)))
    objs.append(make_obj_from_bm("Berg_08_BandasRojas", bm_stripe, "mc_red_concrete"))

    # 6. Luces cálidas de camarote de popa y cubierta + mascarón dorado de proa
    bm = bmesh.new()
    for yy in (-1.3, 0.0, 1.3):
        add_box(bm, Vector((-10.2, yy, 5.7)), Vector((0.7, 0.7, 0.9)))
    add_box(bm, Vector((1.8, 0.0, 5.0)), Vector((0.65, 0.65, 0.75)))
    add_box(bm, Vector((-6.2, 0.0, 7.0)), Vector((0.65, 0.65, 0.75)))
    objs.append(make_obj_from_bm("Berg_09_FarolesCamarote", bm, "mc_glowstone"))

    bm = bmesh.new()
    add_cylinder_segment(bm, Vector((10.3, 0.0, 4.9)), Vector((11.9, 0.0, 5.8)), 0.45, 0.25, segs=6)
    add_box(bm, Vector((-2.3, 0.0, 23.7)), Vector((0.6, 0.6, 0.6)))
    objs.append(make_obj_from_bm("Berg_10_MascaronOro", bm, "mc_gold_block"))

    # Orientación diagonal orgánica en la bahía (-22° respecto al eje X)
    rotate_objects(objs, -22.0)
    return objs


# ---------------------------------------------------------------------------
# MODELO 3: Barco Pesquero Artesanal (Altura 13, eslora ~15, flotación Z=2.0)
# ---------------------------------------------------------------------------

def build_pesquero_costero() -> list[bpy.types.Object]:
    objs: list[bpy.types.Object] = []
    half_len = 6.8

    def boat_w(s: float) -> float:
        if s >= 0.0:
            return 2.65 * (max(0.0, 1.0 - s ** 1.7) ** 0.55)
        return 2.65 * (0.50 + 0.50 * (1.0 - abs(s) ** 2.1) ** 0.6)

    def boat_sheer(s: float) -> float:
        return 3.1 + 0.65 * (s ** 2) + (0.45 * max(0.0, s - 0.5) / 0.5)

    def build_boat_band(f0: float, f1: float, mat_name: str, obj_name: str) -> bpy.types.Object:
        bm = bmesh.new()
        rings = []
        for iu in range(16):
            s = -1.0 + 2.0 * iu / 15.0
            u = s * half_len
            mw = max(0.28, boat_w(s))
            sh = boat_sheer(s)
            kz = 0.0 + 0.7 * max(0.0, s - 0.55) ** 1.4
            zlo = kz + (sh - kz) * f0
            zhi = kz + (sh - kz) * f1
            ring = []
            for iv in range(5):
                z = zlo + (zhi - zlo) * (iv / 4.0)
                fh = (z - kz) / max(0.4, sh - kz)
                w = max(0.16, mw * (fh ** 0.45))
                ring.append(Vector((u, w, z)))
            for iv in range(4, -1, -1):
                z = zlo + (zhi - zlo) * (iv / 4.0)
                fh = (z - kz) / max(0.4, sh - kz)
                w = max(0.16, mw * (fh ** 0.45))
                ring.append(Vector((u, -w, z)))
            rings.append(ring)
        add_lofted_rings(bm, rings, cap_bottom=True, cap_top=True)
        return make_obj_from_bm(obj_name, bm, mat_name)

    # 1. Casco azul marino (sumergido hasta z=2)
    objs.append(build_boat_band(0.0, 0.62, "mc_blue_concrete", "Pesq_01_CascoAzul"))
    # 2. Franja blanca marinera bien legible en borda
    objs.append(build_boat_band(0.58, 0.88, "mc_white_concrete", "Pesq_02_BandaBlanca"))
    # 3. Regala y cubierta de roble
    objs.append(build_boat_band(0.85, 1.0, "mc_oak_planks", "Pesq_03_RegalaRoble"))

    bm = bmesh.new()
    for iu in range(10):
        s = -0.82 + 1.64 * iu / 9.0
        w = boat_w(s) * 0.65
        add_box(bm, Vector((s * half_len, 0.0, 2.55)), Vector((1.35, w * 2.0, 0.55)))
    # Cajas de pescado en proa
    add_box(bm, Vector((2.6, 0.55, 3.15)), Vector((1.0, 0.8, 0.7)))
    objs.append(make_obj_from_bm("Pesq_04_Cubierta", bm, "mc_oak_planks"))

    # 4. Cabina curva en pícea + techo abovedado oscuro + mástil
    bm = bmesh.new()
    add_box(bm, Vector((-3.2, 0.0, 4.05)), Vector((2.6, 2.3, 2.2)))
    objs.append(make_obj_from_bm("Pesq_05_Cabina", bm, "mc_spruce_planks"))

    bm = bmesh.new()
    add_box(bm, Vector((-3.2, 0.0, 5.25)), Vector((3.0, 2.7, 0.55)))
    objs.append(make_obj_from_bm("Pesq_06_TechoCabina", bm, "mc_dark_oak_planks"))

    bm = bmesh.new()
    add_cylinder_segment(bm, Vector((0.8, 0.0, 2.5)), Vector((0.3, 0.0, 12.2)), 0.30, 0.18, segs=6)
    # Antena oblicua latina
    add_cylinder_segment(bm, Vector((5.8, 0.0, 5.2)), Vector((-4.6, 0.0, 12.8)), 0.24, 0.16, segs=6)
    objs.append(make_obj_from_bm("Pesq_07_Mastil", bm, "mc_spruce_log"))

    # 5. Vela latina triangular curvada en ocre cálido (destaca en bahía)
    bm = bmesh.new()
    lateen: list[list[Vector]] = []
    for i in range(9):
        ti = i / 8.0
        p_spar = Vector((5.8, 0.0, 5.2)).lerp(Vector((-4.4, 0.0, 12.6)), ti)
        p_foot = Vector((5.8, 0.0, 5.2)).lerp(Vector((-2.6, 0.0, 5.8)), ti)
        row = []
        for j in range(7):
            tj = j / 6.0
            pt = p_spar.lerp(p_foot, tj)
            pt.y += 1.05 * math.sin(math.pi * ti) * math.sin(math.pi * tj)
            row.append(pt)
        lateen.append(row)
    add_thick_surface_grid(bm, lateen, thickness=0.40)
    objs.append(make_obj_from_bm("Pesq_08_VelaLatina", bm, "mc_yellow_concrete"))

    # Farol cálido de popa y puente
    bm = bmesh.new()
    add_box(bm, Vector((-1.9, 0.0, 4.4)), Vector((0.55, 0.9, 0.7)))
    add_box(bm, Vector((-6.2, 0.0, 3.8)), Vector((0.55, 0.55, 0.65)))
    objs.append(make_obj_from_bm("Pesq_09_Farol", bm, "mc_glowstone"))

    # Girado +26° para contraste natural en la rada
    rotate_objects(objs, 26.0)
    return objs


# ---------------------------------------------------------------------------
# MODELO 4: Grúa Portuaria Histórica (Altura 14, pluma apuntando Suroeste (-X,-Y))
# ---------------------------------------------------------------------------

def build_grua_portuaria() -> list[bpy.types.Object]:
    objs: list[bpy.types.Object] = []

    # 1. Tambor basamento octogonal de piedra (z=0..3.6)
    bm = bmesh.new()
    add_cylinder_segment(bm, Vector((0, 0, 0.0)), Vector((0, 0, 3.5)), 2.25, 1.95, segs=8)
    objs.append(make_obj_from_bm("Grua_01_TamborPiedra", bm, "mc_stone_bricks"))

    # 2. Caseta del torno de madera (z=3.4..6.6)
    bm = bmesh.new()
    add_box(bm, Vector((0.4, 0.4, 5.0)), Vector((3.0, 2.8, 3.0)), (0, 0, math.radians(45)))
    objs.append(make_obj_from_bm("Grua_02_CasetaMadera", bm, "mc_spruce_planks"))

    # 3. Tejadillo cónico oxidado sobre la caseta (z=6.4..8.4)
    bm = bmesh.new()
    add_cylinder_segment(bm, Vector((0.4, 0.4, 6.4)), Vector((0.4, 0.4, 8.4)), 2.15, 0.35, segs=8)
    objs.append(make_obj_from_bm("Grua_03_TejadoCobre", bm, "mc_oxidized_copper"))

    # 4. Pluma inclinada en celosía de madera oscura (apunta hacia (-X, -Y) = MC (-X, +Z) Suroeste)
    bm = bmesh.new()
    jib_base_l = Vector((-0.6, -1.2, 4.2))
    jib_base_r = Vector((-1.2, -0.6, 4.2))
    jib_tip = Vector((-5.5, -5.5, 13.6))
    add_cylinder_segment(bm, jib_base_l, jib_tip + Vector((0.15, -0.15, 0)), 0.36, 0.25, segs=6)
    add_cylinder_segment(bm, jib_base_r, jib_tip + Vector((-0.15, 0.15, 0)), 0.36, 0.25, segs=6)
    # Travesaños
    for frac in (0.25, 0.50, 0.75):
        p_l = jib_base_l.lerp(jib_tip, frac)
        p_r = jib_base_r.lerp(jib_tip, frac)
        add_cylinder_segment(bm, p_l, p_r, 0.22, 0.22, segs=6)
    # Mástil kingpost
    add_cylinder_segment(bm, Vector((0.2, 0.2, 6.4)), Vector((0.2, 0.2, 11.4)), 0.35, 0.28, segs=6)
    objs.append(make_obj_from_bm("Grua_04_PlumaMadera", bm, "mc_dark_oak_planks"))

    # 5. Herrajes, contrapeso, tirante y cable vertical de acero/pizarra
    bm = bmesh.new()
    # Contrapeso hacia el lado opuesto (+X, +Y)
    add_box(bm, Vector((2.1, 2.1, 4.8)), Vector((1.7, 1.7, 1.8)), (0, 0, math.radians(45)))
    # Tirante superior
    add_cylinder_segment(bm, Vector((0.2, 0.2, 11.2)), jib_tip, 0.20, 0.20, segs=6)
    # Cable vertical hasta z=5.8 (carga colgada de z=3.6..5.8, libre del suelo!)
    hook_xy = Vector((-5.5, -5.5, 0.0))
    add_cylinder_segment(bm, hook_xy + Vector((0, 0, 13.6)), hook_xy + Vector((0, 0, 5.8)), 0.20, 0.20, segs=6)
    # Anillo zócalo
    add_cylinder_segment(bm, Vector((0, 0, 0.0)), Vector((0, 0, 0.8)), 2.45, 2.35, segs=8)
    objs.append(make_obj_from_bm("Grua_05_HierroYCable", bm, "mc_deepslate_bricks"))

    # 6. Caja de carga suspendida + farol guía en punta de pluma
    bm = bmesh.new()
    add_box(bm, hook_xy + Vector((0, 0, 4.7)), Vector((2.1, 2.1, 2.0)), (0, 0, math.radians(20)))
    objs.append(make_obj_from_bm("Grua_06_CargaSuspendida", bm, "mc_oak_planks"))

    bm = bmesh.new()
    add_box(bm, hook_xy + Vector((0, 0, 14.0)), Vector((0.65, 0.65, 0.65)))
    objs.append(make_obj_from_bm("Grua_07_FaroPluma", bm, "mc_glowstone"))

    return objs


# ---------------------------------------------------------------------------
# MODELO 5: Baliza del Espigón Este (Altura 11 bloques)
# ---------------------------------------------------------------------------

def build_baliza_espigon() -> list[bpy.types.Object]:
    objs: list[bpy.types.Object] = []

    # 1. Pedestal acampanado de sillería (z=0..4.5)
    bm = bmesh.new()
    add_cylinder_segment(bm, Vector((0, 0, 0.0)), Vector((0, 0, 2.2)), 2.4, 1.85, segs=8)
    add_cylinder_segment(bm, Vector((0, 0, 2.2)), Vector((0, 0, 4.6)), 1.85, 1.70, segs=8)
    add_cylinder_segment(bm, Vector((0, 0, 7.2)), Vector((0, 0, 7.8)), 1.95, 1.95, segs=8)
    objs.append(make_obj_from_bm("Baliza_01_Piedra", bm, "mc_stone_bricks"))

    # 2. 4 pilares curvos en ángulo (deepslate_bricks)
    bm = bmesh.new()
    for s in range(4):
        a = math.pi / 4.0 + 2.0 * math.pi * s / 4.0
        p0 = Vector((1.75 * math.cos(a), 1.75 * math.sin(a), 4.4))
        p1 = Vector((1.75 * math.cos(a), 1.75 * math.sin(a), 7.4))
        add_cylinder_segment(bm, p0, p1, 0.42, 0.36, segs=6)
    add_cylinder_segment(bm, Vector((0, 0, 0.0)), Vector((0, 0, 0.8)), 2.55, 2.45, segs=8)
    objs.append(make_obj_from_bm("Baliza_02_Pilares", bm, "mc_deepslate_bricks"))

    # 3. Corazón luminoso (sea_lantern + glowstone)
    bm = bmesh.new()
    add_cylinder_segment(bm, Vector((0, 0, 4.8)), Vector((0, 0, 7.0)), 1.1, 1.1, segs=10)
    objs.append(make_obj_from_bm("Baliza_03_Linterna", bm, "mc_sea_lantern"))

    bm = bmesh.new()
    add_box(bm, Vector((0, 0, 5.9)), Vector((1.1, 1.1, 1.4)))
    objs.append(make_obj_from_bm("Baliza_04_NucleoLuz", bm, "mc_glowstone"))

    # 4. Chapitel curvo en cobre oxidado (z=7.7..10.3) + remate dorado (z=10.2..11.0)
    bm = bmesh.new()
    rings = []
    for k in range(9):
        t = k / 8.0
        z = 7.7 + t * 2.6
        r = max(0.22, 1.95 * ((1.0 - t) ** 0.72))
        rings.append([Vector((r * math.cos(2 * math.pi * s / 12), r * math.sin(2 * math.pi * s / 12), z)) for s in range(12)])
    add_lofted_rings(bm, rings)
    objs.append(make_obj_from_bm("Baliza_05_Cupula", bm, "mc_oxidized_copper"))

    bm = bmesh.new()
    add_cylinder_segment(bm, Vector((0, 0, 10.1)), Vector((0, 0, 11.0)), 0.32, 0.14, segs=6)
    objs.append(make_obj_from_bm("Baliza_06_FinialOro", bm, "mc_gold_block"))

    return objs


def main() -> None:
    clear_scene()

    specs = [
        ("faro_costero.obj", build_faro_costero, Vector((-27.0, -17.0, 13.0))),      # rel to (180,-90,62) -> (153, 75, -73)
        ("velero_bergantin.obj", build_velero_bergantin, Vector((3.0, -25.0, -3.0))), # (183, 59, -65)
        ("pesquero_costero.obj", build_pesquero_costero, Vector((-7.0, -17.0, -2.0))),# (173, 60, -73)
        ("grua_portuaria.obj", build_grua_portuaria, Vector((11.0, -7.0, 3.0))),      # (191, 65, -83)
        ("baliza_espigon.obj", build_baliza_espigon, Vector((27.0, -14.0, 7.0))),     # (207, 69, -76)
    ]

    exported: list[str] = []
    placed_groups: list[tuple[list[bpy.types.Object], Vector]] = []
    for fname, builder, scene_offset in specs:
        objs = builder()
        out_path = export_group_obj(objs, fname)
        verts_total = sum(len(o.data.vertices) for o in objs)
        faces_total = sum(len(o.data.polygons) for o in objs)
        print(f"[Blender] Exportado {out_path.name}: {len(objs)} partes, {verts_total} vertices, {faces_total} caras")
        exported.append(out_path.name)
        placed_groups.append((objs, scene_offset))

    # Colocar todos los modelos en sus coordenadas relativas en la escena .blend maestra
    for objs, off in placed_groups:
        for obj in objs:
            obj.location = off

    blend_path = OUT_DIR / "villa_costera_phase2_scene.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
    print(f"[Blender] Escena guardada: {blend_path}")


if __name__ == "__main__":
    main()
