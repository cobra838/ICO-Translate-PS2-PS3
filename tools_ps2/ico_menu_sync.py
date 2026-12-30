"""Copy one edited menu set to all unpacked ICO PAL stage archives.

This changes only the five TIM2 files in files/text/menu_PAL_<language>. It does not
pack any .DF archives or touch the outer data.df.
"""

from __future__ import annotations

import argparse
import json
import struct
from pathlib import Path


MENU_FILES = (
    "menu_PAL_01.tm2",
    "menu_PAL_02.tm2",
    "menu_PAL_03.tm2",
    "menu_PAL_04.tm2",
    "scei.tm2",
)


def menu_files(folder: Path) -> dict[str, bytes]:
    if not folder.is_dir():
        raise ValueError(f"menu folder not found: {folder}")
    actual = {path.name for path in folder.iterdir()}
    if actual != set(MENU_FILES):
        missing = sorted(set(MENU_FILES) - actual)
        extra = sorted(actual - set(MENU_FILES))
        raise ValueError(f"wrong files in {folder}: missing={missing}, extra={extra}")
    return {name: (folder / name).read_bytes() for name in MENU_FILES}


def tm2_layout(data: bytes, path: Path) -> tuple[int, int, int, int, int]:
    if (len(data) < 64 or data[:4] != b"TIM2" or
            struct.unpack_from("<H", data, 6)[0] != 1 or
            struct.unpack_from("<I", data, 16)[0] + 16 != len(data)):
        raise ValueError(f"invalid single-picture TIM2: {path}")
    width, height = struct.unpack_from("<HH", data, 36)
    return len(data), width, height, data[34], data[35]


def archive_names(batch: Path) -> list[str]:
    manifest = json.loads((batch / "manifest.json").read_text(encoding="utf-8"))
    names = manifest.get("archives")
    if manifest.get("format") != "ico-pal-inner-df-batch-v1" or not isinstance(names, list):
        raise ValueError(f"not an unpacked DF batch: {batch}")
    if (len(set(names)) != len(names) or
            any(not isinstance(name, str) or Path(name).name != name or
                not name.upper().endswith(".DF") for name in names)):
        raise ValueError("invalid archive names in batch manifest")
    for name in names:
        if not (batch / name).is_dir():
            raise ValueError(f"archive folder missing: {batch / name}")
    return names


def prepare(source: Path, batch: Path, language: str = "EG") -> tuple[list[tuple[Path, bytes]], int]:
    if language not in ("EG", "FR", "GR", "IT", "SP"):
        raise ValueError(f"unsupported menu language: {language}")
    menu_path = Path("files") / "text" / f"menu_PAL_{language}"
    originals = menu_files(source)
    source_layouts = {
        name: tm2_layout(data, source / name) for name, data in originals.items()
    }
    changes: list[tuple[Path, bytes]] = []
    variants: dict[str, set[bytes]] = {name: set() for name in MENU_FILES}
    count = 0
    for archive in archive_names(batch):
        target_dir = batch / archive / menu_path
        if not target_dir.exists():
            continue
        count += 1
        current = menu_files(target_dir)
        for name in MENU_FILES:
            target = target_dir / name
            data = current[name]
            if tm2_layout(data, target) != source_layouts[name]:
                raise ValueError(f"TIM2 size or format differs: {target}")
            if data != originals[name]:
                variants[name].add(data)
                changes.append((target, originals[name]))
    if count != 62:
        raise ValueError(f"expected 62 stage menu folders; found {count}")
    for name, values in variants.items():
        if len(values) > 1:
            raise ValueError(f"different edits already exist in stage copies of {name}")
    return changes, count


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("check", "copy"))
    parser.add_argument("source", type=Path, help="edited menu folder for the selected language")
    parser.add_argument("batch", type=Path, help="unpacked DF batch folder")
    parser.add_argument("--language", type=str.upper, choices=("EG", "FR", "GR", "IT", "SP"), default="EG", help="menu language to replace (default: EG)")
    args = parser.parse_args()
    try:
        changes, count = prepare(args.source, args.batch, args.language)
        print(f"Stage folders: {count}; TIM2 files to copy: {len(changes)}")
        if args.action == "copy":
            for target, data in changes:
                target.write_bytes(data)
            print(f"Copied {len(changes)} files")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f"Error: {exc}\n")


if __name__ == "__main__":
    main()
