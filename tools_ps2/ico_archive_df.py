"""Unpack or pack the complete top level of ICO PAL DATA.DF.

Nested DF and JIM files remain untouched. Packing reads every extracted file.
"""

from __future__ import annotations

import argparse
import json
import shutil
import struct
from dataclasses import dataclass
from pathlib import Path

RECORD = 40
ALIGNMENT = 2048
CHUNK = 1024 * 1024


@dataclass(frozen=True)
class Entry:
    index: int
    name: str
    offset: int
    size: int


def table(prefix: bytes) -> list[Entry]:
    if len(prefix) < 4:
        raise ValueError("short DATA.DF header")
    count = struct.unpack_from("<I", prefix)[0]
    if not 0 < count < 10000 or 4 + count * RECORD > len(prefix):
        raise ValueError("invalid DATA.DF table")
    rows = []
    for index in range(count):
        start = 4 + index * RECORD
        name = prefix[start:start + 32].split(b"\0", 1)[0].decode("ascii")
        if not name or "/" in name or "\\" in name or name in {".", ".."}:
            raise ValueError(f"unsafe name at index {index}: {name!r}")
        offset, size = struct.unpack_from("<II", prefix, start + 32)
        if not size:
            raise ValueError(f"empty entry at index {index}")
        rows.append(Entry(index, name, offset, size))
    if rows[0].offset != len(prefix):
        raise ValueError("header length does not match first file offset")
    previous_end = len(prefix)
    for row in rows:
        if row.offset < previous_end:
            raise ValueError(f"overlapping entry at index {row.index}")
        previous_end = row.offset + row.size
    return rows


def read_table(source) -> tuple[bytes, list[Entry], int]:
    source.seek(0, 2)
    total = source.tell()
    source.seek(0)
    count_data = source.read(4)
    if len(count_data) != 4:
        raise ValueError("short DATA.DF header")
    count = struct.unpack("<I", count_data)[0]
    if not 0 < count < 10000:
        raise ValueError("invalid DATA.DF entry count")
    source.seek(4)
    records = source.read(count * RECORD)
    if len(records) != count * RECORD:
        raise ValueError("short DATA.DF table")
    first_offset = struct.unpack_from("<I", records, 32)[0]
    if first_offset < 4 + count * RECORD or first_offset > total:
        raise ValueError("invalid first file offset")
    source.seek(0)
    prefix = source.read(first_offset)
    rows = table(prefix)
    if rows[-1].offset + rows[-1].size > total:
        raise ValueError("last file exceeds DATA.DF")
    return prefix, rows, total


def copy_at(source, destination, offset: int, size: int) -> None:
    source.seek(offset)
    while size:
        block = source.read(min(size, CHUNK))
        if not block:
            raise EOFError(f"short read at {offset}")
        destination.write(block)
        size -= len(block)


def pad_to(destination, offset: int) -> None:
    remaining = offset - destination.tell()
    if remaining < 0:
        raise ValueError("archive layout overlap")
    while remaining:
        length = min(remaining, CHUNK)
        destination.write(b"\0" * length)
        remaining -= length


def file_name(row: Entry) -> str:
    return row.name


def list_archive(archive: Path) -> None:
    with archive.open("rb") as source:
        _, rows, _ = read_table(source)
    for row in rows:
        print(f"{row.index:04}  {row.size:>10}  {row.name}")


def unpack(archive: Path, folder: Path) -> None:
    if folder.exists():
        raise FileExistsError(f"output folder already exists: {folder}")
    with archive.open("rb") as source:
        prefix, rows, total = read_table(source)
        folder.mkdir(parents=True)
        files = folder / "files"
        gaps = folder / "layout" / "gaps"
        files.mkdir()
        gaps.mkdir(parents=True)
        (folder / "layout" / "prefix.bin").write_bytes(prefix)
        for index, row in enumerate(rows):
            target = files / file_name(row)
            if not target.exists():
                with target.open("xb") as destination:
                    copy_at(source, destination, row.offset, row.size)
            next_offset = rows[index + 1].offset if index + 1 < len(rows) else total
            with (gaps / f"{index:04}.bin").open("xb") as destination:
                copy_at(source, destination, row.offset + row.size,
                        next_offset - row.offset - row.size)
            print(f"{index + 1}/{len(rows)}  {row.name}", flush=True)
    manifest = {
        "format": "ico-pal-data-df-v1",
        "archive_size": total,
        "entries": [{"index": row.index, "name": row.name,
                     "offset": row.offset, "size": row.size} for row in rows],
    }
    (folder / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Unpacked {len(rows)} entries ({len({row.name.casefold() for row in rows})} unique files) to {folder}")


def pack(folder: Path, output: Path) -> None:
    if output.exists():
        raise FileExistsError(f"output already exists: {output}")
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("format") != "ico-pal-data-df-v1":
        raise ValueError("unsupported DATA.DF manifest")
    prefix = (folder / "layout" / "prefix.bin").read_bytes()
    rows = table(prefix)
    listed = [{"index": row.index, "name": row.name,
               "offset": row.offset, "size": row.size} for row in rows]
    if manifest.get("entries") != listed:
        raise ValueError("manifest does not match DATA.DF header")
    files = folder / "files"
    expected = {file_name(row) for row in rows}
    actual = {path.name for path in files.iterdir() if path.is_file()}
    if actual != expected or any(not path.is_file() for path in files.iterdir()):
        raise ValueError(f"files folder must contain exactly {len(rows)} extracted files")
    gaps = [folder / "layout" / "gaps" / f"{index:04}.bin"
            for index in range(len(rows))]
    if any(not gap.is_file() for gap in gaps):
        raise ValueError("missing layout gap")
    old_size = manifest.get("archive_size")
    if not isinstance(old_size, int) or old_size < rows[-1].offset + rows[-1].size:
        raise ValueError("invalid original archive size")
    for index, row in enumerate(rows):
        next_offset = rows[index + 1].offset if index + 1 < len(rows) else old_size
        if gaps[index].stat().st_size != next_offset - row.offset - row.size:
            raise ValueError(f"layout gap size mismatch at {index}")
    paths = [files / file_name(row) for row in rows]
    sizes = [path.stat().st_size for path in paths]
    if any(not 0 < size <= 0xFFFFFFFF for size in sizes):
        raise ValueError("invalid extracted file size")
    fits = all(
        sizes[index] <= (rows[index + 1].offset if index + 1 < len(rows)
                         else old_size) - row.offset
        for index, row in enumerate(rows)
    )
    if fits:
        positions = [row.offset for row in rows]
        result_size = old_size
    else:
        positions = []
        cursor = len(prefix)
        for size in sizes:
            cursor = (cursor + ALIGNMENT - 1) // ALIGNMENT * ALIGNMENT
            positions.append(cursor)
            cursor += size
        result_size = (cursor + ALIGNMENT - 1) // ALIGNMENT * ALIGNMENT
    if any(position > 0xFFFFFFFF for position in positions):
        raise ValueError("DATA.DF exceeds 32-bit offset limit")
    header = bytearray(prefix)
    for index, size in enumerate(sizes):
        struct.pack_into("<II", header, 4 + index * RECORD + 32,
                         positions[index], size)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("xb") as destination:
        destination.write(header)
        for index, row in enumerate(rows):
            pad_to(destination, positions[index])
            with paths[index].open("rb") as payload:
                shutil.copyfileobj(payload, destination, CHUNK)
            if destination.tell() != positions[index] + sizes[index]:
                raise ValueError(f"file changed during packing: {paths[index]}")
            next_offset = positions[index + 1] if index + 1 < len(rows) else result_size
            if fits and sizes[index] == row.size:
                with gaps[index].open("rb") as gap:
                    shutil.copyfileobj(gap, destination, CHUNK)
            else:
                pad_to(destination, next_offset)
        pad_to(destination, result_size)
    print(f"Packed {len(rows)} top-level files to {output} ({result_size} bytes)")
    if not fits:
        print(f"Offsets recalculated; archive size {old_size} -> {result_size} bytes")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    listing = commands.add_parser("list", help="list top-level files")
    listing.add_argument("archive", type=Path)
    extracting = commands.add_parser("unpack", help="unpack all top-level files")
    extracting.add_argument("archive", type=Path)
    extracting.add_argument("folder", type=Path)
    packing = commands.add_parser("pack", help="pack all files from the unpacked folder")
    packing.add_argument("folder", type=Path)
    packing.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "list":
            list_archive(args.archive)
        elif args.command == "unpack":
            unpack(args.archive, args.folder)
        else:
            pack(args.folder, args.output)
    except (OSError, UnicodeError, ValueError, EOFError) as error:
        parser.exit(1, f"error: {error}\n")


if __name__ == "__main__":
    main()