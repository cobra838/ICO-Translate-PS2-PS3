"""Unpack and pack indexed TIM2 textures as PNG, mipmap PNGs, and .user.bin.
RGB/RGBA PNGs are packed through srgb_to_tm2 as single-level 32-bit TIM2.
Also unpack single-level 32-bit RGBA TIM2 textures to RGBA PNG.

By default, each mipmap is a separate name_mipN.png file. Optional JSON mode
regenerates mipmaps and need not reproduce the original bytes.
"""

from __future__ import annotations

import argparse
import json
import re
import struct
import sys
from io import BytesIO
from pathlib import Path

try:
    from PIL import Image
except ImportError as exc:
    raise SystemExit("Pillow is required: python -m pip install Pillow") from exc



PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
FILE_HEADER = struct.pack("<4sBBH8s", b"TIM2", 4, 0, 1, bytes(8))

# mipmap
FILTERS = {
    "nearest": Image.Resampling.NEAREST,
    "box": Image.Resampling.BOX,
    "bilinear": Image.Resampling.BILINEAR,
    "bicubic": Image.Resampling.BICUBIC,
    "lanczos": Image.Resampling.LANCZOS,
}


def level_dimensions(width: int, height: int, count: int, bpp: int) -> list[tuple[int, int, int]]:
    if count not in (1, 2, 3, 4):
        raise ValueError("TIM2 mipmap level count must be 1-4")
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
        if count > 1 and size % 16:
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
    return FILE_HEADER + picture + mipmap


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
    match = re.fullmatch(re.escape(stem) + r"_mip([1-9][0-9]*)\.png", path.name, flags=re.IGNORECASE)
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

# tim2
def tim2_header(width: int, height: int, bpp: int, count: int = 1, user_space: bytes = b"") -> bytes:
    """Build the supported one-picture ICO header, with optional mipmaps/User Space."""
    if user_space and (len(user_space) != 64 or not user_space.startswith(b"ICO\0")):
        raise ValueError("User Space must be exactly 64 bytes beginning with ICO\\0")
    if count != 1:
        header = bytearray(make_header(width, height, count, bpp))
    else:
        header = bytearray(_single_level_header(width, height, bpp))
    if user_space:
        picture_size = struct.unpack_from("<I", header, 16)[0] + len(user_space)
        header_size = struct.unpack_from("<H", header, 28)[0] + len(user_space)
        if picture_size > 0xFFFFFFFF or header_size > 0xFFFF:
            raise ValueError("User Space is too large for the TIM2 header")
        struct.pack_into("<I", header, 16, picture_size)
        struct.pack_into("<H", header, 28, header_size)
        header.extend(user_space)
    return bytes(header)


def _single_level_header(width: int, height: int, bpp: int) -> bytes:
    if bpp not in (4, 8):
        raise ValueError("TIM2 image depth must be 4 or 8 bits")
    if (width < 1 or height < 1 or width > 32768 or height > 32768 or width & (width - 1) or height & (height - 1)):
        raise ValueError("TIM2 width and height must be powers of two (up to 32768)")
    if bpp == 4 and width * height % 2:
        raise ValueError("4-bit TIM2 requires an even number of pixels")

    image_size = width * height * bpp // 8
    colors = 1 << bpp
    clut_size = colors * 4
    picture_size = 48 + image_size + clut_size
    image_type = 4 if bpp == 4 else 5
    psm = 0x14 if bpp == 4 else 0x13
    gs_tex0 = (psm << 20) | ((width.bit_length() - 1) << 26) | (
        (height.bit_length() - 1) << 30
    )
    picture_header = struct.pack(
        "<IIIHHBBBBHHQQII",
        picture_size, clut_size, image_size, 48, colors,
        0, 1, 3, image_type, width, height,
        gs_tex0, 0x260, 0, 0,
    )
    return FILE_HEADER + picture_header


def palette_position(index: int, bpp: int) -> int:
    if bpp == 4:
        return index
    # PS2 CSM1 swaps the second and third groups of eight colors in each 32.
    return (index & 0xE7) | ((index & 8) << 1) | ((index & 16) >> 1)


def decode_rgba32(data: bytes) -> tuple[list[Image.Image], int, bytes]:
    """Decode a single-level, linear RGBA32 picture after file-header validation."""
    total_size, clut_size, image_size, header_size, colors = struct.unpack_from(
        "<IIIHH", data, 16
    )
    width, height = struct.unpack_from("<HH", data, 36)
    if data[33] != 1:
        raise ValueError("32-bit TIM2 unpack currently supports one level only")
    if data[32] != 0 or clut_size or colors or data[34]:
        raise ValueError("unsupported 32-bit TIM2 picture or palette layout")
    if not width or not height or image_size != width * height * 4:
        raise ValueError("invalid 32-bit TIM2 dimensions or image size")
    if (header_size < 48 or total_size != header_size + image_size
            or len(data) != 16 + total_size):
        raise ValueError("invalid 32-bit TIM2 header or file size")
    user_space = data[64:16 + header_size]
    if user_space and (len(user_space) != 64 or not user_space.startswith(b"ICO\0")):
        raise ValueError("User Space must be exactly 64 bytes beginning with ICO\\0")
    pixels = bytearray(data[16 + header_size:])
    if any(alpha > 128 for alpha in pixels[3::4]):
        raise ValueError(
            "TIM2 has alpha above 128; standard PNG alpha conversion cannot reproduce it byte-for-byte"
        )
    pixels[3::4] = bytes(255 if alpha == 128 else alpha * 2 for alpha in pixels[3::4])
    image = Image.frombytes("RGBA", (width, height), bytes(pixels))
    return [image], 32, user_space


def decode_tm2(data: bytes) -> tuple[list[Image.Image], int, bytes]:
    if len(data) < 64 or data[:4] != b"TIM2":
        raise ValueError("not a TIM2 file")
    if data[:16] != FILE_HEADER:
        raise ValueError("only one-picture TIM2 version 4 files are supported")
    image_type = data[35]
    if image_type == 3:
        return decode_rgba32(data)
    if image_type not in (4, 5):
        raise ValueError(f"unsupported TIM2 image type {image_type}")
    bpp = 4 if image_type == 4 else 8
    width, height = struct.unpack_from("<HH", data, 36)
    count = data[33]
    if count not in (1, 2, 3, 4):
        raise ValueError(f"unsupported mipmap level count {count}")
    plain_header = tim2_header(width, height, bpp, count)
    header_size = struct.unpack_from("<H", data, 28)[0]
    user_size = header_size - (len(plain_header) - 16)
    if user_size < 0:
        raise ValueError(f"invalid TIM2 header size {header_size}")
    user_space = data[len(plain_header):len(plain_header) + user_size]
    expected_header = tim2_header(width, height, bpp, count, user_space)
    levels = level_dimensions(width, height, count, bpp)
    image_size = sum(size for _, _, size in levels)
    clut_size = (1 << bpp) * 4
    if (data[:len(expected_header)] != expected_header or
            len(data) != len(expected_header) + image_size + clut_size):
        raise ValueError(
            "unsupported TIM2 header, palette layout, padding, or image size"
        )
    clut = data[len(expected_header) + image_size:]
    if any(alpha > 128 for alpha in clut[3::4]):
        raise ValueError(
            "TIM2 palette has alpha above 128; standard PNG alpha conversion "
            "cannot reproduce it byte-for-byte"
        )
    entries = [
        clut[4 * palette_position(i, bpp):4 * palette_position(i, bpp) + 4]
        for i in range(1 << bpp)
    ]
    palette = bytes(channel for entry in entries for channel in entry[:3])
    transparency = bytes(
        255 if entry[3] == 128 else entry[3] * 2 for entry in entries
    )
    images = []
    offset = len(expected_header)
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
    return images, bpp, user_space


def unpack_bytes(data: bytes) -> tuple[Image.Image, int]:
    """Keep the original single-PNG API for callers that need no sidecars."""
    images, bpp, user_space = decode_tm2(data)
    if len(images) != 1 or user_space:
        raise ValueError("use decode_tm2 for mipmaps or User Space")
    return images[0], bpp


def png_depth(path: Path) -> int:
    with path.open("rb") as source:
        header = source.read(26)
    if (len(header) != 26 or header[:8] != PNG_MAGIC or
            header[12:16] != b"IHDR" or header[25] != 3):
        raise ValueError(f"PNG must use indexed color: {path}")
    bpp = header[24]
    if bpp not in (4, 8):
        raise ValueError(f"PNG palette depth must be 4 or 8 bits: {path}")
    return bpp


def pack_levels(images: list[Image.Image], bpp: int, user_space: bytes = b"") -> bytes:
    if not images:
        raise ValueError("at least one PNG image is required")
    width, height = images[0].size
    header = tim2_header(width, height, bpp, len(images), user_space)
    levels = level_dimensions(width, height, len(images), bpp)
    clut, _ = png_palette(images[0], bpp)
    pixels = []
    for index, (image, (w, h, size)) in enumerate(zip(images, levels)):
        if image.size != (w, h):
            raise ValueError(f"level {index} must be {w}x{h}, got {image.size}")
        if png_palette(image, bpp)[0] != clut:
            raise ValueError(f"level {index} has a different palette; all levels share one TIM2 CLUT")
        payload = pack_pixels(image, bpp)
        if len(payload) != size:
            raise ValueError(f"level {index} has the wrong byte size")
        pixels.append(payload)
    return header + b"".join(pixels) + clut


def pack_image(image: Image.Image, bpp: int) -> bytes:
    """Keep the original plain, single-level API."""
    return pack_levels([image], bpp)


def user_path(png: Path) -> Path:
    return png.with_suffix(".user.bin")


def read_user_space(png: Path) -> bytes:
    path = user_path(png)
    if not path.exists():
        return b""
    data = path.read_bytes()
    if len(data) != 64 or not data.startswith(b"ICO\0"):
        raise ValueError(f"{path} must contain exactly 64 bytes beginning with ICO\\0")
    return data


def asset_paths(png: Path, count: int, user_space: bytes, mode: str) -> list[Path]:
    if mode not in ("files", "json"):
        raise ValueError(f"unknown mipmap mode {mode!r}")
    result = [png]
    if count > 1:
        if mode == "files":
            result.extend(png.with_name(f"{png.stem}_mip{i}.png")
                          for i in range(1, count))
        else:
            result.append(json_path(png))
    if user_space:
        result.append(user_path(png))
    return result


def pack_png(path: Path, forced_bpp: int | None = None,
             mode: str = "files") -> bytes:
    with path.open("rb") as source:
        header = source.read(26)
    if (len(header) == 26 and header[:8] == PNG_MAGIC
            and header[12:16] == b"IHDR" and header[25] in (2, 6)):
        if forced_bpp is not None:
            raise ValueError("palette bit depth cannot be selected for RGB/RGBA PNG")
        if (user_path(path).exists() or json_path(path).exists()
                or any(mip_index(p, path.stem) is not None for p in path.parent.iterdir())):
            raise ValueError(
                f"RGB/RGBA helper does not support mipmaps or User Space: {path}"
            )
        from srgb_to_tm2 import encode
        data = encode(path)
        print(
            f"WARNING: {path}: RGB/RGBA PNG detected. Saving as 32-bit TIM2 WITHOUT A PALETTE via srgb_to_tm2.",
            file=sys.stderr, flush=True,
        )
        return data
    bpp = forced_bpp or png_depth(path)
    base = read_png(path)
    mip_files = [p for p in path.parent.iterdir()
                 if mip_index(p, path.stem) is not None]
    if mode == "files":
        if json_path(path).exists():
            raise ValueError(f"mipmap JSON exists beside {path}; select --mipmaps json")
        images = ([read_png(p) for p in find_file_levels(path)]
                  if mip_files else [base])
    elif mode == "json":
        if mip_files:
            raise ValueError(f"mipmap PNG files exist beside {path}; select --mipmaps files")
        settings_path = json_path(path)
        if settings_path.exists():
            settings = json.loads(settings_path.read_text(encoding="utf-8"))
            if not isinstance(settings, dict) or set(settings) != {"levels", "filter"}:
                raise ValueError("mipmap JSON must contain only levels and filter")
            images = generate_mipmaps(base, settings["levels"], bpp, settings["filter"])
        else:
            images = [base]
    else:
        raise ValueError(f"unknown mipmap mode {mode!r}")
    return pack_levels(images, bpp, read_user_space(path))


def unpack_file(source: Path, output: Path, mode: str = "files") -> None:
    images, bpp, user_space = decode_tm2(source.read_bytes())
    targets = asset_paths(output, len(images), user_space, mode)
    for path in targets:
        if path.exists():
            raise FileExistsError(f"output already exists: {path}")
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("xb") as target:
        images[0].save(target, format="PNG", bits=bpp if images[0].mode == "P" else 8)
    if len(images) > 1:
        if mode == "files":
            for index, image in enumerate(images[1:], 1):
                with output.with_name(f"{output.stem}_mip{index}.png").open("xb") as target:
                    image.save(target, format="PNG", bits=bpp if image.mode == "P" else 8)
        elif mode == "json":
            json_path(output).write_text(
                json.dumps({"levels": len(images), "filter": "box"}, indent=2) + "\n",
                encoding="utf-8",
            )
        else:
            raise ValueError(f"unknown mipmap mode {mode!r}")
    if user_space:
        with user_path(output).open("xb") as target:
            target.write(user_space)
    print(f"Unpacked {len(images)} level(s) from {source} -> {output}")


def pack_file(source: Path, output: Path, bpp: int | None,
              mode: str = "files") -> None:
    if output.exists():
        raise FileExistsError(f"output already exists: {output}")
    data = pack_png(source, bpp, mode)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("xb") as target:
        target.write(data)
    print(f"Packed {source} -> {output}")


def png_inputs(folder: Path) -> list[tuple[str, Path]]:
    pngs = [p for p in folder.iterdir()
            if p.is_file() and p.suffix.lower() == ".png"]
    names = {p.name.casefold() for p in pngs}
    flat = []
    for path in pngs:
        match = re.fullmatch(r"(.+)_mip[1-9][0-9]*", path.stem,
                             flags=re.IGNORECASE)
        if match and f"{match.group(1)}.png".casefold() in names:
            continue
        flat.append((path.stem + ".tm2", path))
    nested = [(p.name, p / "image.png") for p in folder.iterdir()
              if p.is_dir() and p.suffix.lower() == ".tm2"
              and (p / "image.png").is_file()]
    files = sorted(flat + nested, key=lambda item: item[0].casefold())
    if not files or len({name.casefold() for name, _ in files}) != len(files):
        raise ValueError("no PNGs found, or duplicate output TM2 names")
    return files


def unpack_dir(source: Path, output: Path, mode: str = "files") -> None:
    if output.exists():
        raise FileExistsError(f"output folder already exists: {output}")
    files = sorted(p for p in source.iterdir()
                   if p.is_file() and p.suffix.lower() == ".tm2")
    if not files:
        raise ValueError(f"no TM2 files in {source}")
    targets = set()
    for path in files:
        images, _, user_space = decode_tm2(path.read_bytes())
        for target in asset_paths(output / (path.stem + ".png"),
                                  len(images), user_space, mode):
            name = target.name.casefold()
            if name in targets:
                raise ValueError(f"output filename collision: {target.name}")
            targets.add(name)
    output.mkdir(parents=True)
    for path in files:
        unpack_file(path, output / (path.stem + ".png"), mode)
    print(f"Unpacked {len(files)} TM2 files -> {output}")

def unpack_all(source: Path, output: Path, mode: str = "files") -> bool:
    """Unpack every TM2 below source, preserving its relative directory path."""
    if not source.is_dir():
        raise ValueError(f"source folder does not exist: {source}")
    if output.exists():
        raise FileExistsError(f"output folder already exists: {output}")
    files = sorted(path for path in source.rglob("*")
                    if path.is_file() and path.suffix.lower() == ".tm2")
    if not files:
        raise ValueError(f"no TM2 files below {source}")
    unpacked = rejected = 0
    for path in files:
        target = output / path.relative_to(source).with_suffix(".png")
        try:
            unpack_file(path, target, mode)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            rejected += 1
            print(f"REJECTED {path}: {exc}")
        else:
            unpacked += 1
    print(f"Checked {len(files)} TM2: unpacked {unpacked}, rejected {rejected}")
    return rejected == 0


def pack_dir(source: Path, output: Path, bpp: int | None,
             mode: str = "files") -> None:
    if output.exists():
        raise FileExistsError(f"output folder already exists: {output}")
    payloads = [(name, pack_png(path, bpp, mode))
                for name, path in png_inputs(source)]
    output.mkdir(parents=True)
    for name, data in payloads:
        with (output / name).open("xb") as target:
            target.write(data)
    print(f"Packed {len(payloads)} PNG files -> {output}")


def verify(source: Path, png: Path, bpp: int | None, mode: str = "files") -> None:
    original = source.read_bytes()
    rebuilt = pack_png(png, bpp, mode)
    if original == rebuilt:
        print(f"Byte-exact: {source} == rebuilt {png}")
        return
    offset = next((i for i, (a, b) in enumerate(zip(original, rebuilt))
                   if a != b), min(len(original), len(rebuilt)))
    raise ValueError(f"TM2 differs at offset {offset}; original {len(original)} bytes, rebuilt {len(rebuilt)} bytes")


def verify_all(folders: list[Path]) -> bool:
    """Check every TM2 below the given folders through PNG encoding and decoding."""
    files = sorted({path for folder in folders for path in folder.rglob("*")
                    if path.is_file() and path.suffix.lower() == ".tm2"})
    if not files:
        raise ValueError("no TM2 files in the given folders")
    exact = rejected = different = 0
    for path in files:
        try:
            original = path.read_bytes()
            images, bpp, user_space = decode_tm2(original)
            png_images = []
            for image in images:
                buffer = BytesIO()
                image.save(buffer, format="PNG", bits=bpp)
                with Image.open(BytesIO(buffer.getvalue())) as png:
                    png.load()
                    png_images.append(png.copy())
            rebuilt = pack_levels(png_images, bpp, user_space)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            rejected += 1
            print(f"REJECTED {path}: {exc}")
            continue
        if rebuilt == original:
            exact += 1
        else:
            different += 1
            offset = next((i for i, (a, b) in enumerate(zip(original, rebuilt))
                           if a != b), min(len(original), len(rebuilt)))
            print(f"DIFFERENT {path}: byte {offset}; original {len(original)}, rebuilt {len(rebuilt)}")
    print(f"Checked {len(files)} TM2: byte-exact {exact}, rejected {rejected}, different {different}")
    return rejected == 0 and different == 0


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    all_command = commands.add_parser("verify-all")
    all_command.add_argument("source", type=Path, nargs="+",
                             help="recursively check every TM2 in these folders")
    for action in ("unpack", "pack", "unpack-dir", "unpack-all", "pack-dir", "verify"):
        command = commands.add_parser(action)
        command.add_argument("source", type=Path)
        command.add_argument("output", type=Path)
        command.add_argument("--mipmaps", choices=("files", "json"), default="files", help="separate mip PNG files (default), or regenerate from JSON")
        if action in ("pack", "pack-dir", "verify"):
            command.add_argument("--bpp", type=int, choices=(4, 8), help="force 4/8-bit TIM2 if the editor changed PNG bit depth")
    args = parser.parse_args()
    try:
        if args.action == "verify-all":
            if not verify_all(args.source):
                parser.exit(1)
        elif args.action == "unpack":
            unpack_file(args.source, args.output, args.mipmaps)
        elif args.action == "pack":
            pack_file(args.source, args.output, args.bpp, args.mipmaps)
        elif args.action == "unpack-dir":
            unpack_dir(args.source, args.output, args.mipmaps)
        elif args.action == "unpack-all":
            if not unpack_all(args.source, args.output, args.mipmaps):
                parser.exit(1)
        elif args.action == "pack-dir":
            pack_dir(args.source, args.output, args.bpp, args.mipmaps)
        else:
            verify(args.source, args.output, args.bpp, args.mipmaps)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f"Error: {exc}\n")


if __name__ == "__main__":
    main()

