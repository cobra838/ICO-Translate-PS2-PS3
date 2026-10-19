"""Compare two mipmap workflows for indexed TIM2 textures.

--mipmaps files: export name.png, name_mip1.png, ... and repack the levels found next to name.png.
--mipmaps json:  export name.png and name.json; repack by generating smaller levels from name.png using the JSON settings.

This test handles 2-4 mipmap levels, 4/8-bit indexed pixels, one picture,
16-byte alignment, and no TIM2 User Space. It rejects other layouts.
"""

from __future__ import annotations

import argparse
import json
import re
import struct
from pathlib import Path

from PIL import Image


PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
FILTERS = {
    "nearest": Image.Resampling.NEAREST,
    "box": Image.Resampling.BOX,
    "bilinear": Image.Resampling.BILINEAR,
    "bicubic": Image.Resampling.BICUBIC,
    "lanczos": Image.Resampling.LANCZOS,
}


def level_dimensions(width: int, height: int, count: int, bpp: int) -> list[tuple[int, int, int]]:
    if count not in (2, 3, 4):
        raise ValueError("this test supports 2-4 mipmap levels")
    if bpp not in (4, 8):
        raise ValueError("only indexed 4-bit and 8-bit TIM2 are supported")
    if (width < 1 or height < 1 or width > 32768 or height > 32768
            or width & (width - 1) or height & (height - 1)):
        raise ValueError("width and height must be powers of two")
    levels = []
    for index in range(count):
        w, h = width >> index, height >> index
        if w < 1 or h < 1 or w * h * bpp % 8:
            raise ValueError(f"level {index} is too small for {bpp}-bit pixels")
        size = w * h * bpp // 8
        if size % 16:
            raise ValueError(f"level {index} is not 16-byte aligned")
        levels.append((w, h, size))
    return levels


def make_header(width: int, height: int, count: int, bpp: int) -> bytes:
    levels = level_dimensions(width, height, count, bpp)
    sizes = [size for _, _, size in levels]
    colors = 1 << bpp
    clut_size = colors * 4
    image_size = sum(sizes)
    header_size = 80  # 48-byte picture header + 32-byte mipmap header.
    gs_tex0 = ((0x14 if bpp == 4 else 0x13) << 20)
    gs_tex0 |= (width.bit_length() - 1) << 26
    gs_tex0 |= (height.bit_length() - 1) << 30
    picture = struct.pack(
        "<IIIHHBBBBHHQQII",
        header_size + image_size + clut_size, clut_size, image_size,
        header_size, colors, 0, count, 3, 4 if bpp == 4 else 5,
        width, height, gs_tex0, 0x260 + 4 * (count - 1), 0, 0,
    )
    mipmap = struct.pack("<QQ", 0, 0)
    mipmap += b"".join(struct.pack("<I", size) for size in sizes)
    mipmap = mipmap.ljust(32, b"\0")
    return struct.pack("<4sBBH8s", b"TIM2", 4, 0, 1, bytes(8)) + picture + mipmap


def palette_position(index: int, bpp: int) -> int:
    if bpp == 4:
        return index
    return (index & 0xE7) | ((index & 8) << 1) | ((index & 16) >> 1)


def parse_tm2(data: bytes) -> tuple[list[Image.Image], int]:
    if len(data) < 96 or data[:4] != b"TIM2":
        raise ValueError("not a TIM2 file")
    count = data[33]
    image_type = data[35]
    if image_type not in (4, 5):
        raise ValueError(f"unsupported image type {image_type}")
    bpp = 4 if image_type == 4 else 8
    width, height = struct.unpack_from("<HH", data, 36)
    header = make_header(width, height, count, bpp)
    levels = level_dimensions(width, height, count, bpp)
    if data[:len(header)] != header:
        raise ValueError("unsupported TIM2 header, mipmap settings, or User Space")
    if len(data) != len(header) + sum(size for _, _, size in levels) + (1 << bpp) * 4:
        raise ValueError("TIM2 image or palette size does not match its header")
    colors = 1 << bpp
    clut = data[-colors * 4:]
    if any(alpha > 128 for alpha in clut[3::4]):
        raise ValueError("palette alpha above 128 cannot be represented byte-exactly in PNG")
    entries = [clut[4 * palette_position(i, bpp):4 * palette_position(i, bpp) + 4]
               for i in range(colors)]
    palette = bytes(channel for entry in entries for channel in entry[:3])
    transparency = bytes(255 if entry[3] == 128 else entry[3] * 2 for entry in entries)
    images = []
    offset = len(header)
    for w, h, size in levels:
        pixels = data[offset:offset + size]
        offset += size
        if bpp == 4:
            indices = bytearray(w * h)
            indices[0::2] = bytes(value & 15 for value in pixels)
            indices[1::2] = bytes(value >> 4 for value in pixels)
        else:
            indices = pixels
        image = Image.frombytes("P", (w, h), bytes(indices))
        image.putpalette(palette)
        image.info["transparency"] = transparency
        images.append(image)
    return images, bpp


def png_depth(path: Path) -> int:
    with path.open("rb") as source:
        header = source.read(26)
    if (len(header) != 26 or header[:8] != PNG_MAGIC or
            header[12:16] != b"IHDR" or header[25] != 3):
        raise ValueError(f"PNG must use indexed color: {path}")
    if header[24] not in (4, 8):
        raise ValueError(f"PNG must have 4-bit or 8-bit indices: {path}")
    return header[24]


def png_palette(image: Image.Image, bpp: int) -> tuple[bytes, list[tuple[int, int, int, int]]]:
    colors = 1 << bpp
    values = image.getpalette()
    if values is None or len(values) < colors * 3:
        raise ValueError(f"PNG needs {colors} palette entries")
    alpha = [255] * colors
    transparency = image.info.get("transparency")
    if isinstance(transparency, int):
        if transparency < colors:
            alpha[transparency] = 0
    elif isinstance(transparency, bytes):
        alpha[:min(colors, len(transparency))] = transparency[:colors]
    elif transparency is not None:
        raise ValueError("unsupported PNG transparency")
    if any(value != 255 and value % 2 for value in alpha):
        raise ValueError("PNG alpha must be even (0..254) or 255 for TIM2")
    entries = [(values[3*i], values[3*i+1], values[3*i+2], alpha[i])
               for i in range(colors)]
    clut = bytearray(colors * 4)
    for i, (red, green, blue, a) in enumerate(entries):
        pos = 4 * palette_position(i, bpp)
        clut[pos:pos+4] = bytes((red, green, blue, 128 if a == 255 else a // 2))
    return bytes(clut), entries


def read_png(path: Path) -> Image.Image:
    with Image.open(path) as image:
        if image.format != "PNG" or image.mode != "P":
            raise ValueError(f"indexed PNG required: {path}")
        image.load()
        return image.copy()


def pack_pixels(image: Image.Image, bpp: int) -> bytes:
    indices = image.tobytes()
    if any(index >= (1 << bpp) for index in indices):
        raise ValueError("PNG uses a palette index outside the selected bit depth")
    if bpp == 8:
        return indices
    return bytes(indices[i] | indices[i+1] << 4 for i in range(0, len(indices), 2))


def generate_mipmaps(base: Image.Image, count: int, bpp: int, method: str) -> list[Image.Image]:
    if method not in FILTERS:
        raise ValueError(f"unknown resize filter {method!r}")
    _, entries = png_palette(base, bpp)
    levels = [base]
    current = base.convert("RGBA")
    cache: dict[tuple[int, int, int, int], int] = {}
    for _ in range(1, count):
        current = current.resize((current.width // 2, current.height // 2), FILTERS[method])
        indices = bytearray()
        for rgba in current.getdata():
            if rgba not in cache:
                cache[rgba] = min(range(len(entries)), key=lambda i: (
                    sum((rgba[c] - entries[i][c]) ** 2 for c in range(3))
                    + 4 * (rgba[3] - entries[i][3]) ** 2
                ))
            indices.append(cache[rgba])
        image = Image.frombytes("P", current.size, bytes(indices))
        image.putpalette(base.getpalette()[:(1 << bpp) * 3])
        image.info["transparency"] = base.info.get("transparency", bytes([255]) * (1 << bpp))
        levels.append(image)
    return levels


def mip_index(path: Path, stem: str) -> int | None:
    match = re.fullmatch(re.escape(stem) + r"_mip([1-9][0-9]*)\.png",
                         path.name, flags=re.IGNORECASE)
    return int(match.group(1)) if match else None


def json_path(base: Path) -> Path:
    return base.with_suffix(".json")


def find_file_levels(base: Path) -> list[Path]:
    if json_path(base).exists():
        raise ValueError("--mipmaps files expects PNG levels, not a mipmap JSON")
    found = {}
    for path in base.parent.iterdir():
        index = mip_index(path, base.stem)
        if index is not None:
            if index in found or not path.is_file():
                raise ValueError(f"duplicate or invalid mipmap level {index}")
            found[index] = path
    if not found or sorted(found) != list(range(1, len(found) + 1)):
        raise ValueError(f"expected contiguous {base.stem}_mip1.png, ...")
    return [base] + [found[i] for i in sorted(found)]


def unpack(source: Path, output: Path, mode: str) -> None:
    if output.exists():
        raise FileExistsError(f"output already exists: {output}")
    images, bpp = parse_tm2(source.read_bytes())
    output.mkdir(parents=True)
    images[0].save(output / (source.stem + ".png"), format="PNG", bits=bpp)
    if mode == "files":
        for index, image in enumerate(images[1:], 1):
            image.save(output / f"{source.stem}_mip{index}.png", format="PNG", bits=bpp)
    else:
        (output / f"{source.stem}.json").write_text(
            json.dumps({"levels": len(images), "filter": "box"}, indent=2) + "\n",
            encoding="utf-8",
        )
    print(f"Unpacked {len(images)} levels ({bpp}-bit) -> {output}")


def pack(source: Path, output: Path, mode: str, forced_bpp: int | None) -> None:
    if output.exists():
        raise FileExistsError(f"output already exists: {output}")
    bpp = forced_bpp or png_depth(source)
    if mode == "files":
        paths = find_file_levels(source)
        images = [read_png(path) for path in paths]
    else:
        if any(mip_index(p, source.stem) is not None for p in source.parent.iterdir()):
            raise ValueError("--mipmaps json generates levels; remove extra mip PNGs")
        settings = json.loads(json_path(source).read_text(encoding="utf-8"))
        if not isinstance(settings, dict) or set(settings) != {"levels", "filter"}:
            raise ValueError("mipmap JSON must contain only levels and filter")
        images = generate_mipmaps(read_png(source), settings["levels"], bpp,
                                  settings["filter"])
    width, height = images[0].size
    levels = level_dimensions(width, height, len(images), bpp)
    clut, _ = png_palette(images[0], bpp)
    pixels = []
    for index, (image, (w, h, size)) in enumerate(zip(images, levels)):
        if image.size != (w, h):
            raise ValueError(f"level {index} must be {w}x{h}, got {image.size}")
        if mode == "files" and png_palette(image, bpp)[0] != clut:
            raise ValueError(f"level {index} has a different palette; all levels share one TIM2 CLUT")
        payload = pack_pixels(image, bpp)
        if len(payload) != size:
            raise ValueError(f"level {index} has the wrong byte size")
        pixels.append(payload)
    data = make_header(width, height, len(images), bpp) + b"".join(pixels) + clut
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("xb") as target:
        target.write(data)
    print(f"Packed {len(images)} levels ({bpp}-bit) -> {output}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("unpack", "pack"))
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--mipmaps", choices=("files", "json"), required=True)
    parser.add_argument("--bpp", type=int, choices=(4, 8),
                        help="bit depth for pack if an editor changed PNG bit depth")
    args = parser.parse_args()
    try:
        if args.action == "unpack":
            if args.bpp is not None:
                raise ValueError("--bpp applies only to pack")
            unpack(args.source, args.output, args.mipmaps)
        else:
            pack(args.source, args.output, args.mipmaps, args.bpp)
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        parser.exit(1, f"Error: {exc}\n")


if __name__ == "__main__":
    main()
