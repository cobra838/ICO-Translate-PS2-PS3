"""Convert an 8-bit sRGB RGB/RGBA PNG to a single-image 32-bit TIM2.

RGB bytes are unchanged; no gamma conversion or palette quantization is applied.
Input is assumed to be sRGB. Alpha is mapped from 0..255 to the PS2 range 0..128.
No mipmaps or User Space are added. Existing output files are never overwritten.
"""

from __future__ import annotations

import argparse
from pathlib import Path
import struct
import sys

try:
    from PIL import Image
except ImportError as exc:
    raise SystemExit("Pillow is required: python -m pip install Pillow") from exc


def encode(source: Path) -> bytes:
    """Encode an RGB/RGBA PNG without writing an output file."""
    with source.open("rb") as stream:
        png_header = stream.read(26)
    if (len(png_header) != 26 or png_header[:8] != b"\x89PNG\r\n\x1a\n"
            or png_header[12:16] != b"IHDR" or png_header[24] != 8
            or png_header[25] not in (2, 6)):
        raise ValueError("Input must be an 8-bit RGB or RGBA PNG")
    with Image.open(source) as image:
        width, height = image.size
        if (not 1 <= width <= 32768 or not 1 <= height <= 32768
                or width & (width - 1) or height & (height - 1)):
            raise ValueError("TIM2 dimensions must be powers of two, up to 32768")
        pixels = bytearray(image.convert("RGBA").tobytes())
    alpha = pixels[3::4]
    rounded = sum(a != 255 and a % 2 != 0 for a in alpha)
    pixels[3::4] = bytes((a + 1) // 2 for a in alpha)
    image_size = len(pixels)
    if image_size + 48 > 0xFFFFFFFF:
        raise ValueError("Image exceeds the TIM2 size field")
    tex0 = ((width.bit_length() - 1) << 26
            | (height.bit_length() - 1) << 30
            | 1 << 34)
    file_header = struct.pack("<4sBBH8s", b"TIM2", 4, 0, 1, bytes(8))
    picture_header = struct.pack(
        "<IIIHHBBBBHHQQII",
        48 + image_size, 0, image_size, 48, 0,
        0, 1, 0, 3, width, height, tex0, 0x260, 0, 0,
    )
    if rounded:
        print(
            f"WARNING: {source}: PS2 alpha rounding affects {rounded} pixels by 1/255; RGB unchanged.",
            file=sys.stderr, flush=True,
        )
    return file_header + picture_header + pixels


def convert(source: Path, output: Path) -> None:
    if output.exists():
        raise FileExistsError(f"Output already exists: {output}")
    data = encode(source)
    width, height = struct.unpack_from("<HH", data, 36)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("xb") as target:
        target.write(data)
    print(f"Created {output}: {width}x{height}, 32-bit RGBA TIM2, no palette")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="8-bit sRGB RGB/RGBA PNG")
    parser.add_argument("output", type=Path, nargs="?", help="output TM2 (default: beside PNG)")
    args = parser.parse_args()
    try:
        convert(args.source, args.output or args.source.with_suffix(".tm2"))
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Error: {exc}\n")


if __name__ == "__main__":
    main()
