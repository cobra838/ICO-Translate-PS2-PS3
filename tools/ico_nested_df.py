"""Unpack or pack one complete compressed ICO PAL .DF file.

This tool does not open DATA.DF or JIM files.
"""

from __future__ import annotations

import argparse
import json
import struct
import subprocess
import zlib
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

RECORD = 0x224


@dataclass(frozen=True)
class Entry:
    index: int
    name: str
    offset: int
    size: int


def parse_header(header: bytes) -> tuple[list[Entry], int]:
    if len(header) < 16:
        raise ValueError("short DF header")
    count, special_offset = struct.unpack_from("<II", header)
    if not 0 < count < 10000 or len(header) != 16 + count * RECORD:
        raise ValueError("invalid DF table")
    rows = []
    cursor = len(header)
    for index in range(count):
        start = 16 + index * RECORD
        name = header[start + 16:start + 16 + 0x200].split(b"\0", 1)[0].decode("ascii")
        if (not name or name.startswith("/") or "\\" in name
                or not all(c.isalnum() or c in "_-./" for c in name)):
            raise ValueError(f"unsafe name at index {index}: {name!r}")
        size = struct.unpack_from("<I", header, start + 12)[0]
        offset = struct.unpack_from("<I", header, start + 0x214)[0]
        if offset != cursor or size % 16:
            raise ValueError(f"invalid extent at index {index}: {name}")
        rows.append(Entry(index, name, offset, size))
        cursor += size
    matches = [row.index for row in rows if row.offset == special_offset]
    if not matches:
        raise ValueError("invalid special DF offset")
    return rows, matches[0]


def decompress(path: Path) -> tuple[bytes, list[Entry], int]:
    decoder = zlib.decompressobj(-15)
    compressed = path.read_bytes()
    data = decoder.decompress(compressed) + decoder.flush()
    if not decoder.eof or decoder.unused_data:
        raise ValueError("invalid raw DEFLATE stream")
    if len(data) < 16:
        raise ValueError("short DF")
    count = struct.unpack_from("<I", data)[0]
    end = 16 + count * RECORD
    rows, special_index = parse_header(data[:end])
    if rows[-1].offset + rows[-1].size != len(data):
        raise ValueError("DF data length does not match its table")
    return data, rows, special_index


def member_path(folder: Path, row: Entry) -> Path:
    parts = ["__parent__" if part == ".." else part
             for part in PurePosixPath(row.name).parts]
    return folder.joinpath(*parts)


def list_archive(archive: Path) -> None:
    _, rows, _ = decompress(archive)
    for row in rows:
        print(f"{row.index:05}  {row.size:>10}  {row.name}")


def unpack(archive: Path, folder: Path, *, verbose: bool = True) -> None:
    if folder.exists():
        raise FileExistsError(f"output folder already exists: {folder}")
    data, rows, special_index = decompress(archive)
    folder.mkdir(parents=True)
    files = folder / "files"
    files.mkdir()
    layout = folder / "layout"
    layout.mkdir()
    (layout / "header.bin").write_bytes(data[:16 + len(rows) * RECORD])
    for row in rows:
        target = member_path(files, row)
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            with target.open("xb") as destination:
                destination.write(data[row.offset:row.offset + row.size])
        if verbose:
            print(f"{row.index + 1}/{len(rows)}  {row.name}", flush=True)
    manifest = {
        "format": "ico-pal-inner-df-v1",
        "special_index": special_index,
        "entries": [{"index": row.index, "name": row.name,
                     "offset": row.offset, "size": row.size} for row in rows],
    }
    (folder / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Unpacked {len(rows)} entries from {archive} to {folder}")


def compress_df(data: bytes, gzip_path: Path | None = None) -> bytes:
    if gzip_path is None:
        gzip_path = Path(__file__).resolve().parent / "gzip-1.15" / "gzip.exe"
    if not gzip_path.is_file():
        raise ValueError(f"gzip executable not found: {gzip_path}")
    result = subprocess.run([str(gzip_path), "-n", "-6", "-c"], input=data,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            check=False)
    if result.returncode:
        message = result.stderr.decode("utf-8", errors="replace").strip()
        raise ValueError(f"gzip failed: {message}")
    wrapped = result.stdout
    if len(wrapped) < 18 or wrapped[:4] != b"\x1f\x8b\x08\x00":
        raise ValueError("gzip produced an unexpected header")
    expected_crc, expected_size = struct.unpack_from("<II", wrapped, len(wrapped) - 8)
    if expected_crc != zlib.crc32(data) or expected_size != (len(data) & 0xFFFFFFFF):
        raise ValueError("gzip produced an invalid checksum or size")
    compressed = wrapped[10:-8]
    decoder = zlib.decompressobj(-15)
    decoded = decoder.decompress(compressed) + decoder.flush()
    if not decoder.eof or decoder.unused_data or decoded != data:
        raise ValueError("DEFLATE output does not reproduce the input")
    return compressed


def pack(folder: Path, output: Path, *, gzip_path: Path | None = None) -> None:
    if output.exists():
        raise FileExistsError(f"output already exists: {output}")
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("format") != "ico-pal-inner-df-v1":
        raise ValueError("unsupported nested DF manifest")
    header = (folder / "layout" / "header.bin").read_bytes()
    rows, special_index = parse_header(header)
    listed = [{"index": row.index, "name": row.name,
               "offset": row.offset, "size": row.size} for row in rows]
    if (manifest.get("entries") != listed
            or manifest.get("special_index") != special_index):
        raise ValueError("manifest does not match DF header")
    files = folder / "files"
    expected = {member_path(files, row).resolve() for row in rows}
    actual = {path.resolve() for path in files.rglob("*") if path.is_file()}
    if actual != expected:
        raise ValueError(f"files folder must contain exactly {len(rows)} extracted files")
    rebuilt = bytearray(header)
    for row in rows:
        payload = member_path(files, row).read_bytes()
        padding = (-len(payload)) % 16
        if padding:
            payload += b"\0" * padding
            print(f"file {row.index}: added {padding} zero padding bytes")
        offset = len(rebuilt)
        if offset > 0xFFFFFFFF or len(payload) > 0xFFFFFFFF:
            raise ValueError("DF exceeds 32-bit offset limit")
        start = 16 + row.index * RECORD
        struct.pack_into("<I", rebuilt, start + 12, len(payload))
        struct.pack_into("<I", rebuilt, start + 0x214, offset)
        if row.index == special_index:
            struct.pack_into("<I", rebuilt, 4, offset)
        rebuilt.extend(payload)
    if len(rebuilt) > 0xFFFFFFFF:
        raise ValueError("DF exceeds 32-bit size limit")
    compressed = compress_df(bytes(rebuilt), gzip_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("xb") as destination:
        destination.write(compressed)
    print(f"Packed {len(rows)} files to {output} ({len(compressed)} bytes)")


def unpack_dir(source: Path, folder: Path) -> None:
    if not source.is_dir():
        raise ValueError(f"input is not a folder: {source}")
    if folder.exists():
        raise FileExistsError(f"output folder already exists: {folder}")
    archives = sorted(
        (path for path in source.iterdir()
         if path.is_file() and path.suffix.upper() == ".DF"),
        key=lambda path: path.name.casefold())
    if not archives:
        raise ValueError(f"no .DF files in folder: {source}")
    folder.mkdir(parents=True)
    for index, archive in enumerate(archives, 1):
        unpack(archive, folder / archive.name, verbose=False)
        print(f"{index}/{len(archives)}  {archive.name}", flush=True)
    manifest = {
        "format": "ico-pal-inner-df-batch-v1",
        "archives": [archive.name for archive in archives],
    }
    (folder / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")
    print(f"Unpacked {len(archives)} DF archives to {folder}")


def pack_dir(folder: Path, output: Path, *, gzip_path: Path | None = None) -> None:
    if output.exists():
        raise FileExistsError(f"output folder already exists: {output}")
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("format") != "ico-pal-inner-df-batch-v1":
        raise ValueError("unsupported DF batch manifest")
    names = manifest.get("archives")
    if (not isinstance(names, list) or not names
            or any(not isinstance(name, str) or Path(name).name != name
                   or name in (".", "..") or Path(name).suffix.upper() != ".DF"
                   for name in names)
            or len({name.casefold() for name in names}) != len(names)):
        raise ValueError("invalid DF archive list in batch manifest")
    actual = {path.name.casefold() for path in folder.iterdir() if path.is_dir()}
    if actual != {name.casefold() for name in names}:
        raise ValueError("batch folder must contain every listed DF folder")
    output.mkdir(parents=True)
    for index, name in enumerate(names, 1):
        pack(folder / name, output / name, gzip_path=gzip_path)
        print(f"{index}/{len(names)}  {name}", flush=True)
    print(f"Packed {len(names)} DF archives to {output}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    listing = commands.add_parser("list", help="list files in one DF")
    listing.add_argument("archive", type=Path)
    extracting = commands.add_parser("unpack", help="unpack every file from one DF")
    extracting.add_argument("archive", type=Path)
    extracting.add_argument("folder", type=Path)
    packing = commands.add_parser("pack", help="pack every file from the unpacked folder")
    packing.add_argument("folder", type=Path)
    packing.add_argument("output", type=Path)
    packing.add_argument("--gzip", type=Path, help="use another gzip executable instead of bundled gzip 1.15")
    batch_extract = commands.add_parser("unpack-dir", help="unpack every DF directly in a folder")
    batch_extract.add_argument("source", type=Path)
    batch_extract.add_argument("folder", type=Path)
    batch_pack = commands.add_parser("pack-dir", help="pack every DF folder from a batch")
    batch_pack.add_argument("folder", type=Path)
    batch_pack.add_argument("output", type=Path)
    batch_pack.add_argument("--gzip", type=Path, help="use another gzip executable instead of bundled gzip 1.15")
    args = parser.parse_args()
    try:
        if args.command == "list":
            list_archive(args.archive)
        elif args.command == "unpack":
            unpack(args.archive, args.folder)
        elif args.command == "pack":
            pack(args.folder, args.output, gzip_path=args.gzip)
        elif args.command == "unpack-dir":
            unpack_dir(args.source, args.folder)
        else:
            pack_dir(args.folder, args.output, gzip_path=args.gzip)
    except (OSError, UnicodeError, ValueError, EOFError, zlib.error) as error:
        parser.exit(1, f"error: {error}\n")


if __name__ == "__main__":
    main()