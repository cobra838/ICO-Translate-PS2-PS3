"""Inspect ICO's DATA.DF and extract its uncompressed top-level members."""

from __future__ import annotations

import argparse
import struct
from pathlib import Path


ROOT_ENTRY_SIZE = 40
JIM_RECORD_SIZE = 0x8800


def entries(archive: Path) -> list[tuple[int, str, int, int]]:
    archive_size = archive.stat().st_size
    with archive.open("rb") as stream:
        count_data = stream.read(4)
        if len(count_data) != 4:
            raise ValueError("DATA.DF is too short")
        count = struct.unpack("<I", count_data)[0]
        if not 0 < count < 10000 or 4 + count * ROOT_ENTRY_SIZE > archive_size:
            raise ValueError(f"invalid DATA.DF entry count: {count}")
        result = []
        for index in range(count):
            row = stream.read(ROOT_ENTRY_SIZE)
            name = row[:32].split(b"\0", 1)[0].decode("ascii")
            offset, size = struct.unpack_from("<II", row, 32)
            if not name or Path(name).name != name or "\\" in name:
                raise ValueError(f"unsafe member name at index {index}: {name!r}")
            if size == 0 or offset < 4 + count * ROOT_ENTRY_SIZE or offset + size > archive_size:
                raise ValueError(f"invalid offset or size for {name}")
            result.append((index, name, offset, size))
    return result


def extract(archive: Path, output: Path, names: list[str]) -> None:
    table = entries(archive)
    with archive.open("rb") as stream:
        for name in names:
            matches = [entry for entry in table if entry[1].lower() == name.lower()]
            if len(matches) != 1:
                raise ValueError(f"expected one member named {name!r}, found {len(matches)}")
            _, actual_name, offset, size = matches[0]
            if actual_name.upper().endswith(".DF"):
                raise ValueError(f"{actual_name} is compressed; use df-read2 for nested .DF files")
            output.mkdir(parents=True, exist_ok=True)
            target = output / actual_name
            if target.exists():
                raise FileExistsError(target)
            stream.seek(offset)
            with target.open("xb") as destination:
                remaining = size
                while remaining:
                    chunk = stream.read(min(1024 * 1024, remaining))
                    if not chunk:
                        raise EOFError(actual_name)
                    destination.write(chunk)
                    remaining -= len(chunk)
            print(f"{target} ({size} bytes)")


def split_jim(jim: Path, output: Path) -> None:
    size = jim.stat().st_size
    if size % JIM_RECORD_SIZE:
        raise ValueError("unexpected .jim size; only the PAL subtitle JIM layout is supported")
    with jim.open("rb") as stream:
        for index in range(size // JIM_RECORD_SIZE):
            record = stream.read(JIM_RECORD_SIZE)
            if record[:4] != b"TIM2" or struct.unpack_from("<H", record, 6)[0] != 1:
                raise ValueError(f"invalid TIM2 record {index}")
            picture_size = struct.unpack_from("<I", record, 16)[0]
            tm2_size = 16 + picture_size
            if not 64 <= tm2_size <= JIM_RECORD_SIZE:
                raise ValueError(f"invalid TIM2 size in record {index}")
            output.mkdir(parents=True, exist_ok=True)
            target = output / f"{index:03}.tm2"
            with target.open("xb") as destination:
                destination.write(record[:tm2_size])
    print(f"{size // JIM_RECORD_SIZE} TIM2 files -> {output}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    listing = commands.add_parser("list", help="list top-level DATA.DF members")
    listing.add_argument("archive", type=Path)
    extracting = commands.add_parser("extract", help="extract named uncompressed members")
    extracting.add_argument("archive", type=Path)
    extracting.add_argument("output", type=Path)
    extracting.add_argument("names", nargs="+", help="exact member names")
    splitting = commands.add_parser("split-jim", help="split a PAL subtitle JIM into TIM2 images")
    splitting.add_argument("jim", type=Path)
    splitting.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.command == "list":
        for index, name, offset, size in entries(args.archive):
            print(f"{index:3} {name:32} offset={offset:10} size={size:10}")
    elif args.command == "extract":
        extract(args.archive, args.output, args.names)
    else:
        split_jim(args.jim, args.output)


if __name__ == "__main__":
    main()
