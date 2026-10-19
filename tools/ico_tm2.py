"""Unpack and pack indexed TIM2 textures as PNG, mipmap PNGs, and .user.bin.

By default, each mipmap is a separate name_mipN.png file. Optional JSON mode
regenerates mipmaps and need not reproduce the original bytes.
"""

from __future__ import annotations

import argparse
import json
import re
import struct
from pathlib import Path

try:
    from PIL import Image
except ImportError as exc:
    raise SystemExit("Pillow is required: python -m pip install Pillow") from exc

import tim2_mipmap_helper as mipmaps


PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
FILE_HEADER = struct.pack("<4sBBH8s", b"TIM2", 4, 0, 1, bytes(8))


def tim2_header(width: int, height: int, bpp: int, count: int = 1,
                user_space: bytes = b"") -> bytes:
    """Build the supported one-picture ICO header, with optional mipmaps/User Space."""
    if user_space and (len(user_space) != 64 or not user_space.startswith(b"ICO\0")):
        raise ValueError("User Space must be exactly 64 bytes beginning with ICO\\0")
    if count != 1:
        header = bytearray(mipmaps.make_header(width, height, count, bpp))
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
    if (width < 1 or height < 1 or width > 32768 or height > 32768
            or width & (width - 1) or height & (height - 1)):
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
    if len(data) < 64 or data[:4] != b"TIM2":
        raise ValueError("not a TIM2 file")
    if data[:16] != FILE_HEADER:
        raise ValueError("only one-picture TIM2 version 4 files are supported")
    image_type = data[35]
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
    levels = ([(width, height, width * height * bpp // 8)] if count == 1 else
              mipmaps.level_dimensions(width, height, count, bpp))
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
    levels = ([(width, height, width * height * bpp // 8)] if len(images) == 1 else
              mipmaps.level_dimensions(width, height, len(images), bpp))
    clut, _ = mipmaps.png_palette(images[0], bpp)
    pixels = []
    for index, (image, (w, h, size)) in enumerate(zip(images, levels)):
        if image.size != (w, h):
            raise ValueError(f"level {index} must be {w}x{h}, got {image.size}")
        if mipmaps.png_palette(image, bpp)[0] != clut:
            raise ValueError(f"level {index} has a different palette; all levels share one TIM2 CLUT")
        payload = mipmaps.pack_pixels(image, bpp)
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
            result.append(mipmaps.json_path(png))
    if user_space:
        result.append(user_path(png))
    return result


def pack_png(path: Path, forced_bpp: int | None = None,
             mode: str = "files") -> bytes:
    bpp = forced_bpp or png_depth(path)
    base = mipmaps.read_png(path)
    mip_files = [p for p in path.parent.iterdir()
                 if mipmaps.mip_index(p, path.stem) is not None]
    if mode == "files":
        if mipmaps.json_path(path).exists():
            raise ValueError(f"mipmap JSON exists beside {path}; select --mipmaps json")
        images = ([mipmaps.read_png(p) for p in mipmaps.find_file_levels(path)]
                  if mip_files else [base])
    elif mode == "json":
        if mip_files:
            raise ValueError(f"mipmap PNG files exist beside {path}; select --mipmaps files")
        settings_path = mipmaps.json_path(path)
        if settings_path.exists():
            settings = json.loads(settings_path.read_text(encoding="utf-8"))
            if not isinstance(settings, dict) or set(settings) != {"levels", "filter"}:
                raise ValueError("mipmap JSON must contain only levels and filter")
            images = mipmaps.generate_mipmaps(base, settings["levels"], bpp,
                                              settings["filter"])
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
        images[0].save(target, format="PNG", bits=bpp)
    if len(images) > 1:
        if mode == "files":
            for index, image in enumerate(images[1:], 1):
                with output.with_name(f"{output.stem}_mip{index}.png").open("xb") as target:
                    image.save(target, format="PNG", bits=bpp)
        elif mode == "json":
            mipmaps.json_path(output).write_text(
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


def verify(source: Path, png: Path, bpp: int | None,
           mode: str = "files") -> None:
    original = source.read_bytes()
    rebuilt = pack_png(png, bpp, mode)
    if original == rebuilt:
        print(f"Byte-exact: {source} == rebuilt {png}")
        return
    offset = next((i for i, (a, b) in enumerate(zip(original, rebuilt))
                   if a != b), min(len(original), len(rebuilt)))
    raise ValueError(f"TM2 differs at offset {offset}; "
                     f"original {len(original)} bytes, rebuilt {len(rebuilt)} bytes")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for action in ("unpack", "pack", "unpack-dir", "pack-dir", "verify"):
        command = commands.add_parser(action)
        command.add_argument("source", type=Path)
        command.add_argument("output", type=Path)
        command.add_argument("--mipmaps", choices=("files", "json"), default="files",
                             help="separate mip PNG files (default), or regenerate from JSON")
        if action in ("pack", "pack-dir", "verify"):
            command.add_argument("--bpp", type=int, choices=(4, 8),
                                 help="force 4/8-bit TIM2 if the editor changed PNG bit depth")
    args = parser.parse_args()
    try:
        if args.action == "unpack":
            unpack_file(args.source, args.output, args.mipmaps)
        elif args.action == "pack":
            pack_file(args.source, args.output, args.bpp, args.mipmaps)
        elif args.action == "unpack-dir":
            unpack_dir(args.source, args.output, args.mipmaps)
        elif args.action == "pack-dir":
            pack_dir(args.source, args.output, args.bpp, args.mipmaps)
        else:
            verify(args.source, args.output, args.bpp, args.mipmaps)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f"Error: {exc}\n")


if __name__ == "__main__":
    main()

