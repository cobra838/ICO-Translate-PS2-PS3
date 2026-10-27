"""Generate ICO PS3 subtitle DDS Float textures from UTF-8 TXT.

Settings: same font, color, alignment, margins and effects as tools/ico_subtitles.py.
canvas_width/canvas_height set the complete texture size (any positive integers).
The canvas is not split.
Blocks accept [000.png] or [000.dds], optionally followed by a comment.
The output extension is selected by the command, not the block header.
Font paths are relative to the TXT file.

DDS: RGBA16_FLOAT with a full BOX-filtered mipmap chain by default.
--mipmaps N selects a level count including the base; 1 disables mipmaps.
--png writes only the base-level RGBA PNG for viewing instead of DDS.
Colors use #RRGGBBAA: FF is opaque.
alpha (128): Alpha scale used for generated CTXR data, integer 0..255. Fully opaque pixels use this value; DDS stores it divided by 128. PNG remains a viewing preview: CTXR alpha 128 becomes 255, higher values clip.
--alpha N: Override alpha from TXT for this run; integer 0..255.
--overwrite replaces output files; --force allows text clipping.
--export-txt OUTPUT, --canvas-width, --canvas-height and --auto-scale work as in the PS2 generator.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

# Reuse text layout and font selection without the PS2 texture packing step.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from ico_subtitles import (Settings, read_text, validate, resolve_font, render_canvas, system_fonts, add_export_arguments, rewrite_txt)
from PIL import Image

import ico_ctxr
import numpy as np


def levels_from_canvas(canvas: Image.Image, count: int, alpha_scale: int = 128) -> list[np.ndarray]:
    if not 1 <= count <= max(canvas.width, canvas.height).bit_length():
        raise ValueError(f"invalid level count {count} for {canvas.width}x{canvas.height}")
    dimensions = [(max(1, canvas.width >> i), max(1, canvas.height >> i)) for i in range(count)]
    levels = []
    current = canvas
    for width, height in dimensions:
        if current.size != (width, height):
            current = current.resize((width, height), Image.Resampling.BOX)
        rgba = np.array(current, dtype=np.uint8)
        # Convert renderer opacity to the alpha scale selected in TXT.
        alpha = rgba[:, :, 3].astype(np.uint16)
        rgba[:, :, 3] = ((alpha * alpha_scale + 127) // 255).astype(np.uint8)
        levels.append(rgba)
    return levels


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", nargs="?", type=Path)
    parser.add_argument("output", nargs="?", type=Path, help="output folder (default: <TXT stem>_dds or _png beside TXT)")
    parser.add_argument("--png", action="store_true", help="write base-level PNG previews instead of DDS")
    parser.add_argument("--mipmaps", type=int, help="DDS level count including the base (default: full chain to 1x1)")
    parser.add_argument("--alpha", type=int, metavar="0..255", help="override alpha from TXT")
    parser.add_argument("--font", help="override font name or file path")
    parser.add_argument("--font-size", type=float, help="override font_size")
    parser.add_argument("--list-fonts", action="store_true", help="list installed fonts")
    parser.add_argument("--overwrite", action="store_true", help="replace existing output files")
    parser.add_argument("--force", action="store_true", help="allow text clipping outside the canvas")
    add_export_arguments(parser)
    args = parser.parse_args()
    if args.source is None and not args.list_fonts:
        parser.error("the following arguments are required: source")
    try:
        if args.export_txt:
            if args.output is not None or args.font is not None or args.font_size is not None or args.alpha is not None or args.list_fonts or args.force or args.png or args.mipmaps is not None:
                raise ValueError("--export-txt accepts scaling options and --overwrite; omit rendering options")
        elif args.canvas_width is not None or args.canvas_height is not None or args.auto_scale is not None:
            raise ValueError("scaling command-line options require --export-txt")
        if args.list_fonts:
            for family, style, path, index in sorted(system_fonts()):
                print(f"{family} | {style} | {path} | face {index}")
            return 0
        if args.png and args.mipmaps is not None:
            raise ValueError("--mipmaps applies to DDS; --png writes only the base level")
        updates = [] if args.export_txt else None
        canvas_size = (args.canvas_width, args.canvas_height) if args.export_txt else None
        settings, blocks = read_text(
            args.source, extensions=("png", "dds"),
            settings=Settings(canvas_width=1024, canvas_height=128),
            canvas_size=canvas_size, scale_keys=args.auto_scale, updates=updates,
        )
        if args.font is not None:
            settings.font = args.font
        if args.font_size is not None:
            settings.font_size = args.font_size
        if args.alpha is not None:
            settings.alpha = args.alpha
        validate(settings)
        if args.export_txt:
            rewrite_txt(args.source, args.export_txt, updates, overwrite=args.overwrite)
            return 0
        width, height = settings.canvas_width, settings.canvas_height
        count = (1 if args.png else args.mipmaps if args.mipmaps is not None
                 else max(width, height).bit_length())
        if not 1 <= count <= max(width, height).bit_length():
            raise ValueError(f"invalid level count {count} for {width}x{height}")
        suffix = ".png" if args.png else ".dds"
        output = args.output or args.source.with_name(args.source.stem + ("_png" if args.png else "_dds"))
        if output.exists() and not output.is_dir():
            raise NotADirectoryError(output)
        names = [Path(name).with_suffix(suffix).name for name, _ in blocks]
        if len({name.casefold() for name in names}) != len(names):
            raise ValueError("duplicate output names after changing the extension")
        for name in names:
            target = output / name
            if target.resolve() == args.source.resolve():
                raise ValueError("output must not replace the source TXT")
            if target.exists() and (not args.overwrite or not target.is_file()):
                raise FileExistsError(f"output already exists: {target}; use --overwrite")
        font = resolve_font(settings, args.source.parent)
        print(f"Canvas: {width}x{height}; {'PNG preview' if args.png else 'DDS RGBA16_FLOAT'}; {count} level(s)")
        print(f"Font: {font[0]} (face {font[1]})")
        # Render all blocks first so a layout error does not leave half a batch.
        results = []
        for name, (_, text) in zip(names, blocks):
            try:
                canvas, size = render_canvas(text, settings, font, force=args.force, filename=name)
                images = levels_from_canvas(canvas, count, settings.alpha)
                data = ico_ctxr.encode_png_preview(images[0]) if args.png else ico_ctxr.encode_dds(images)
            except (OSError, ValueError) as exc:
                raise ValueError(f"{name}: {exc}") from exc
            results.append((name, data, size))
        output.mkdir(parents=True, exist_ok=True)
        for name, data, size in results:
            with (output / name).open("wb" if args.overwrite else "xb") as target:
                target.write(data)
            print(f"Created {output / name} (font_size={size:g})", flush=True)
        print(f"Created {len(results)} {suffix[1:].upper()} files")
        return 0
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
