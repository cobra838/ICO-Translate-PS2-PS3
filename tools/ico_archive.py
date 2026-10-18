"""Lossless unpack/repack of ICO PAL DATA.DF, including nested DF archives.

Only the observed SCES-50760 layout is supported. No command overwrites files.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import struct
import zlib
from dataclasses import dataclass
from pathlib import Path, PurePosixPath


ROOT_RECORD = 40
INNER_RECORD = 0x224
ALIGNMENT = 2048
CHUNK = 1024 * 1024


@dataclass(frozen=True)
class Entry:
    index: int
    name: str
    offset: int
    size: int


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def file_digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(CHUNK):
            h.update(block)
    return h.hexdigest()


def safe_name(raw: bytes) -> str:
    name = raw.split(b"\0", 1)[0].decode("ascii")
    parts = PurePosixPath(name).parts
    if not name or name.startswith("/") or "\\" in name or not parts:
        raise ValueError(f"unsafe archive name: {name!r}")
    if not all(c.isalnum() or c in "_-./" for c in name):
        raise ValueError(f"unexpected archive name: {name!r}")
    return name


def inside(base: Path, relative: str) -> Path:
    path = base / relative
    if not path.resolve().is_relative_to(base.resolve()):
        raise ValueError(f"path outside unpack directory: {relative}")
    return path


def root_entries(stream) -> tuple[list[Entry], int]:
    stream.seek(0, 2)
    archive_size = stream.tell()
    stream.seek(0)
    count_bytes = stream.read(4)
    if len(count_bytes) != 4:
        raise ValueError("short DATA.DF header")
    count = struct.unpack("<I", count_bytes)[0]
    if not 0 < count < 10000 or 4 + count * ROOT_RECORD > archive_size:
        raise ValueError("invalid DATA.DF root table")
    rows = []
    for index in range(count):
        row = stream.read(ROOT_RECORD)
        name = safe_name(row[:32])
        offset, size = struct.unpack_from("<II", row, 32)
        rows.append(Entry(index, name, offset, size))
    previous_end = 4 + count * ROOT_RECORD
    for row in rows:
        if row.offset < previous_end or row.offset + row.size > archive_size or row.size == 0:
            raise ValueError(f"invalid root extent at {row.index}: {row.name}")
        previous_end = row.offset + row.size
    return rows, archive_size


def inner_entries(data: bytes) -> tuple[list[Entry], int]:
    if len(data) < 16:
        raise ValueError("short nested DF header")
    count, special_offset = struct.unpack_from("<II", data)
    table_end = 16 + count * INNER_RECORD
    if not 0 < count < 10000 or table_end > len(data):
        raise ValueError("invalid nested DF table")
    rows = []
    previous_end = table_end
    for index in range(count):
        start = 16 + index * INNER_RECORD
        name = safe_name(data[start + 16 : start + 16 + 0x200])
        size = struct.unpack_from("<I", data, start + 12)[0]
        offset = struct.unpack_from("<I", data, start + 0x214)[0]
        if offset != previous_end or offset + size > len(data) or size % 16:
            raise ValueError(f"invalid nested extent at {index}: {name}")
        rows.append(Entry(index, name, offset, size))
        previous_end = offset + size
    if previous_end != len(data) or special_offset not in {r.offset for r in rows}:
        raise ValueError("unsupported nested DF layout")
    return rows, special_offset


def read_at(stream, offset: int, size: int) -> bytes:
    stream.seek(offset)
    data = stream.read(size)
    if len(data) != size:
        raise EOFError(f"wanted {size} bytes at {offset}")
    return data


def write_new(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(data)


def unpack(archive: Path, target: Path) -> None:
    # Refuse reuse: old edits and a new manifest must never be silently mixed.
    target.mkdir(parents=True, exist_ok=False)
    manifest = {"format": "ico-pal-df-v1", "archive_size": archive.stat().st_size, "roots": []}
    with archive.open("rb") as source:
        roots, total_size = root_entries(source)
        manifest["archive_size"] = total_size
        prefix = read_at(source, 0, roots[0].offset)
        write_new(target / "layout/prefix.bin", prefix)
        manifest["prefix_sha256"] = digest(prefix)
        for row in roots:
            raw = read_at(source, row.offset, row.size)
            label = f"{row.index:04}_{row.name}"
            raw_path = f"root/{label}"
            write_new(target / raw_path, raw)
            item = {
                "index": row.index,
                "name": row.name,
                "offset": row.offset,
                "size": row.size,
                "raw_path": raw_path,
                "raw_sha256": digest(raw),
            }
            if row.name.upper().endswith(".DF"):
                data = zlib.decompress(raw, -15)
                members, special_offset = inner_entries(data)
                item["special_index"] = next(r.index for r in members if r.offset == special_offset)
                item["members"] = []
                for member in members:
                    source_name = PurePosixPath(member.name)
                    # Some original names contain ../; encode it as a literal
                    # directory name so it cannot escape the extraction tree.
                    parts = ["__parent__" if part == ".." else part for part in source_name.parts]
                    relative = PurePosixPath("nested", label, *parts[:-1],
                                             f"{member.index:05}_{parts[-1]}").as_posix()
                    content = data[member.offset : member.offset + member.size]
                    write_new(target / relative, content)
                    item["members"].append({
                        "index": member.index,
                        "name": member.name,
                        "offset": member.offset,
                        "size": member.size,
                        "path": relative,
                        "sha256": digest(content),
                    })
            manifest["roots"].append(item)
            next_offset = roots[row.index + 1].offset if row.index + 1 < len(roots) else total_size
            gap = read_at(source, row.offset + row.size, next_offset - row.offset - row.size)
            write_new(target / f"layout/gaps/{row.index:04}.bin", gap)
            print(f"[{row.index + 1}/{len(roots)}] {row.name}", flush=True)
    write_new(target / "manifest.json", (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    print(f"Unpacked {len(roots)} root entries to {target}")


def rebuild_inner(original: bytes, item: dict, base: Path) -> bytes | None:
    rows, special_offset = inner_entries(original)
    listed = item["members"]
    if len(rows) != len(listed):
        raise ValueError(f"member count changed in {item['name']}")
    replacement = []
    changed = False
    for row, metadata in zip(rows, listed):
        if row.index != metadata["index"] or row.name != metadata["name"]:
            raise ValueError(f"manifest mismatch in {item['name']}")
        data = inside(base, metadata["path"]).read_bytes()
        if len(data) % 16:
            raise ValueError(f"{metadata['path']}: size must be a multiple of 16 bytes")
        replacement.append(data)
        changed |= digest(data) != metadata["sha256"]
    if not changed:
        return None
    table_end = 16 + len(rows) * INNER_RECORD
    rebuilt = bytearray(original[:table_end])
    special_index = item["special_index"]
    if rows[special_index].offset != special_offset:
        raise ValueError(f"special offset mismatch in {item['name']}")
    for row, data in zip(rows, replacement):
        offset = len(rebuilt)
        start = 16 + row.index * INNER_RECORD
        struct.pack_into("<I", rebuilt, start + 12, len(data))
        struct.pack_into("<I", rebuilt, start + 0x214, offset)
        if row.index == special_index:
            struct.pack_into("<I", rebuilt, 4, offset)
        rebuilt.extend(data)
    inner_entries(rebuilt)
    compressor = zlib.compressobj(level=9, wbits=-15)
    return compressor.compress(rebuilt) + compressor.flush()


def stream_copy(source: Path, destination) -> None:
    with source.open("rb") as stream:
        while block := stream.read(CHUNK):
            destination.write(block)


def pad_to(stream, offset: int) -> None:
    if stream.tell() > offset:
        raise ValueError("archive layout overlap")
    remaining = offset - stream.tell()
    while remaining:
        part = min(CHUNK, remaining)
        stream.write(b"\0" * part)
        remaining -= part


def align(value: int) -> int:
    return (value + ALIGNMENT - 1) // ALIGNMENT * ALIGNMENT


def pack(folder: Path, output: Path, fixed_size: bool) -> None:
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("format") != "ico-pal-df-v1":
        raise ValueError("unsupported manifest format")
    prefix = (folder / "layout/prefix.bin").read_bytes()
    if digest(prefix) != manifest["prefix_sha256"]:
        raise ValueError("layout/prefix.bin was changed")
    roots = manifest["roots"]
    if struct.unpack_from("<I", prefix)[0] != len(roots):
        raise ValueError("root table count mismatch")
    payloads: list[tuple[Path | bytes, int, bool]] = []
    for index, item in enumerate(roots):
        if item["index"] != index:
            raise ValueError("root index mismatch")
        table_start = 4 + index * ROOT_RECORD
        if safe_name(prefix[table_start:table_start + 32]) != item["name"]:
            raise ValueError(f"root name mismatch at {index}")
        raw_path = inside(folder, item["raw_path"])
        raw_changed = file_digest(raw_path) != item["raw_sha256"]
        if "members" in item:
            raw = raw_path.read_bytes()
            if raw_changed:
                if any(file_digest(inside(folder, m["path"])) != m["sha256"] for m in item["members"]):
                    raise ValueError(f"both compressed DF and members changed: {item['name']}")
                inner_entries(zlib.decompress(raw, -15))
                new = None
            else:
                new = rebuild_inner(zlib.decompress(raw, -15), item, folder)
            payload = new if new is not None else raw_path
        else:
            payload = raw_path
        size = len(payload) if isinstance(payload, bytes) else payload.stat().st_size
        payloads.append((payload, size, raw_changed or isinstance(payload, bytes)))

    # Keep all original offsets when every payload still fits its original slot.
    old_size = manifest["archive_size"]
    keep_layout = True
    for index, (_, size, _) in enumerate(payloads):
        next_offset = roots[index + 1]["offset"] if index + 1 < len(roots) else old_size
        if size > next_offset - roots[index]["offset"]:
            keep_layout = False
            break
    positions = []
    if keep_layout:
        positions = [item["offset"] for item in roots]
        result_size = old_size
    else:
        cursor = len(prefix)
        for _, size, _ in payloads:
            cursor = align(cursor)
            positions.append(cursor)
            cursor += size
        result_size = align(cursor)
        if fixed_size:
            if result_size > old_size:
                raise ValueError(f"repacked archive needs {result_size} bytes; original has {old_size}")
            result_size = old_size
    header = bytearray(prefix)
    for index, (_, size, _) in enumerate(payloads):
        struct.pack_into("<II", header, 4 + index * ROOT_RECORD + 32, positions[index], size)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("xb") as destination:
        destination.write(header)
        for index, (payload, size, changed) in enumerate(payloads):
            pad_to(destination, positions[index])
            if isinstance(payload, bytes):
                destination.write(payload)
            else:
                stream_copy(payload, destination)
            if keep_layout and not changed and size == roots[index]["size"]:
                gap = folder / f"layout/gaps/{index:04}.bin"
                expected = (positions[index + 1] if index + 1 < len(roots) else old_size) - positions[index] - size
                if gap.stat().st_size != expected:
                    raise ValueError(f"gap size mismatch at {index}")
                stream_copy(gap, destination)
        pad_to(destination, result_size)
    print(f"Packed {len(roots)} root entries to {output} ({result_size} bytes)")
    if not any(changed for _, _, changed in payloads):
        print("No content changes; expected byte-identical round trip")


def check(archive: Path) -> None:
    inner_total = 0
    with archive.open("rb") as stream:
        roots, size = root_entries(stream)
        for row in roots:
            if row.name.upper().endswith(".DF"):
                inner, _ = inner_entries(zlib.decompress(read_at(stream, row.offset, row.size), -15))
                inner_total += len(inner)
    print(f"OK: {len(roots)} root entries, {inner_total} nested entries, {size} bytes")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    cmd = commands.add_parser("unpack", help="extract all entries and a lossless manifest")
    cmd.add_argument("archive", type=Path)
    cmd.add_argument("folder", type=Path, help="must not already exist")
    cmd = commands.add_parser("pack", help="rebuild DATA.DF from an unpacked folder")
    cmd.add_argument("folder", type=Path)
    cmd.add_argument("output", type=Path, help="must not already exist")
    cmd.add_argument("--fixed-size", action="store_true", help="reject output larger than original")
    cmd = commands.add_parser("check", help="validate root and nested archive structures")
    cmd.add_argument("archive", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "unpack":
            unpack(args.archive, args.folder)
        elif args.command == "pack":
            pack(args.folder, args.output, args.fixed_size)
        else:
            check(args.archive)
    except (OSError, ValueError, EOFError, zlib.error) as error:
        parser.exit(1, f"error: {error}\n")


if __name__ == "__main__":
    main()
