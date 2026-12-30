from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
WORK_PREFIX = "work_build_"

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
    command = [sys.executable, "-B", str(ROOT / "tools_ps2" / name),
               *(str(arg) for arg in arguments)]
    print("\n> " + subprocess.list2cmdline(command), flush=True)
    subprocess.run(command, check=True)


def copy_existing(source: Path, destination: Path) -> None:
    if not destination.is_file():
        raise FileNotFoundError(f"Original file not found: {destination}")
    shutil.copy2(source, destination)


def copy_subtitles(source: Path, first: Path, second: Path, language: str) -> None:
    counts = [0, 0, 0]
    for path in sorted(source.glob("*.tm2")):
        if path.stem in UNUSED:
            counts[2] += 1
            continue
        # Reject unknown names before adding files to a JIM folder.
        if not (second / path.name).is_file():
            raise ValueError(f"Unknown subtitle number: {path.name}")
        if path.stem in FIRST_ALLOWED:
            copy_existing(path, first / path.name)
            counts[0] += 1
        copy_existing(path, second / path.name)
        counts[1] += 1
    print(f"Subtitles copied: {language}01={counts[0]}, {language}02={counts[1]}; unused skipped={counts[2]}", flush=True)


def prepare_pngs(source: Path, output: Path, force: bool = False) -> Path:
    texts = sorted(path for path in source.iterdir()
                   if path.is_file() and path.suffix.lower() == ".txt")
    if not texts:
        return source
    generated = output.with_name(output.name + "_generated")
    for path in texts:
        run_tool("ico_menu.py", path, generated, *(["--force"] if force else []))
    output.mkdir(parents=True)
    for path in sorted(source.iterdir()):
        if path.is_file() and (path.suffix.lower() in (".png", ".json") or path.name.lower().endswith(".user.bin")):
            shutil.copy2(path, output / path.name)
        elif path.is_dir() and path.suffix.lower() == ".tm2":
            shutil.copytree(path, output / path.name)
    for path in sorted(generated.iterdir()):
        if path.is_file() and path.suffix.lower() == ".png":
            destination = output / path.name
            if destination.exists():
                print(f"Using TXT-generated PNG instead of {source / path.name}", flush=True)
            shutil.copy2(path, destination)
    return output


def build(args: argparse.Namespace, work: Path) -> Path:
    data = work / "data"
    all_df = work / "all_df"
    text = all_df / "OTHERS1.DF" / "files" / "text"
    menu_png = (prepare_pngs(args.menu, work / "menu_png", args.force)
                if args.menu is not None else None)
    common_png = {}
    if args.menu_common is not None:
        for folder in ("Font", "text"):
            source = args.menu_common / folder
            if source.is_dir():
                common_png[folder] = prepare_pngs(source, work / "common_png" / folder, args.force)

    run_tool("ico_archive_df.py", "unpack", args.data, data)
    run_tool("ico_nested_df.py", "unpack-dir", data / "files", all_df)
    for language in (f"{args.language}01", f"{args.language}02"):
        run_tool("ico_jim.py", "unpack", text / f"data_{language}.jim", work / language)

    png = work / "text_png"
    tm2 = work / "text_tm2"
    force = ["--force"] if args.force else []
    run_tool("ico_subtitles.py", args.text, png, *force)
    run_tool("ico_tm2.py", "pack-dir", png, tm2)
    copy_subtitles(tm2, work / f"{args.language}01" / "files", work / f"{args.language}02" / "files", args.language)

    if menu_png is not None:
        menu = work / "menu_tm2"
        run_tool("ico_tm2.py", "pack-dir", menu_png, menu)
        run_tool("ico_menu_sync.py", "copy", menu, all_df, "--language", args.language)

    for folder, source in common_png.items():
        packed = work / "common_tm2" / folder
        run_tool("ico_tm2.py", "pack-dir", source, packed)
        destination = all_df / "COMMON.DF" / "files" / folder
        for path in sorted(packed.glob("*.tm2")):
            copy_existing(path, destination / path.name)

    for language in (f"{args.language}01", f"{args.language}02"):
        jim = work / f"data_{language}.jim"
        run_tool("ico_jim.py", "pack", work / language, jim)
        copy_existing(jim, text / jim.name)
        copy_existing(jim, data / "files" / jim.name)

    packed_df = work / "all_df_packed"
    run_tool("ico_nested_df.py", "pack-dir", all_df, packed_df)
    for path in sorted(packed_df.glob("*.DF")):
        copy_existing(path, data / "files" / path.name)

    result = work / "data_new.df"
    run_tool("ico_archive_df.py", "pack", data, result)
    if not result.is_file() or result.stat().st_size == 0:
        raise ValueError("The archive packer did not produce a nonempty result")
    return result


def publish(source: Path, output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, output)


def remove_work(work: Path) -> None:
    resolved = work.resolve(strict=True)
    if (work.is_symlink() or resolved.parent != ROOT.resolve()
            or not resolved.name.startswith(WORK_PREFIX)):
        raise ValueError(f"Refusing to remove unexpected directory: {work}")
    shutil.rmtree(resolved)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True, help="original data.df")
    parser.add_argument("--text", type=Path, required=True, help="UTF-8 subtitle TXT")
    parser.add_argument("--language", type=str.upper, choices=("EG", "FR", "GR", "IT", "SP"), default="EG", help="language to replace: EG English (default), FR French, GR German, IT Italian, SP Spanish")
    parser.add_argument("--output", type=Path, default=ROOT / "data_new.df", help="result path; overwrites existing file (default: data_new.df beside this script)")
    parser.add_argument("--force", action="store_true", help="allow text clipping in subtitle and menu TXT generation")
    parser.add_argument("--menu", type=Path, help="menu folder with PNGs and/or menu TXTs; generated PNGs take precedence")
    parser.add_argument("--menu-common", type=Path, help="COMMON folder containing Font and/or text with PNGs and/or menu TXTs")
    args = parser.parse_args()
    work = None
    try:
        for key in ("data", "text", "output", "menu", "menu_common"):
            value = getattr(args, key)
            if value is not None:
                setattr(args, key, value.expanduser().resolve())
        for path in (args.data, args.text):
            if not path.is_file():
                raise FileNotFoundError(f"Input file not found: {path}")
        if args.output.is_dir():
            raise IsADirectoryError(f"Output must be a file: {args.output}")
        for path in (args.menu, args.menu_common):
            if path is not None and not path.is_dir():
                raise NotADirectoryError(f"PNG/TXT folder not found: {path}")
        if args.menu_common is not None:
            if not any((args.menu_common / folder).is_dir() for folder in ("Font", "text")):
                raise NotADirectoryError(f"COMMON folder must contain Font and/or text: {args.menu_common}")
        for name in ("ico_archive_df.py", "ico_nested_df.py", "ico_jim.py", "ico_subtitles.py", "ico_menu.py", "ico_tm2.py", "ico_menu_sync.py"):
            if not (ROOT / "tools_ps2" / name).is_file():
                raise FileNotFoundError(f"Tool not found: {ROOT / 'tools_ps2' / name}")
        gzip = ROOT / "tools_ps2" / "gzip-1.15" / "gzip.exe"
        if not gzip.is_file():
            raise FileNotFoundError(f"Bundled gzip not found: {gzip}")

        work = Path(tempfile.mkdtemp(prefix=WORK_PREFIX, dir=ROOT))
        print(f"Build directory: {work}", flush=True)
        result = build(args, work)
        publish(result, args.output)
        print(f"\nCreated: {args.output}", flush=True)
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
