"""Build translated CTXR files and replace them in an extracted ICO PSARC folder."""
from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from tools_ps3 import ico_ctxr

ROOT = Path(__file__).resolve().parent
WORK_PREFIX = "work_build_ps3_"

MENU_FILES = (
    "menu_pal_01.ctxr",
    "menu_pal_02.ctxr",
    "menu_pal_03.ctxr",
    "menu_pal_04.ctxr",
    "s3d_alert_uk.ctxr",
    "scei.ctxr",
)

FIRST_ALLOWED = frozenset("""
000 001 002 004 005 006 007 008 010 011 012 013 019 025 026 027 034
035 036 037 038 043 088 093 096 097 098 099 100 104 105 106 109 110 111
""".split())

UNUSED = frozenset("""
003 014 015 017 018 022 023 024 028 030 033 039 040 041 042 044 051
073 075 078 080 082 084 085 087 089 090 092 094 095 101 102 103 107
108 113 114 115
""".split())


def run_tool(name: str, *arguments: str | Path) -> None:
    command = [sys.executable, "-B", str(ROOT / "tools_ps3" / name),
               *(str(arg) for arg in arguments)]
    print("\n> " + subprocess.list2cmdline(command), flush=True)
    subprocess.run(command, check=True)


def prepare_assets(source: Path, output: Path, force: bool) -> dict[str, Path]:
    assets = {}
    # A DDS takes precedence over its PNG preview; TXT takes precedence over both.
    for extension in (".png", ".dds"):
        seen = set()
        for path in sorted(source.iterdir()):
            if path.is_file() and path.suffix.lower() == extension:
                key = path.stem.lower()
                if key in seen:
                    raise ValueError(f"Duplicate texture name: {path}")
                seen.add(key)
                assets[key] = path
    texts = sorted(p for p in source.iterdir() if p.is_file() and p.suffix.lower() == ".txt")
    for path in texts:
        run_tool("ico_menu.py", path, output, *(["--force"] if force else []))
    if texts:
        for path in sorted(output.glob("*.dds")):
            key = path.stem.lower()
            if key in assets:
                print(f"Using TXT-generated DDS instead of {assets[key]}", flush=True)
            assets[key] = path
    if not assets:
        raise ValueError(f"No TXT, DDS or PNG files found: {source}")
    return assets


def pack_asset(source: Path, target: Path) -> bytes:
    original = ico_ctxr.decode_ctxr(target.read_bytes())
    if source.suffix.lower() == ".dds":
        images = ico_ctxr.decode_dds(source.read_bytes(), ctxr_format=original.ctxr_format)
        images.texture_lod = images.texture_lod or original.texture_lod
    else:
        from PIL import Image
        import numpy as np

        with Image.open(source) as png:
            current = png.convert("RGBA")
        opaque = original.ctxr_format in (0x9E, 0xBE)
        if opaque and current.getchannel("A").getextrema() != (255, 255):
            raise ValueError(f"Original CTXR is opaque; PNG must be opaque too: {source}")
        images = ico_ctxr.Texture(ctxr_format=original.ctxr_format, texture_lod=original.texture_lod)
        for width, height in ico_ctxr.dimensions(current.width, current.height, len(original),
                                                linear=original.ctxr_format == 0xBE):
            if current.size != (width, height):
                current = current.resize((width, height), Image.Resampling.BOX)
            rgba = np.array(current, dtype=np.uint8)
            if not opaque:
                alpha = rgba[:, :, 3].astype(np.uint16)
                rgba[:, :, 3] = ((alpha * 128 + 127) // 255).astype(np.uint8)
            images.append(rgba)
    return ico_ctxr.encode_ctxr(images)


def stage_asset(source: Path, target: Path, data: Path, work: Path,
                changes: dict[Path, Path]) -> None:
    if not target.is_file():
        raise FileNotFoundError(f"Original file not found: {target}")
    target = target.resolve()
    if not target.is_relative_to(data):
        raise ValueError(f"Target is outside the game folder: {target}")
    if target in changes:
        raise ValueError(f"Duplicate replacement: {target}")
    staged = work / "replacement" / target.relative_to(data)
    content = pack_asset(source, target)
    staged.parent.mkdir(parents=True, exist_ok=True)
    staged.write_bytes(content)
    changes[target] = staged


def build(args: argparse.Namespace, work: Path) -> dict[Path, Path]:
    changes = {}
    language = "eg" if args.language == "US" else args.language.lower()
    dds = work / "text_dds"
    run_tool("ico_subtitles.py", args.text, dds, *(["--force"] if args.force else []))
    counts = [0, 0, 0]
    for path in sorted(dds.glob("*.dds")):
        number = path.stem
        if number in UNUSED:
            counts[2] += 1
            continue
        if len(number) != 3 or not number.isascii() or not number.isdigit():
            raise ValueError(f"Unknown subtitle number: {number}")
        for part in (1, 2):
            if part == 1 and number not in FIRST_ALLOWED:
                continue
            target = args.data / "dfdatas" / "_ps3" / f"data_{language}{part:02}_{number}.ctxr"
            stage_asset(path, target, args.data, work, changes)
            counts[part - 1] += 1
    print(f"Subtitles prepared: {language}01={counts[0]}, {language}02={counts[1]}; unused skipped={counts[2]}", flush=True)

    if args.menu is not None:
        assets = prepare_assets(args.menu, work / "menu_dds", args.force)
        expected = set(MENU_FILES)
        if args.language in ("FR", "SP"):
            expected.add("menu_pal_03_us.ctxr")
        actual = {f"{name}.ctxr" for name in assets}
        if actual != expected:
            missing = sorted(expected - actual)
            extra = sorted(actual - expected)
            raise ValueError(f"wrong files in {args.menu}: missing={missing}, extra={extra}")
        folder = args.data / "bp_precache" / "text" / f"menu_pal_{args.language.lower()}" / "_ps3"
        for name, source in assets.items():
            stage_asset(source, folder / f"{name}.ctxr", args.data, work, changes)

    if args.menu_common is not None:
        for part in ("Font", "text"):
            source = args.menu_common / part
            if not source.is_dir():
                continue
            assets = prepare_assets(source, work / "common_dds" / part, args.force)
            folder = args.data / "bp_precache" / part / "_ps3"
            for name, path in assets.items():
                stage_asset(path, folder / f"{name}.ctxr", args.data, work, changes)

    if args.splash is not None:
        assets = prepare_assets(args.splash, work / "splash_dds", args.force)
        suffix = "" if args.language in ("EG", "US") else "_" + args.language.lower()
        folder = args.data / "bp_splashscreens" / "_ps3"
        for name, source in assets.items():
            if args.language in ("GR", "IT") and name in ("epilepsy_720", "epilepsy_1080"):
                print(f"Skipping {name}: no {args.language} epilepsy texture; English file is unchanged.", flush=True)
                continue
            stage_asset(source, folder / f"{name}{suffix}.ctxr", args.data, work, changes)
    return changes


def remove_work(work: Path) -> None:
    resolved = work.resolve(strict=True)
    if (work.is_symlink() or resolved.parent != ROOT.resolve()
            or not resolved.name.startswith(WORK_PREFIX)):
        raise ValueError(f"Refusing to remove unexpected directory: {work}")
    shutil.rmtree(resolved)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True, help="extracted ICO PSARC folder; selected CTXR files are overwritten in place")
    parser.add_argument("--text", type=Path, required=True, help="UTF-8 subtitle TXT")
    parser.add_argument("--language", type=str.upper, choices=("EG", "US", "FR", "GR", "IT", "SP"), default="EG", help="language to replace (default: EG); US uses US menus and EG subtitles")
    parser.add_argument("--menu", type=Path, help="menu folder with TXTs, DDS and/or PNGs; TXT > DDS > PNG")
    parser.add_argument("--menu-common", type=Path, help="common folder containing Font and/or text with TXTs, DDS and/or PNGs")
    parser.add_argument("--splash", type=Path, help="splashscreen TXTs, DDS and/or PNGs with unsuffixed names; language suffix is added automatically")
    parser.add_argument("--force", action="store_true", help="allow text clipping in subtitle and menu TXT generation")
    args = parser.parse_args()
    work = None
    try:
        for key in ("data", "text", "menu", "menu_common", "splash"):
            value = getattr(args, key)
            if value is not None:
                setattr(args, key, value.expanduser().resolve())
        if not args.data.is_dir() or not (args.data / "dfdatas" / "_ps3").is_dir():
            raise NotADirectoryError(f"Extracted ICO folder must contain dfdatas/_ps3: {args.data}")
        if not args.text.is_file():
            raise FileNotFoundError(f"Subtitle TXT not found: {args.text}")
        for path in (args.menu, args.menu_common, args.splash):
            if path is not None and not path.is_dir():
                raise NotADirectoryError(f"TXT/DDS/PNG folder not found: {path}")
        if args.menu_common is not None and not any((args.menu_common / part).is_dir() for part in ("Font", "text")):
            raise NotADirectoryError(f"Common folder must contain Font and/or text: {args.menu_common}")
        for name in ("ico_subtitles.py", "ico_menu.py", "ico_ctxr.py"):
            if not (ROOT / "tools_ps3" / name).is_file():
                raise FileNotFoundError(f"Tool not found: {ROOT / 'tools_ps3' / name}")
        work = Path(tempfile.mkdtemp(prefix=WORK_PREFIX, dir=ROOT))
        print(f"Build directory: {work}", flush=True)
        changes = build(args, work)
        # Generate and validate every replacement before changing the game files.
        for target, source in changes.items():
            shutil.copy2(source, target)
            print(f"Updated {target.relative_to(args.data)}", flush=True)
        print(f"\nUpdated {len(changes)} CTXR files in {args.data}", flush=True)
        remove_work(work)
        print("Temporary build files removed.")
        return 0
    except (OSError, ValueError, subprocess.CalledProcessError, KeyboardInterrupt) as error:
        message = "Interrupted" if isinstance(error, KeyboardInterrupt) else str(error)
        print(f"\nError: {message}", file=sys.stderr)
        if work is not None and work.exists():
            print(f"Intermediate files kept: {work}", file=sys.stderr)
        return 130 if isinstance(error, KeyboardInterrupt) else 1


if __name__ == "__main__":
    raise SystemExit(main())
