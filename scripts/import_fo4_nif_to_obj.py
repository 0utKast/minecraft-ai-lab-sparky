#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Imports V13CathedralMonument.nif (Fallout 4 Crónicas del Refugio 13) inside Blender 5.3 + PyNifly,
strips collision nodes, converts its DDS stained-glass texture to PNG, assigns semantic mc_* materials
and UV texture mapping, and exports assets/models/v13_cathedral.obj + .mtl for Minecraft voxelization.
"""

from pathlib import Path
import bpy

NIF_PATH = Path(r"C:\proyectos_python\Mods_Fallout\cronicas_refugio_13\assets\monuments_3d\Meshes\V13Chronicles\Monuments\V13CathedralMonument.nif")
DDS_PATH = Path(r"C:\proyectos_python\Mods_Fallout\cronicas_refugio_13\assets\monuments_3d\Textures\V13Chronicles\Monuments\cathedralstone_d.dds")
OUT_DIR = Path(r"c:\proyectos_python\Mods_Minecraft\assets\models")
OUT_OBJ = OUT_DIR / "v13_cathedral.obj"
OUT_PNG = OUT_DIR / "cathedralstone_d.png"


def make_flat_mat(name: str, rgba: tuple[float, float, float]):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (rgba[0], rgba[1], rgba[2], 1.0)
    return mat


def make_textured_mat(name: str, png_path: Path):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    bsdf = nodes.get("Principled BSDF")
    tex = nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(png_path), check_existing=True)
    if bsdf:
        links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    return mat


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)

    # Convert DDS -> PNG first if needed; here OUT_PNG is prepared by Pillow or Blender
    if not OUT_PNG.is_file():
        img = bpy.data.images.load(str(DDS_PATH), check_existing=True)
        _ = img.pixels[0]
        img.filepath_raw = str(OUT_PNG)
        img.file_format = "PNG"
        img.save()

    bpy.ops.import_scene.pynifly(filepath=str(NIF_PATH))

    m_stone = make_flat_mat("mc_stone_bricks", (0.58, 0.57, 0.56))
    m_plinth = make_flat_mat("mc_polished_andesite", (0.52, 0.54, 0.53))
    m_trim = make_flat_mat("mc_deepslate_bricks", (0.28, 0.28, 0.29))
    m_roof = make_flat_mat("mc_oxidized_copper", (0.32, 0.63, 0.52))
    m_rose = make_textured_mat("cathedral_rose_window", OUT_PNG)

    bpy.ops.object.select_all(action="DESELECT")
    kept = 0
    for obj in list(bpy.data.objects):
        low = obj.name.lower()
        if obj.type != "MESH" or low.startswith("bhk") or not obj.data.materials:
            bpy.data.objects.remove(obj, do_unlink=True)
            continue

        obj.data.materials.clear()
        if "roof_slate" in low:
            obj.data.materials.append(m_roof)
        elif "concrete01" in low:
            obj.data.materials.append(m_plinth)
        elif "concrete02" in low:
            obj.data.materials.append(m_trim)
        elif "custom_cathedral" in low:
            obj.data.materials.append(m_rose)
        else:
            obj.data.materials.append(m_stone)

        obj.select_set(True)
        kept += 1

    bpy.ops.wm.obj_export(
        filepath=str(OUT_OBJ),
        export_selected_objects=True,
        export_materials=True,
        export_uv=True,
        export_triangulated_mesh=True,
        up_axis="Y",
        forward_axis="NEGATIVE_Z",
    )

    mtl_path = OUT_OBJ.with_suffix(".mtl")
    if mtl_path.is_file():
        txt = mtl_path.read_text(encoding="utf-8", errors="replace")
        if "map_Kd cathedralstone_d.png" not in txt:
            txt = txt.replace(
                "newmtl cathedral_rose_window",
                "newmtl cathedral_rose_window\nmap_Kd cathedralstone_d.png",
            )
        else:
            # Ensure relative path matches assets/models/
            txt = txt.replace(str(OUT_PNG), "cathedralstone_d.png")
        mtl_path.write_text(txt, encoding="utf-8")

    print(f"CONVERTED_NIF_TO_OBJ: kept={kept} obj={OUT_OBJ} png={OUT_PNG}")


if __name__ == "__main__":
    main()
