"""Unpack and pack indexed TIM2 textures as PNG, mipmap PNGs, and .user.bin.
RGB/RGBA PNGs are packed through srgb_to_tm2 as single-level 32-bit TIM2.
Nonstandard headers and multiple pictures use a neighboring JSON.
Alpha export: raw preserves bytes (default); png doubles 0-127, maps 128 to 255, and rejects values above 128.

By default, each mipmap is a separate name_mipN.png file. Optional JSON mode
regenerates mipmaps and need not reproduce the original bytes.
"""

from __future__ import annotations

import argparse
import json
import re
import struct
import sys
from contextlib import redirect_stdout
from io import StringIO
from tempfile import TemporaryDirectory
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
    if bpp not in (4, 8, 32):
        raise ValueError("TIM2 pixel depth must be 4, 8 or 32 bits")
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


def png_palette(image: Image.Image, bpp: int, clut_type: int = 3) -> tuple[bytes, list[tuple[int, int, int, int]]]:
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
    entries = [(values[3*i], values[3*i+1], values[3*i+2], alpha[i])
               for i in range(colors)]
    channels = 3 if clut_type & 0x3F == 2 else 4
    if channels == 3 and any(a != 255 for a in alpha):
        raise ValueError("RGB24 palettes cannot store transparency")
    clut = bytearray(colors * channels)
    for i, (red, green, blue, a) in enumerate(entries):
        pos = channels * (i if clut_type & 0x80 else palette_position(i, bpp))
        entry = bytes((red, green, blue))
        if channels == 4:
            entry += bytes((a,))
        clut[pos:pos+channels] = entry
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
    if bpp == 32:
        levels = [base]
        for _ in range(1, count):
            levels.append(levels[-1].resize((levels[-1].width // 2, levels[-1].height // 2), FILTERS[method]))
        return levels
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


def decode_tm2(data: bytes) -> tuple[list[Image.Image], int, bytes]:
    """Compatibility API for pictures that can be repacked without TIM2 JSON."""
    document, pictures = decode_document(data)
    if needs_json(document, pictures):
        raise ValueError("TIM2 requires metadata; use unpack or decode_document")
    return pictures[0]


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


TIM2_JSON = "ico-tim2-png-v2"
PICTURE_HEADER = struct.Struct("<IIIHHBBBBHHQQII")


def picture_path(base: Path, index: int) -> Path:
    return base if index == 0 else base.with_name(f"{base.stem}_pic{index}.png")


def mip_header_size(count: int) -> int:
    return 0 if count == 1 else (16 + 4 * count + 15) & ~15


def decode_document(data: bytes) -> tuple[dict, list]:
    """Parse and validate every picture once, independently of JSON output."""
    if len(data) < 64 or data[:4] != b"TIM2":
        raise ValueError("not a TIM2 file")
    version, alignment, declared = struct.unpack_from("<BBH", data, 4)
    if version not in (3, 4) or alignment != 0 or any(data[8:16]) or not declared:
        raise ValueError("expected TIM2 v3/v4 with 16-byte alignment")
    document = {"format": TIM2_JSON, "version": version, "pictures": []}
    pictures = []
    offset = 16
    while offset < len(data):
        if offset + 48 > len(data):
            raise ValueError(f"truncated picture header at {offset}")
        (total, clut_size, image_size, header_size, colors, pict_format, count,
         clut_type, image_type, width, height, tex0, tex1, regs, texclut) = PICTURE_HEADER.unpack_from(data, offset)
        if image_type not in (3, 4, 5) or pict_format != 0:
            raise ValueError(f"unsupported picture/image type {pict_format}/{image_type}")
        bpp = {3: 32, 4: 4, 5: 8}[image_type]
        levels = level_dimensions(width, height, count, bpp)
        mip_size = mip_header_size(count)
        if (header_size < 48 + mip_size or total != header_size + image_size + clut_size or offset + total > len(data) or image_size != sum(size for _, _, size in levels)):
            raise ValueError(f"invalid picture sizes at {offset}")
        miptbp1 = miptbp2 = 0
        if count > 1:
            miptbp1, miptbp2 = struct.unpack_from("<QQ", data, offset + 48)
            if struct.unpack_from(f"<{count}I", data, offset + 64) != tuple(size for _, _, size in levels):
                raise ValueError("mipmap sizes do not match dimensions")
            if any(data[offset + 64 + count * 4:offset + 48 + mip_size]):
                raise ValueError("nonzero mipmap header padding")
        user_space = data[offset + 48 + mip_size:offset + header_size]
        if user_space and (len(user_space) != 64 or not user_space.startswith(b"ICO\0")):
            raise ValueError("User Space must be exactly 64 bytes beginning with ICO\\0")
        image_data = data[offset + header_size:offset + header_size + image_size]
        clut = data[offset + header_size + image_size:offset + total]
        palette = transparency = None
        if bpp == 32:
            if clut_size or colors or clut_type:
                raise ValueError("RGBA32 cannot have a palette")
        else:
            if clut_type not in (2, 3, 0x82, 0x83):
                raise ValueError(f"unsupported palette type 0x{clut_type:02X}")
            channels = 3 if clut_type & 0x3F == 2 else 4
            if colors != 1 << bpp or clut_size != colors * channels:
                raise ValueError("unexpected palette entry count or size")
            entries = []
            for i in range(colors):
                pos = channels * (i if clut_type & 0x80 else palette_position(i, bpp))
                entries.append(clut[pos:pos + channels])
            palette = bytes(c for entry in entries for c in entry[:3])
            if channels == 4:
                transparency = bytes(entry[3] for entry in entries)
        images = []
        cursor = 0
        for w, h, size in levels:
            pixels = image_data[cursor:cursor + size]
            cursor += size
            if bpp == 32:
                image = Image.frombytes("RGBA", (w, h), bytes(pixels))
            else:
                if bpp == 4:
                    indices = bytearray(w * h)
                    indices[0::2] = bytes(p & 15 for p in pixels)
                    indices[1::2] = bytes(p >> 4 for p in pixels)
                    pixels = bytes(indices)
                image = Image.frombytes("P", (w, h), pixels)
                image.putpalette(palette)
                if transparency is not None:
                    image.info["transparency"] = transparency
            images.append(image)
        document["pictures"].append({
            "width": width, "height": height, "image_type": image_type,
            "clut_type": clut_type,
            "gs_tex0": f"0x{tex0:016X}", "gs_tex1": f"0x{tex1:016X}",
            "gs_regs": f"0x{regs:08X}", "gs_texclut": f"0x{texclut:08X}",
            "gs_miptbp1": f"0x{miptbp1:016X}", "gs_miptbp2": f"0x{miptbp2:016X}",
            "mipmaps": {"mode": "files", "levels": count},
        })
        pictures.append((images, bpp, user_space))
        offset += total
    if declared != len(pictures):
        document["declared_pictures"] = declared
    return document, pictures


def needs_json(document: dict, pictures: list) -> bool:
    """Check whether the PNG-only packer can reconstruct all parsed settings."""
    if document["version"] != 4 or len(pictures) != 1 or "declared_pictures" in document:
        return True
    settings = document["pictures"][0]
    images, bpp, user_space = pictures[0]
    width, height = images[0].size
    tex0 = ((width.bit_length() - 1) << 26) | ((height.bit_length() - 1) << 30)
    if bpp == 32:
        if len(images) != 1 or user_space:
            return True
        tex0 |= 1 << 34
    else:
        if settings["clut_type"] != 3:
            return True
        tex0 |= (0x14 if bpp == 4 else 0x13) << 20
    return (
        read_register(settings, "gs_tex0", 64) != tex0
        or read_register(settings, "gs_tex1", 64) != 0x260 + 4 * (len(images) - 1)
        or read_register(settings, "gs_regs", 32) != 0
        or read_register(settings, "gs_texclut", 32) != 0
        or read_register(settings, "gs_miptbp1", 64) != 0
        or read_register(settings, "gs_miptbp2", 64) != 0
    )


def unpack_layout(data: bytes) -> tuple[dict | None, list]:
    document, pictures = decode_document(data)
    return (document if needs_json(document, pictures) else None), pictures


def read_register(settings: dict, key: str, bits: int) -> int:
    value = settings[key]
    value = int(value, 0) if isinstance(value, str) else value
    if type(value) is not int or not 0 <= value < 1 << bits:
        raise ValueError(f"{key} must be an unsigned {bits}-bit integer")
    return value


def pack_picture(images: list[Image.Image], bpp: int, user_space: bytes, settings: dict) -> bytes:
    width, height = images[0].size
    levels = level_dimensions(width, height, len(images), bpp)
    clut_type = settings["clut_type"]
    if bpp == 32:
        if clut_type != 0:
            raise ValueError("RGBA32 requires clut_type=0")
        clut = b""
    else:
        if clut_type not in (2, 3, 0x82, 0x83):
            raise ValueError("unsupported JSON palette type")
        clut, _ = png_palette(images[0], bpp, clut_type)
    chunks = []
    for i, (image, (w, h, size)) in enumerate(zip(images, levels)):
        if image.size != (w, h):
            raise ValueError(f"level {i} must be {w}x{h}, got {image.size}")
        if bpp == 32:
            if image.mode not in ("RGB", "RGBA"):
                raise ValueError("RGBA32 picture requires RGB/RGBA PNG levels")
            payload = image.convert("RGBA").tobytes()
        else:
            if image.mode != "P":
                raise ValueError("indexed TIM2 picture requires indexed PNG levels")
            if png_palette(image, bpp, clut_type)[0] != clut:
                raise ValueError(f"level {i} has a different palette")
            payload = pack_pixels(image, bpp)
        if len(payload) != size:
            raise ValueError(f"level {i} has the wrong pixel byte size")
        chunks.append(payload)
    tex0 = read_register(settings, "gs_tex0", 64)
    tex1 = read_register(settings, "gs_tex1", 64)
    miptbp = [read_register(settings, key, 64) for key in ("gs_miptbp1", "gs_miptbp2")]
    image_type = {4: 4, 8: 5, 32: 3}[bpp]
    if (width, height) != (settings["width"], settings["height"]):
        tex0 = (tex0 & ~(0xFF << 26)) | ((width.bit_length() - 1) << 26) | ((height.bit_length() - 1) << 30)
        if tex0 >> 14 & 63:
            tbw = max(1, (width + 63) // 64)
            if tbw > 63:
                raise ValueError("resized texture exceeds GS TBW field")
            tex0 = (tex0 & ~(63 << 14)) | (tbw << 14)
        if any(miptbp):
            raise ValueError("resizing requires updating the nonzero gs_miptbp1/2 VRAM addresses")
    if image_type != settings["image_type"]:
        tex0 = (tex0 & ~(63 << 20)) | ({3: 0, 4: 0x14, 5: 0x13}[image_type] << 20)
    if len(images) != settings["mipmaps"]["levels"]:
        tex1 = (tex1 & ~(7 << 2)) | ((len(images) - 1) << 2)
    mip = b""
    if len(images) > 1:
        mip = struct.pack("<QQ", *miptbp)
        mip += struct.pack(f"<{len(levels)}I", *(size for _, _, size in levels))
        mip = mip.ljust(mip_header_size(len(images)), b"\0")
    header_size = 48 + len(mip) + len(user_space)
    image_size = sum(len(chunk) for chunk in chunks)
    total = header_size + image_size + len(clut)
    if total > 0xFFFFFFFF:
        raise ValueError("picture exceeds TIM2 size field")
    header = PICTURE_HEADER.pack(
        total, len(clut), image_size, header_size, 0 if bpp == 32 else 1 << bpp,
        0, len(images), clut_type, image_type, width, height, tex0, tex1,
        read_register(settings, "gs_regs", 32), read_register(settings, "gs_texclut", 32))
    return header + mip + user_space + b"".join(chunks) + clut


def load_document(path: Path) -> dict | None:
    sidecar = json_path(path)
    if not sidecar.exists():
        return None
    document = json.loads(sidecar.read_text(encoding="utf-8"))
    if isinstance(document, dict) and document.get("format") == TIM2_JSON:
        if document.get("version") not in (3, 4):
            raise ValueError("TIM2 JSON version must be 3 or 4")
        if not isinstance(document.get("pictures"), list) or not document["pictures"]:
            raise ValueError("TIM2 JSON must contain pictures")
        return document
    if isinstance(document, dict) and set(document) == {"levels", "filter"}:
        return None  # Existing mipmap-generation JSON.
    raise ValueError(f"unsupported TIM2/mipmap JSON: {sidecar}")


def document_levels(base: Path, settings: dict, forced_bpp: int | None) -> tuple[list[Image.Image], int]:
    def read(path: Path) -> Image.Image:
        with Image.open(path) as image:
            if image.format != "PNG" or image.mode not in ("P", "RGB", "RGBA"):
                raise ValueError(f"indexed or RGB/RGBA PNG required: {path}")
            image.load()
            return image.copy()
    image = read(base)
    bpp = (forced_bpp or png_depth(base)) if image.mode == "P" else 32
    if (settings["image_type"] in (4, 5)) != (image.mode == "P"):
        raise ValueError(f"PNG color type disagrees with TIM2 JSON: {base}")
    if bpp == 32 and forced_bpp is not None:
        raise ValueError("palette bit depth cannot be selected for RGB/RGBA PNG")
    mip = settings["mipmaps"]
    found = {}
    for path in base.parent.iterdir():
        index = mip_index(path, base.stem)
        if index is not None:
            if index in found or not path.is_file():
                raise ValueError(f"duplicate or invalid mipmap level {index}")
            found[index] = path
    if mip["mode"] == "json":
        if found:
            raise ValueError(f"JSON mipmap generation conflicts with mipmap PNGs: {base}")
        level_dimensions(image.width, image.height, mip["levels"], bpp)
        return generate_mipmaps(image, mip["levels"], bpp, mip["filter"]), bpp
    if mip["mode"] != "files":
        raise ValueError("JSON mipmaps.mode must be files or json")
    if sorted(found) != list(range(1, len(found) + 1)):
        raise ValueError(f"non-contiguous mipmap PNGs beside {base}")
    return [image] + [read(found[i]) for i in sorted(found)], bpp


def pack_document(base: Path, document: dict, forced_bpp: int | None) -> bytes:
    chunks = []
    for index, settings in enumerate(document["pictures"]):
        path = picture_path(base, index)
        images, bpp = document_levels(path, settings, forced_bpp)
        chunks.append(pack_picture(images, bpp, read_user_space(path), settings))
    count = document.get("declared_pictures", len(chunks))
    if type(count) is not int or not 1 <= count <= 65535:
        raise ValueError("invalid declared picture count")
    return struct.pack("<4sBBH8s", b"TIM2", document["version"], 0, count, bytes(8)) + b"".join(chunks)


def layout_paths(base: Path, document: dict | None, pictures: list, mode: str) -> list[Path]:
    if document is None:
        images, _, user_space = pictures[0]
        return asset_paths(base, len(images), user_space, mode)
    if mode not in ("files", "json"):
        raise ValueError(f"unknown mipmap mode {mode!r}")
    targets = [json_path(base)]
    for i, (images, _, user_space) in enumerate(pictures):
        png = picture_path(base, i)
        targets.append(png)
        if mode == "files":
            targets.extend(png.with_name(f"{png.stem}_mip{j}.png") for j in range(1, len(images)))
        if user_space:
            targets.append(user_path(png))
    return targets


def pack_png(path: Path, forced_bpp: int | None = None,
             mode: str = "files") -> bytes:
    document = load_document(path)
    if document is not None:
        return pack_document(path, document, forced_bpp)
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


def unpack_file(source: Path, output: Path, mode: str = "files", alpha: str = "raw") -> None:
    document, pictures = unpack_layout(source.read_bytes())
    if alpha not in ("raw", "png"):
        raise ValueError(f"unknown alpha mode: {alpha}")
    if alpha == "png":
        for images, _, _ in pictures:
            for image in images if mode == "files" else images[:1]:
                values = image.getchannel("A").tobytes() if image.mode == "RGBA" else image.info.get("transparency")
                if values is None:
                    continue
                if any(a > 128 for a in values):
                    raise ValueError(f"--alpha png requires TIM2 alpha <= 128: {source}")
                converted = bytes(255 if a == 128 else a * 2 for a in values)
                if image.mode == "RGBA":
                    image.putalpha(Image.frombytes("L", image.size, converted))
                else:
                    image.info["transparency"] = converted
    for path in layout_paths(output, document, pictures, mode):
        if path.exists():
            raise FileExistsError(f"output already exists: {path}")
    output.parent.mkdir(parents=True, exist_ok=True)
    for i, (images, bpp, user_space) in enumerate(pictures):
        png = picture_path(output, i)
        if document is not None:
            document["pictures"][i]["mipmaps"]["mode"] = mode
            if mode == "json":
                document["pictures"][i]["mipmaps"]["filter"] = "box"
        for j, image in enumerate(images if mode == "files" else images[:1]):
            target = png if j == 0 else png.with_name(f"{png.stem}_mip{j}.png")
            with target.open("xb") as stream:
                image.save(stream, format="PNG", bits=bpp if image.mode == "P" else 8)
        if user_space:
            with user_path(png).open("xb") as stream:
                stream.write(user_space)
        if document is None and mode == "json" and len(images) > 1:
            with json_path(output).open("x", encoding="utf-8") as stream:
                stream.write(json.dumps({"levels": len(images), "filter": "box"}, indent=2) + "\n")
    if document is not None:
        with json_path(output).open("x", encoding="utf-8") as stream:
            stream.write(json.dumps(document, indent=2) + "\n")
        if "declared_pictures" in document:
            print(f"WARNING: {source}: header declares {document['declared_pictures']} pictures, "
                  f"file contains {len(pictures)}; preserved in JSON.", file=sys.stderr)
    print(f"Unpacked {len(pictures)} picture(s) from {source} -> {output}")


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
    picture_files = set()
    for path in pngs:
        document = load_document(path)
        if document is not None:
            picture_files.update(picture_path(path, i).name.casefold() for i in range(1, len(document["pictures"])))
    flat = []
    for path in pngs:
        if path.name.casefold() in picture_files:
            continue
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


def unpack_dir(source: Path, output: Path, mode: str = "files", alpha: str = "raw") -> None:
    if output.exists():
        raise FileExistsError(f"output folder already exists: {output}")
    files = sorted(p for p in source.iterdir()
                   if p.is_file() and p.suffix.lower() == ".tm2")
    if not files:
        raise ValueError(f"no TM2 files in {source}")
    targets = set()
    for path in files:
        document, pictures = unpack_layout(path.read_bytes())
        for target in layout_paths(output / (path.stem + ".png"), document, pictures, mode):
            name = target.name.casefold()
            if name in targets:
                raise ValueError(f"output filename collision: {target.name}")
            targets.add(name)
    output.mkdir(parents=True)
    for path in files:
        unpack_file(path, output / (path.stem + ".png"), mode, alpha)
    print(f"Unpacked {len(files)} TM2 files -> {output}")

def unpack_all(source: Path, output: Path, mode: str = "files", alpha: str = "raw") -> bool:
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
            unpack_file(path, target, mode, alpha)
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
            with TemporaryDirectory(prefix="ico_tm2_verify_") as folder:
                png = Path(folder) / "image.png"
                with redirect_stdout(StringIO()):
                    unpack_file(path, png)
                rebuilt = pack_png(png)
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
        if action in ("unpack", "unpack-dir", "unpack-all"):
            command.add_argument("--alpha", choices=("raw", "png"), default="raw", help="raw: unchanged alpha (default); png: double 0-127, map 128 to 255, reject values above 128")
        if action in ("pack", "pack-dir", "verify"):
            command.add_argument("--bpp", type=int, choices=(4, 8), help="force 4/8-bit TIM2 if the editor changed PNG bit depth")
    args = parser.parse_args()
    try:
        if args.action == "verify-all":
            if not verify_all(args.source):
                parser.exit(1)
        elif args.action == "unpack":
            unpack_file(args.source, args.output, args.mipmaps, args.alpha)
        elif args.action == "pack":
            pack_file(args.source, args.output, args.bpp, args.mipmaps)
        elif args.action == "unpack-dir":
            unpack_dir(args.source, args.output, args.mipmaps, args.alpha)
        elif args.action == "unpack-all":
            if not unpack_all(args.source, args.output, args.mipmaps, args.alpha):
                parser.exit(1)
        elif args.action == "pack-dir":
            pack_dir(args.source, args.output, args.bpp, args.mipmaps)
        else:
            verify(args.source, args.output, args.bpp, args.mipmaps)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f"Error: {exc}\n")


if __name__ == "__main__":
    main()

