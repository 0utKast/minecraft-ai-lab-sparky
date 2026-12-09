#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Generates two rich multi-material 3D .obj + .mtl assets via Blender 5.3 headless:
1) assets/models/cohete_retro.obj  — Retro-futuristic rocket with swept fins, portholes, nozzle & flame
2) assets/models/suzanne_dorada.obj — Golden subdivided Blender Suzanne bust with glowing eyes & pedestal
"""

import math
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix

OUT_DIR = Path(r"c:\proyectos_python\Mods_Minecraft\assets\models")


def reset_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)


def make_material(name: str, rgb: tuple[float, float, float], emit_rgb: tuple[float, float, float] | None = None):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf is not None:
        bsdf.inputs["Base Color"].default_value = (rgb[0], rgb[1], rgb[2], 1.0)
        if emit_rgb is not None:
            if "Emission Color" in bsdf.inputs:
                bsdf.inputs["Emission Color"].default_value = (emit_rgb[0], emit_rgb[1], emit_rgb[2], 1.0)
            if "Emission Strength" in bsdf.inputs:
                bsdf.inputs["Emission Strength"].default_value = 2.0
    return mat


def export_obj(filepath: Path) -> None:
    filepath.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.wm.obj_export(
        filepath=str(filepath),
        export_selected_objects=True,
        export_materials=True,
        export_triangulated_mesh=True,
        up_axis="Y",
        forward_axis="NEGATIVE_Z",
    )


def build_retro_rocket() -> Path:
    reset_scene()

    m_white = make_material("mc_white_concrete", (0.85, 0.87, 0.88))
    m_red = make_material("mc_red_concrete", (0.68, 0.14, 0.14))
    m_gold = make_material("mc_gold_block", (0.95, 0.80, 0.22))
    m_dark = make_material("mc_deepslate_bricks", (0.24, 0.25, 0.27))
    m_cyan_glow = make_material("mc_sea_lantern", (0.65, 0.85, 0.88), emit_rgb=(0.55, 0.90, 0.95))
    m_flame = make_material("mc_glowstone", (0.95, 0.72, 0.24), emit_rgb=(0.95, 0.65, 0.15))

    # 1. Fuselage lathe profile (Z-up in Blender, exported Y-up)
    # Profile points (radius, z)
    profile = [
        (0.55, 0.90),
        (0.95, 1.50),
        (1.18, 2.35),
        (1.22, 3.25),
        (1.12, 4.15),
        (0.92, 4.95),
        (0.62, 5.65),
        (0.28, 6.25),
        (0.06, 6.75),
        (0.03, 7.20),
    ]
    segs = 32
    mesh = bpy.data.meshes.new("FuselageMesh")
    bm = bmesh.new()
    rings = []
    for rad, z in profile:
        ring = []
        for s in range(segs):
            a = 2.0 * math.pi * s / segs
            ring.append(bm.verts.new((rad * math.cos(a), rad * math.sin(a), z)))
        rings.append(ring)

    # Bottom cap and top cap
    v_bot = bm.verts.new((0.0, 0.0, 0.90))
    v_top = bm.verts.new((0.0, 0.0, 7.35))

    # Build quad faces and assign material index by Z band
    # Slots: 0=white, 1=red, 2=gold, 3=dark
    for s in range(segs):
        ns = (s + 1) % segs
        f_bot = bm.faces.new((v_bot, rings[0][ns], rings[0][s]))
        f_bot.material_index = 3
        f_top = bm.faces.new((v_top, rings[-1][s], rings[-1][ns]))
        f_top.material_index = 2

    for ri in range(len(rings) - 1):
        z_mid = 0.5 * (profile[ri][1] + profile[ri + 1][1])
        for s in range(segs):
            ns = (s + 1) % segs
            f = bm.faces.new((rings[ri][s], rings[ri][ns], rings[ri + 1][ns], rings[ri + 1][s]))
            if z_mid >= 6.45:
                f.material_index = 2  # Gold spire
            elif z_mid >= 5.20 or z_mid <= 1.45:
                f.material_index = 1  # Crimson nose & tail collar
            elif 2.30 <= z_mid <= 2.95 and (s % 8 in (0, 1)):
                f.material_index = 1  # Accent racing stripes
            else:
                f.material_index = 0  # Clean white hull

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()

    hull_obj = bpy.data.objects.new("RocketHull", mesh)
    for m in (m_white, m_red, m_gold, m_dark):
        hull_obj.data.materials.append(m)
    bpy.context.collection.objects.link(hull_obj)

    # 2. 4 Swept Fins + Landing Pods touching Z=0.0
    for fi in range(4):
        ang = fi * (math.pi / 2.0)
        fin_mesh = bpy.data.meshes.new(f"FinMesh_{fi}")
        fbm = bmesh.new()
        half_t = 0.14
        # 2D fin silhouette in (radial_x, z)
        pts = [
            (0.60, 1.00),
            (1.15, 2.95),
            (1.95, 1.45),
            (2.05, 0.25),
            (1.55, 0.00),
            (1.10, 0.45),
        ]
        rot = Matrix.Rotation(ang, 4, "Z")
        front_vs = [fbm.verts.new(rot @ Matrix.Translation((px, -half_t, pz)).to_translation()) for px, pz in pts]
        back_vs = [fbm.verts.new(rot @ Matrix.Translation((px, half_t, pz)).to_translation()) for px, pz in pts]
        fbm.faces.new(front_vs)
        fbm.faces.new(list(reversed(back_vs)))
        for i in range(len(pts)):
            ni = (i + 1) % len(pts)
            fbm.faces.new((front_vs[i], front_vs[ni], back_vs[ni], back_vs[i]))
        bmesh.ops.recalc_face_normals(fbm, faces=fbm.faces)
        fbm.to_mesh(fin_mesh)
        fbm.free()
        fin_obj = bpy.data.objects.new(f"Fin_{fi}", fin_mesh)
        fin_obj.data.materials.append(m_red)
        bpy.context.collection.objects.link(fin_obj)

        # Dark metallic landing pad foot at fin tip Z=0.0..0.45
        foot_pos = rot @ Matrix.Translation((1.78, 0.0, 0.22)).to_translation()
        bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=0.28, depth=0.44, location=foot_pos)
        foot = bpy.context.active_object
        foot.data.materials.append(m_dark)

    # 3. Engine Nozzle + Glowing Exhaust Plume Core
    bpy.ops.mesh.primitive_cone_add(
        vertices=20, radius1=0.72, radius2=0.45, depth=0.65, location=(0.0, 0.0, 0.65)
    )
    nozzle = bpy.context.active_object
    nozzle.data.materials.append(m_dark)

    bpy.ops.mesh.primitive_cone_add(
        vertices=16, radius1=0.20, radius2=0.52, depth=0.58, location=(0.0, 0.0, 0.29)
    )
    plume = bpy.context.active_object
    plume.data.materials.append(m_flame)

    # 4. 4 Glowing Cockpit Portholes around Z=3.85
    for pi in range(4):
        ang = pi * (math.pi / 2.0) + (math.pi / 4.0)
        rx = 1.13 * math.cos(ang)
        ry = 1.13 * math.sin(ang)
        bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=10, radius=0.38, location=(rx, ry, 3.85))
        frame = bpy.context.active_object
        frame.scale = (0.75, 0.75, 1.0)
        frame.data.materials.append(m_dark)

        gx = 1.24 * math.cos(ang)
        gy = 1.24 * math.sin(ang)
        bpy.ops.mesh.primitive_uv_sphere_add(segments=14, ring_count=10, radius=0.26, location=(gx, gy, 3.85))
        glass = bpy.context.active_object
        glass.data.materials.append(m_cyan_glow)

    out = OUT_DIR / "cohete_retro.obj"
    export_obj(out)
    return out


def build_golden_suzanne() -> Path:
    reset_scene()
    m_gold = make_material("mc_gold_block", (0.95, 0.80, 0.22))
    m_cyan = make_material("mc_sea_lantern", (0.65, 0.88, 0.90), emit_rgb=(0.55, 0.92, 0.96))
    m_red = make_material("mc_red_concrete", (0.68, 0.14, 0.14))

    bpy.ops.mesh.primitive_monkey_add(size=3.2, location=(0.0, 0.0, 2.2), rotation=(math.radians(-10), 0.0, 0.0))
    monk = bpy.context.active_object
    sub = monk.modifiers.new("Subsurf", type="SUBSURF")
    sub.levels = 2
    sub.render_levels = 2
    monk.data.materials.append(m_gold)
    monk.data.materials.append(m_cyan)
    bpy.ops.object.convert(target="MESH")

    # Assign glowing cyan material to Suzanne's eye spheres (small Y-forward vertices around eye centers)
    bm = bmesh.new()
    bm.from_mesh(monk.data)
    for face in bm.faces:
        c = face.calc_center_median()
        if c.y < -1.05 and 0.15 < c.z < 0.75 and 0.25 < abs(c.x) < 0.78:
            face.material_index = 1
        else:
            face.material_index = 0
    bm.to_mesh(monk.data)
    bm.free()

    bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=1.7, depth=0.8, location=(0.0, 0.0, 0.4))
    ped = bpy.context.active_object
    ped.data.materials.append(m_red)

    out = OUT_DIR / "suzanne_dorada.obj"
    export_obj(out)
    return out


if __name__ == "__main__":
    p1 = build_retro_rocket()
    p2 = build_golden_suzanne()
    print("EXPORTED_OBJS:", p1, p2)
