"""Unpack or pack one complete ICO PAL language JIM file.

Each 0x8800-byte slot contains one TIM2 image and 0x0A padding.
"""

from __future__ import annotations

import argparse
import json
import struct
from pathlib import Path

SLOT = 0x8800
MIN_TIM2 = 64


def tim2_size(data: bytes) -> int:
    if len(data) < MIN_TIM2 or data[:4] != b"TIM2":
        raise ValueError("not a TIM2 image")
    if struct.unpack_from("<H", data, 6)[0] != 1:
        raise ValueError("expected one TIM2 picture")
    size = 16 + struct.unpack_from("<I", data, 16)[0]
    if not MIN_TIM2 <= size <= SLOT:
        raise ValueError(f"TIM2 image does not fit a JIM slot: {size} bytes")
    return size


def records(path: Path) -> list[bytes]:
    data = path.read_bytes()
    if not data or len(data) % SLOT:
        raise ValueError("JIM size is not a multiple of 0x8800")
    result = [data[start:start + SLOT] for start in range(0, len(data), SLOT)]
    for index, record in enumerate(result):
        try:
            size = tim2_size(record)
            if record[size:] != b"\x0a" * (SLOT - size):
                raise ValueError("unexpected JIM padding")
        except ValueError as error:
            raise ValueError(f"invalid JIM record {index}: {error}") from error
    return result


def list_archive(jim: Path) -> None:
    for index, record in enumerate(records(jim)):
        print(f"{index:03}  {tim2_size(record):>5} bytes  TIM2")


def unpack(jim: Path, folder: Path, *, verbose: bool = True) -> None:
    if folder.exists():
        raise FileExistsError(f"output folder already exists: {folder}")
    source = records(jim)
    folder.mkdir(parents=True)
    files = folder / "files"
    files.mkdir()
    for index, record in enumerate(source):
        target = files / f"{index:03}.tm2"
        with target.open("xb") as destination:
            destination.write(record[:tim2_size(record)])
        if verbose:
            print(f"{index + 1}/{len(source)}  {target}", flush=True)
    manifest = {
        "format": "ico-pal-jim-v1",
        "slot_size": SLOT,
        "padding_byte": 10,
        "count": len(source),
    }
    (folder / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Unpacked {len(source)} TIM2 images to {folder}")


def pack(folder: Path, output: Path) -> None:
    if output.exists():
        raise FileExistsError(f"output already exists: {output}")
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    if (manifest.get("format") != "ico-pal-jim-v1"
            or manifest.get("slot_size") != SLOT
            or manifest.get("padding_byte") != 10):
        raise ValueError("unsupported JIM manifest")
    count = manifest.get("count")
    if not isinstance(count, int) or not 0 < count < 10000:
        raise ValueError("invalid JIM image count")
    files = folder / "files"
    expected = {f"{index:03}.tm2" for index in range(count)}
    actual = {path.name for path in files.iterdir() if path.is_file()}
    if actual != expected or any(not path.is_file() for path in files.iterdir()):
        raise ValueError(f"files folder must contain exactly {count} TIM2 images")
    payloads = []
    for index in range(count):
        data = (files / f"{index:03}.tm2").read_bytes()
        if len(data) != tim2_size(data):
            raise ValueError(f"TIM2 image {index} has trailing bytes or is truncated")
        payloads.append(data)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("xb") as destination:
        for payload in payloads:
            destination.write(payload)
            destination.write(b"\x0a" * (SLOT - len(payload)))
    print(f"Packed {count} TIM2 images to {output} ({count * SLOT} bytes)")


def unpack_dir(source: Path, folder: Path) -> None:
    if not source.is_dir():
        raise ValueError(f"input is not a folder: {source}")
    if folder.exists():
        raise FileExistsError(f"output folder already exists: {folder}")
    archives = sorted(
        (path for path in source.iterdir()
         if path.is_file() and path.suffix.lower() == ".jim"),
        key=lambda path: path.name.casefold())
    if not archives:
        raise ValueError(f"no .jim files in folder: {source}")
    folder.mkdir(parents=True)
    for index, archive in enumerate(archives, 1):
        unpack(archive, folder / archive.name, verbose=False)
        print(f"{index}/{len(archives)}  {archive.name}", flush=True)
    manifest = {
        "format": "ico-pal-jim-batch-v1",
        "archives": [archive.name for archive in archives],
    }
    (folder / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")
    print(f"Unpacked {len(archives)} JIM archives to {folder}")


def pack_dir(folder: Path, output: Path) -> None:
    if output.exists():
        raise FileExistsError(f"output folder already exists: {output}")
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("format") != "ico-pal-jim-batch-v1":
        raise ValueError("unsupported JIM batch manifest")
    names = manifest.get("archives")
    if (not isinstance(names, list) or not names
            or any(not isinstance(name, str) or Path(name).name != name
                   or name in (".", "..") or Path(name).suffix.lower() != ".jim"
                   for name in names)
            or len({name.casefold() for name in names}) != len(names)):
        raise ValueError("invalid JIM archive list in batch manifest")
    actual = {path.name.casefold() for path in folder.iterdir() if path.is_dir()}
    if actual != {name.casefold() for name in names}:
        raise ValueError("batch folder must contain every listed JIM folder")
    output.mkdir(parents=True)
    for index, name in enumerate(names, 1):
        pack(folder / name, output / name)
        print(f"{index}/{len(names)}  {name}", flush=True)
    print(f"Packed {len(names)} JIM archives to {output}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    listing = commands.add_parser("list", help="list TIM2 images in one JIM")
    listing.add_argument("jim", type=Path)
    extracting = commands.add_parser("unpack", help="unpack every TIM2 image")
    extracting.add_argument("jim", type=Path)
    extracting.add_argument("folder", type=Path)
    packing = commands.add_parser("pack", help="pack every image from the unpacked folder")
    packing.add_argument("folder", type=Path)
    packing.add_argument("output", type=Path)
    batch_extract = commands.add_parser("unpack-dir", help="unpack every JIM directly in a folder")
    batch_extract.add_argument("source", type=Path)
    batch_extract.add_argument("folder", type=Path)
    batch_pack = commands.add_parser("pack-dir", help="pack every JIM folder from a batch")
    batch_pack.add_argument("folder", type=Path)
    batch_pack.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "list":
            list_archive(args.jim)
        elif args.command == "unpack":
            unpack(args.jim, args.folder)
        elif args.command == "pack":
            pack(args.folder, args.output)
        elif args.command == "unpack-dir":
            unpack_dir(args.source, args.folder)
        else:
            pack_dir(args.folder, args.output)
    except (OSError, UnicodeError, ValueError) as error:
        parser.exit(1, f"error: {error}\n")


if __name__ == "__main__":
    main()