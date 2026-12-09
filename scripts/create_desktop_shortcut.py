"""Generate a multi-resolution voxel S.P.A.R.K.Y. .ico icon for the Desktop shortcut."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ICON_PATH = Path(r"c:\proyectos_python\Mods_Minecraft\assets\sparky_mc.ico")


def main() -> None:
    ICON_PATH.parent.mkdir(parents=True, exist_ok=True)
    size = 256
    base = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(base)

    # Outer obsidian-slate rounded voxel tile
    margin = 14
    draw.rounded_rectangle(
        [margin, margin, size - margin, size - margin],
        radius=38,
        fill=(18, 24, 34, 255),
        outline=(56, 189, 248, 255),
        width=6,
    )

    # Subtle top voxel grass/emerald accent strip inside the bezel
    draw.rounded_rectangle(
        [24, 24, size - 24, 52],
        radius=12,
        fill=(34, 197, 94, 210),
    )
    # Pixelated voxel notches along the accent strip
    for x in range(32, size - 32, 24):
        draw.rectangle([x, 44, x + 12, 58], fill=(22, 163, 74, 230))

    # Ambient cyan glow layer behind the core
    glow = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow)
    gdraw.ellipse([52, 68, size - 52, size - 36], fill=(34, 211, 238, 175))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=18))
    base = Image.alpha_composite(base, glow)
    draw = ImageDraw.Draw(base)

    # Central S.P.A.R.K.Y. diamond / voxel Allay-inspired energy crystal
    cx, cy = 128, 146
    outer_diamond = [(cx, cy - 64), (cx + 58, cy), (cx, cy + 64), (cx - 58, cy)]
    inner_diamond = [(cx, cy - 42), (cx + 38, cy), (cx, cy + 42), (cx - 38, cy)]
    core_diamond = [(cx, cy - 20), (cx + 18, cy), (cx, cy + 20), (cx - 18, cy)]

    draw.polygon(outer_diamond, fill=(14, 165, 233, 255), outline=(186, 230, 253, 255))
    draw.polygon(inner_diamond, fill=(56, 239, 255, 255))
    draw.polygon(core_diamond, fill=(240, 253, 255, 255))

    # Crisp pixel sparkles around the crystal
    sparkles = [
        (56, 98, 12, (165, 243, 252, 255)),
        (194, 94, 10, (103, 232, 249, 255)),
        (58, 198, 10, (56, 189, 248, 255)),
        (192, 198, 12, (165, 243, 252, 255)),
    ]
    for sx, sy, s, color in sparkles:
        draw.rectangle([sx - s // 2, sy - s // 2, sx + s // 2, sy + s // 2], fill=color)

    base.save(
        ICON_PATH,
        format="ICO",
        sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    print(f"ICON_CREATED={ICON_PATH} SIZE={ICON_PATH.stat().st_size}")


if __name__ == "__main__":
    main()
