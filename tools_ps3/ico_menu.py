"""Generate PS3 menu DDS from the TXT settings used by tools/ico_menu.py.

DDS: RGBA16_FLOAT with BOX-filtered mipmaps, full chain by default. Non-power-of-two splashscreens require mipmaps = 1 and an opaque canvas;
they pack as linear D8R8G8B8 CTXR (0xBE).
mipmaps: TXT level count including the base; omitted means a full chain.
--mipmaps N: override mipmaps from TXT.
--png: save the base PNG instead of DDS, beside TXT by default.
--alpha N: override TXT alpha (0..255), with the same meaning as the PNG generator.
PNG alpha 255 becomes DDS alpha 1.0 and CTXR alpha 128.
--overwrite: replace output. --force: allow text clipping.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

import ico_ctxr
import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import ico_menu as menu_renderer


def encode_menu_dds(canvas: Image.Image, count: int) -> bytes:
    current = canvas.convert("RGBA")
    linear = bool(current.width & (current.width - 1) or current.height & (current.height - 1))
    if linear and (count != 1 or current.getchannel("A").getextrema() != (255, 255)):
        raise ValueError("non-power-of-two splashscreens require mipmaps = 1 and a fully opaque canvas")
    levels = ico_ctxr.Texture(ctxr_format=0xBE if linear else 0x85)
    for width, height in ico_ctxr.dimensions(current.width, current.height, count, linear=linear):
        if current.size != (width, height):
            current = current.resize((width, height), Image.Resampling.BOX)
        rgba = np.array(current, dtype=np.uint8)
        if not linear:
            # Rendered PNG opacity -> native CTXR alpha; RGB stays unchanged.
            alpha = rgba[:, :, 3].astype(np.uint16)
            rgba[:, :, 3] = ((alpha * 128 + 127) // 255).astype(np.uint8)
        levels.append(rgba)
    return ico_ctxr.encode_dds(levels)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("source", type=Path, help="menu TXT")
    parser.add_argument("output", nargs="?", type=Path, help="output folder (default: beside TXT)")
    parser.add_argument("--png", action="store_true", help="write base PNG instead of DDS")
    parser.add_argument("--mipmaps", type=int, help="override mipmaps from TXT (default without either: full chain)")
    parser.add_argument("--alpha", type=int, metavar="0..255", help="override alpha from TXT")
    parser.add_argument("--overwrite", action="store_true", help="replace output")
    parser.add_argument("--force", action="store_true", help="allow text clipping")
    args = parser.parse_args()
    try:
        if args.png and args.mipmaps is not None:
            raise ValueError("--mipmaps applies to DDS, not --png")
        lines = args.source.read_text(encoding="utf-8-sig").splitlines()
        mipmaps = None
        for index, line in enumerate(lines):
            if line.strip().startswith("["):
                break
            key, sep, value = line.partition("=")
            if sep and key.strip() == "mipmaps":
                if mipmaps is not None:
                    raise ValueError(f"line {index + 1}: repeated setting mipmaps")
                try:
                    mipmaps = int(value.strip())
                except ValueError:
                    raise ValueError(f"line {index + 1}: mipmaps must be an integer") from None
                lines[index] = ""
        menu = menu_renderer.read_text(args.source, contents="\n".join(lines))
        if args.alpha is not None:
            if not 0 <= args.alpha <= 255:
                raise ValueError("alpha must be between 0 and 255")
            menu.alpha = args.alpha
        count = args.mipmaps if args.mipmaps is not None else mipmaps
        if count is None:
            count = max(menu.width, menu.height).bit_length()
        if not args.png:
            linear = bool(menu.width & (menu.width - 1) or menu.height & (menu.height - 1))
            ico_ctxr.dimensions(menu.width, menu.height, count, linear=linear)
            if linear and count != 1:
                raise ValueError("non-power-of-two splashscreens require mipmaps = 1")
        folder = args.output or args.source.parent
        target = folder / Path(menu.filename).with_suffix(".png" if args.png else ".dds")
        if target.exists() and (not args.overwrite or not target.is_file()):
            raise ValueError(f"output already exists: {target}; use --overwrite")
        canvas = menu_renderer.render_menu(menu, args.source.parent, args.force)
        data = None if args.png else encode_menu_dds(canvas, count)
        folder.mkdir(parents=True, exist_ok=True)
        with target.open("wb" if args.overwrite else "xb") as stream:
            if args.png:
                canvas.save(stream, format="PNG", **({"bits": 4 if menu.colors == 16 else 8} if canvas.mode == "P" else {}))
            else:
                stream.write(data)
        detail = "PNG" if args.png else f"DDS RGBA16_FLOAT, {count} levels"
        print(f"Created {target} ({menu.width}x{menu.height}, {detail})")
        return 0
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
