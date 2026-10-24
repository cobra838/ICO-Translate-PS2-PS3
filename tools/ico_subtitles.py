"""Generate ICO subtitle PNGs from UTF-8 text.

Manifest: key=value settings before the first [filename.png] block.
Defaults are shown in parentheses. Dimensions and effects use canvas pixels;
changing the canvas size scales only parameters listed in auto_scale. Colors use #RRGGBBAA
(AA: 00 = transparent, FF = opaque). Booleans accept true or false.

canvas_width (512): Whole text canvas width before splitting; positive and even.
canvas_height (48): Whole text canvas height; positive and divisible by 3.
scale_width, scale_height (unset): Reference canvas size for auto_scale; both must be positive when scaling is enabled.
auto_scale (empty): Comma-separated parameter names to scale: font_size, min_font_size, margin_x, margin_y, letter_spacing, line_spacing, outline_width, glow_radius. Unlisted values are used unchanged. X spacing uses canvas_width/scale_width; Y spacing uses canvas_height/scale_height. Font sizes, outline and glow use the smaller ratio. Integer parameters are rounded to the nearest pixel. CLI --font-size overrides the resulting size.
debug_bounds (false): Paint the outermost valid canvas pixels opaque red (x=0, x=width-1, y=0, y=height-1). The game displays these pixels too: text may occupy them, and the border overwrites it. The clipping boundary is just OUTSIDE this 1-pixel border. No pixels are added and the image size stays unchanged. Included in the output PNG for out-game testing; does not affect text placement.

font (Arial): Installed font name or .ttf/.otf/.ttc path relative to the text file. A family name selects the closest bold/italic match, preferring ordinary styles over variants such as Narrow when bold/italic matches are equal. To request a variant, use its full installed name, e.g. font = Arial Narrow. An exact family + style name takes priority over the bold/italic preference. extra_style stores additional style words internally; it is not a manifest option. A font file path bypasses system font selection.
font_size (18): Font size in pixels, at least 1; fractional values such as 17.5 are supported.
font_scale_x (100): Horizontal text scale in percent; height and effects unchanged.
bold (false): Request a bold face; synthesize bold if the selected face lacks it.
italic (false): Request an italic face; synthesize slant if the face lacks it.

background (#00000000): Canvas background color.
color (#FFFFFFFF): Text fill color.
alpha (128): Output PNG alpha for fully opaque pixels, integer 0..255. 128 keeps PS2 alpha; 255 uses ordinary PNG alpha. Applies to the whole image, including background, outline and glow. Color AA still specifies opacity 0..255.

align (center): Horizontal alignment: left, center, right.
vertical_align (center): Align text with its outline: top, center, bottom. Glow does not affect placement.
margin_x (0): Signed horizontal placement in pixels. With center, shifts from the canvas center (positive right, negative left); with left/right, sets the inset from that edge.
margin_y (0): Signed vertical placement in pixels. With center, shifts from the canvas center (positive down, negative up); with top/bottom, sets the inset from that edge.
line_spacing (2): Gap between outlined line boxes, not baseline-to-baseline distance.
letter_spacing (0): Extra character spacing before font_scale_x; may be negative.

outline_width (1): Outline thickness; 0 disables the outline.
outline_color (#000000FF): Outline color.
glow_radius (2): Gaussian blur radius; 0 disables it. Glow does not affect placement or fit checks and may be clipped at canvas edges.
glow_color (#000000C0): Glow color and opacity; black produces a dark halo.

wrap (false): Wrap at spaces to fit the width; explicit line breaks are retained.
overflow (error): error rejects visible text/outline outside the canvas after placement; shrink reduces font_size until it fits or reaches min_font_size.
min_font_size (1): Smallest font size allowed by overflow=shrink; may be fractional. Shrink tries 1-pixel decrements and then this exact minimum.

Output PNG size: canvas_width/2 by canvas_height*8/3.
Text after [filename.png] on the same line is an ignored comment.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, fields, replace
import math
import os
from pathlib import Path
import re
import sys

try:
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
except ImportError as exc:
    raise SystemExit("Pillow is required: python -m pip install Pillow") from exc


@dataclass
class Settings:
    canvas_width: int = 512
    canvas_height: int = 48
    scale_width: int = 0
    scale_height: int = 0
    auto_scale: str = ""
    debug_bounds: bool = False
    font: str = "Arial"
    font_size: float = 18.0
    font_scale_x: float = 100.0
    bold: bool = False
    italic: bool = False
    alpha: int = 128
    background: str = "#00000000"
    color: str = "#FFFFFFFF"
    align: str = "center"
    vertical_align: str = "center"
    margin_x: int = 8
    margin_y: int = 2
    line_spacing: int = 2
    letter_spacing: float = 0.0
    outline_width: int = 1
    outline_color: str = "#000000FF"
    glow_radius: float = 2.0
    glow_color: str = "#000000C0"
    wrap: bool = False
    overflow: str = "error"
    min_font_size: float = 1.0



SCALE_STYLE_KEYS = {
    "font_size", "min_font_size", "margin_x", "margin_y", "letter_spacing",
    "line_spacing", "outline_width", "glow_radius",
}


def scale_parameters(settings: Settings, extra_keys=()) -> tuple[set[str], float, float]:
    if not settings.auto_scale.strip():
        return set(), 1.0, 1.0
    names = [name.strip() for name in settings.auto_scale.split(",")]
    unknown = set(names) - SCALE_STYLE_KEYS - set(extra_keys)
    if unknown:
        raise ValueError(f"unknown auto_scale parameter(s): {', '.join(repr(n) for n in sorted(unknown))}")
    if settings.scale_width <= 0 or settings.scale_height <= 0:
        raise ValueError("auto_scale requires positive scale_width and scale_height")
    if settings.canvas_width <= 0 or settings.canvas_height <= 0:
        raise ValueError("canvas dimensions must be positive")
    return set(names), settings.canvas_width / settings.scale_width, settings.canvas_height / settings.scale_height


def scale_style(settings: Settings, names: set[str], sx: float, sy: float) -> Settings:
    values = {}
    for key in names & SCALE_STYLE_KEYS:
        factor = sx if key in ("margin_x", "letter_spacing") else sy if key in ("margin_y", "line_spacing") else min(sx, sy)
        original = getattr(settings, key)
        value = original * factor
        if not math.isfinite(value):
            raise ValueError(f"{key} must be finite")
        values[key] = round(value) if isinstance(original, int) else value
    return replace(settings, **values)

def rgba(value: str) -> tuple[int, int, int, int]:
    if not re.fullmatch(r"#[0-9a-fA-F]{8}", value):
        raise ValueError(f"expected #RRGGBBAA, got {value!r}")
    return tuple(int(value[i:i + 2], 16) for i in (1, 3, 5, 7))


def validate(settings: Settings, *, split_canvas: bool = True) -> None:
    width, height = settings.canvas_width, settings.canvas_height
    if width < 1 or height < 1:
        raise ValueError("canvas dimensions must be positive")
    if split_canvas and (width < 2 or width % 2):
        raise ValueError("canvas_width must be a positive even integer")
    if split_canvas and (height < 3 or height % 3):
        raise ValueError("canvas_height must be a positive multiple of 3 "
                         "(for example 48, 96, 192, 384)")
    if not math.isfinite(settings.font_scale_x) or settings.font_scale_x <= 0:
        raise ValueError("font_scale_x must be a finite positive percentage")
    limits = {
        "alpha": (0, 255),
        "font_size": (1, max(width, height)), "min_font_size": (1, settings.font_size),
        "line_spacing": (0, height), "letter_spacing": (-width, width),
        "outline_width": (0, height), "glow_radius": (0, height),
    }
    for key, (low, high) in limits.items():
        value = getattr(settings, key)
        if not math.isfinite(value) or not low <= value <= high:
            raise ValueError(f"{key} must be between {low} and {high}")
    for key, choices in (
        ("align", ("left", "center", "right")),
        ("vertical_align", ("top", "center", "bottom")),
        ("overflow", ("error", "shrink")),
    ):
        if getattr(settings, key) not in choices:
            raise ValueError(f"{key} must be one of {', '.join(choices)}")
    for key in ("background", "color", "outline_color", "glow_color"):
        rgba(getattr(settings, key))
    if not settings.font:
        raise ValueError("font must not be empty")


def output_name(name: str) -> str:
    if (re.search(r'[<>:"/\\|?*\x00-\x1f]', name)
            or name.endswith((" ", "."))
            or name in (".png", "..png")
            or name.split(".")[0].upper() in {
                "CON", "PRN", "AUX", "NUL",
                *(f"COM{i}" for i in range(1, 10)),
                *(f"LPT{i}" for i in range(1, 10)),
            }):
        raise ValueError(f"invalid output filename: {name!r}")
    return name


def read_text(path: Path, *, extensions: tuple[str, ...] = ("png",),
              settings: Settings | None = None) -> tuple[Settings, list[tuple[str, str]]]:
    settings = Settings() if settings is None else settings
    suffixes = "|".join(re.escape(ext) for ext in extensions)
    known = {field.name for field in fields(Settings)}
    assigned: set[str] = set()
    names: set[str] = set()
    blocks: list[tuple[str, list[str]]] = []
    for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        header = re.fullmatch(r"\[([^\]\r\n]+\.(?:" + suffixes + r"))\].*", line.strip(), re.IGNORECASE)
        if header:
            name = output_name(header[1])
            if name.casefold() in names:
                raise ValueError(f"line {number}: duplicate filename {name}")
            names.add(name.casefold())
            blocks.append((name, []))
        elif blocks:
            blocks[-1][1].append(line)
        elif line.strip() and not line.lstrip().startswith(("#", ";")):
            key, separator, value = line.partition("=")
            key, value = key.strip(), value.strip()
            if not separator or key not in known:
                raise ValueError(f"line {number}: unknown setting {key!r}")
            if key in assigned:
                raise ValueError(f"line {number}: repeated setting {key}")
            if len(value) >= 2 and value[0] in "\"'" and value[-1] == value[0]:
                value = value[1:-1]
            kind = type(getattr(settings, key))
            try:
                if kind is bool:
                    if value.lower() not in ("true", "false"):
                        raise ValueError("expected true or false")
                    converted = value.lower() == "true"
                else:
                    converted = kind(value)
            except ValueError as exc:
                raise ValueError(f"line {number}: invalid {key}: {exc}") from exc
            setattr(settings, key, converted)
            assigned.add(key)
    if not blocks:
        raise ValueError(f"no filename blocks found; expected extensions: {', '.join(extensions)}")
    result = []
    for name, lines in blocks:
        while lines and not lines[-1].strip():
            lines.pop()
        result.append((name, "\n".join(lines)))
    names, sx, sy = scale_parameters(settings)
    return scale_style(settings, names, sx, sy), result


def installed_font_paths() -> list[Path]:
    paths: set[Path] = set()
    if os.name == "nt":
        import winreg
        system = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
        local = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "Microsoft/Windows/Fonts"
        roots = [system, local]
        for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
            try:
                with winreg.OpenKey(hive, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts") as key:
                    for index in range(winreg.QueryInfoKey(key)[1]):
                        _, value, _ = winreg.EnumValue(key, index)
                        if isinstance(value, str):
                            p = Path(os.path.expandvars(value))
                            paths.update([p] if p.is_absolute() else [root / p for root in roots])
            except OSError:
                continue
    else:
        roots = [Path("/usr/share/fonts"), Path("/usr/local/share/fonts"),
                 Path("/Library/Fonts"), Path("/System/Library/Fonts"),
                 Path.home() / ".fonts", Path.home() / ".local/share/fonts",
                 Path.home() / "Library/Fonts"]
    for root in roots:
        if root.is_dir():
            paths.update(p for p in root.rglob("*") if p.is_file())
    return sorted(p for p in paths
                  if p.suffix.lower() in (".ttf", ".otf", ".ttc") and p.is_file())


def system_fonts():
    for path in installed_font_paths():
        for index in range(64 if path.suffix.lower() == ".ttc" else 1):
            try:
                font = ImageFont.truetype(str(path), 16, index=index)
            except OSError:
                break
            family, style = font.getname()
            yield family, style, path, index


def style_flags(style: str) -> tuple[bool, bool]:
    style = style.casefold()
    return ("bold" in style or "black" in style or "heavy" in style, "italic" in style or "oblique" in style)


def resolve_font(settings: Settings, base: Path) -> tuple[Path, int, bool, bool]:
    value = settings.font
    if Path(value).suffix.lower() in (".ttf", ".otf", ".ttc"):
        path = Path(value).expanduser()
        path = path if path.is_absolute() else base / path
        if not path.is_file():
            raise ValueError(f"font file not found: {path}")
        font = ImageFont.truetype(str(path), settings.font_size)
        bold, italic = style_flags(font.getname()[1])
        return path, 0, settings.bold and not bold, settings.italic and not italic
    requested = " ".join(value.casefold().split())
    matches = []
    for family, style, path, index in system_fonts():
        family_key = " ".join(family.casefold().split())
        full_key = " ".join(f"{family} {style}".casefold().split())
        if requested not in (family_key, full_key):
            continue
        bold, italic = style_flags(style)
        # Some fonts expose "Narrow" as a style of the regular Arial family.
        # Prefer ordinary width unless that style was explicitly named.
        extra_style = re.sub(r"\b(regular|roman|normal|book|bold|italic|oblique)\b", "", style.casefold()).strip()
        score = 10 * (int(bold != settings.bold) + int(italic != settings.italic))
        score += bool(extra_style)
        if requested == full_key:
            score = -1
        matches.append((score, str(path), index, bold, italic))
    if not matches:
        raise ValueError(f"system font not found: {value!r}; use --list-fonts")
    _, path, index, bold, italic = min(matches)
    return Path(path), index, settings.bold and not bold, settings.italic and not italic


def letter_positions(text: str, font: ImageFont.FreeTypeFont, spacing: float):
    for i, char in enumerate(text):
        yield char, float(font.getlength(text[:i + 1]) - font.getlength(char)) + i * spacing


def glyph_mask(text: str, font: ImageFont.FreeTypeFont, settings: Settings, synthetic_bold: bool, synthetic_italic: bool) -> Image.Image:
    if not text:
        return Image.new("L", (1, max(1, math.ceil(font.size))))
    stroke = max(1, round(font.size / 24)) if synthetic_bold else 0
    pieces = (list(letter_positions(text, font, settings.letter_spacing))
              if settings.letter_spacing else [(text, 0)])
    bounds = [tuple(font.getbbox(part, anchor="ls", stroke_width=stroke))
              for part, _ in pieces]
    left = math.floor(min(box[0] + x for box, (_, x) in zip(bounds, pieces)))
    right = math.ceil(max(box[2] + x for box, (_, x) in zip(bounds, pieces)))
    top, bottom = min(b[1] for b in bounds), max(b[3] for b in bounds)
    image = Image.new("L", (max(1, right - left + 4), max(1, bottom - top + 4)))
    draw = ImageDraw.Draw(image)
    for part, x in pieces:
        draw.text((2 - left + x, 2 - top), part, font=font, anchor="ls",
                  fill=255, stroke_width=stroke, stroke_fill=255)
    if synthetic_italic:
        shear = 0.22
        extra = math.ceil(image.height * shear)
        image = image.transform(
            (image.width + extra, image.height), Image.Transform.AFFINE,
            (1, shear, -shear * (image.height - 1), 0, 1, 0),
            resample=Image.Resampling.BICUBIC,
        )
    box = image.getbbox()
    image = image.crop(box) if box else Image.new("L", (1, max(1, math.ceil(font.size))))
    if settings.font_scale_x != 100:
        scaled_width = max(1, round(image.width * settings.font_scale_x / 100))
        image = image.resize((scaled_width, image.height), Image.Resampling.LANCZOS)
    return image


def wrapped_lines(text: str, font: ImageFont.FreeTypeFont, settings: Settings, bold: bool, italic: bool, width: int) -> list[str]:
    lines = []
    for line in text.split("\n"):
        if not settings.wrap or not line.strip():
            lines.append(line)
            continue
        current = ""
        for word in line.split():
            candidate = f"{current} {word}" if current else word
            mask = glyph_mask(candidate, font, settings, bold, italic)
            if current and mask.width + 2 * settings.outline_width > width:
                lines.append(current)
                current = word
            else:
                current = candidate
        lines.append(current)
    return lines


def aligned(space: int, size: int, alignment: str) -> int:
    if alignment in ("left", "top"):
        return 0
    return (space - size) // 2 if alignment == "center" else space - size


def text_layer(text: str, font: ImageFont.FreeTypeFont, settings: Settings, bold: bool, italic: bool, width: int) -> tuple[Image.Image, tuple[int, int, int, int], tuple[int, int, int, int] | None]:
    """Return the effect layer, placement box, and visible text/outline bounds."""
    lines = wrapped_lines(text, font, settings, bold, italic, width)
    radius = settings.outline_width
    masks = []
    for line in lines:
        glyph = glyph_mask(line, font, settings, bold, italic)
        body = Image.new("L", (glyph.width + 2 * radius, glyph.height + 2 * radius))
        body.paste(glyph, (radius, radius))
        outline = body.filter(ImageFilter.MaxFilter(2 * radius + 1)) if radius else body
        masks.append((body, outline))
    pad = math.ceil(settings.glow_radius * 4) + 2
    body_width = max(m.width for m, _ in masks)
    body_height = sum(m.height for m, _ in masks) + settings.line_spacing * (len(masks) - 1)
    size = (body_width + 2 * pad, body_height + 2 * pad)
    fill_mask, edge_mask = Image.new("L", size), Image.new("L", size)
    y = pad
    for fill, edge in masks:
        x = pad + aligned(body_width, fill.width, settings.align)
        fill_mask.paste(fill, (x, y))
        edge_mask.paste(edge, (x, y))
        y += fill.height + settings.line_spacing
    result = Image.new("RGBA", size)
    layers = []
    if settings.glow_radius:
        layers.append((edge_mask.filter(ImageFilter.GaussianBlur(settings.glow_radius)), rgba(settings.glow_color), False))
    if radius:
        layers.append((edge_mask, rgba(settings.outline_color), True))
    layers.append((fill_mask, rgba(settings.color), True))
    ink_boxes = []
    for mask, color, is_text in layers:
        layer = Image.new("RGBA", size, color)
        alpha = mask.point([round(a * color[3] / 255) for a in range(256)])
        layer.putalpha(alpha)
        if is_text:
            box = alpha.getbbox()
            if box:
                ink_boxes.append(box)
        result = Image.alpha_composite(result, layer)
    ink_box = (min(b[0] for b in ink_boxes), min(b[1] for b in ink_boxes),
               max(b[2] for b in ink_boxes), max(b[3] for b in ink_boxes)) if ink_boxes else None
    return result, (pad, pad, pad + body_width, pad + body_height), ink_box


def indexed_png(image: Image.Image, alpha_max: int = 128) -> Image.Image:
    """Use a full 256-entry palette with the selected output alpha range."""
    if alpha_max == 128:
        alpha = image.getchannel("A")
        alpha = alpha.point([255 if a == 255 else a // 2 * 2 for a in range(256)])
        image.putalpha(alpha)
    if image.getcolors(256) is None:
        image = image.quantize(colors=255, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE).convert("RGBA")
    colors = {(0, 0, 0, 0): 0}
    indices = bytearray()
    pixels = image.tobytes()
    for red, green, blue, alpha in zip(pixels[0::4], pixels[1::4], pixels[2::4], pixels[3::4]):
        if alpha_max == 128:
            alpha = 255 if alpha == 255 else alpha // 2 * 2
        color = (red, green, blue, alpha) if alpha else (0, 0, 0, 0)
        if color not in colors:
            colors[color] = len(colors)
        indices.append(colors[color])
    palette = list(colors)
    palette.extend([(0, 0, 0, 0)] * (256 - len(palette)))
    result = Image.frombytes("P", image.size, bytes(indices))
    result.putpalette([channel for color in palette for channel in color[:3]])
    # Store final alpha bytes; the TIM2 packer copies them unchanged.
    result.info["transparency"] = bytes(
        (128 if color[3] == 255 else color[3] // 2) if alpha_max == 128 else color[3] * alpha_max // 255 for color in palette)
    return result


def render_canvas(text: str, settings: Settings, font_spec, *, force: bool = False, filename: str | None = None) -> tuple[Image.Image, float]:
    path, index, bold, italic = font_spec
    canvas_width, canvas_height = settings.canvas_width, settings.canvas_height
    width = canvas_width if settings.align == "center" else canvas_width - 2 * settings.margin_x
    height = canvas_height if settings.vertical_align == "center" else canvas_height - 2 * settings.margin_y
    lower = settings.min_font_size if settings.overflow == "shrink" else settings.font_size
    for step in range(math.ceil(settings.font_size - lower) + 1):
        size = max(lower, settings.font_size - step)
        font = ImageFont.truetype(str(path), size, index=index)
        layer, text_box, ink_box = text_layer(text, font, settings, bold, italic, width)
        text_width, text_height = text_box[2] - text_box[0], text_box[3] - text_box[1]
        x = settings.margin_x + aligned(width, text_width, settings.align) - text_box[0]
        y = settings.margin_y + aligned(height, text_height, settings.vertical_align) - text_box[1]
        outside = {} if ink_box is None else {
            "left": max(0, -(x + ink_box[0])),
            "top": max(0, -(y + ink_box[1])),
            "right": max(0, x + ink_box[2] - canvas_width),
            "bottom": max(0, y + ink_box[3] - canvas_height),
        }
        if not any(outside.values()):
            break
    else:
        clipped = ", ".join(f"{side}={pixels}px" for side, pixels in outside.items() if pixels)
        message = f"text with outline extends outside the canvas ({clipped}) at font_size={size:g}"
        if not force:
            raise ValueError(message + "; increase canvas_width/canvas_height, reduce font_size/outline_width/line_spacing/margins, use overflow=shrink or --force to allow clipping")
        prefix = f"{filename}: " if filename else ""
        print(f"Warning: {prefix}{message}; --force allows overflow; anything outside the canvas will be clipped", file=sys.stderr)
    canvas = Image.new("RGBA", (canvas_width, canvas_height), rgba(settings.background))
    canvas.alpha_composite(layer, (x, y))
    if settings.debug_bounds:
        ImageDraw.Draw(canvas).rectangle(
            (0, 0, canvas_width - 1, canvas_height - 1),
            outline=(255, 0, 0, 255), width=1)
    return canvas, size


def render(text: str, settings: Settings, font_spec, *, force: bool = False, filename: str | None = None) -> tuple[Image.Image, float]:
    canvas, size = render_canvas(text, settings, font_spec, force=force, filename=filename)
    canvas_width, canvas_height = canvas.size
    half_width = canvas_width // 2
    packed = Image.new("RGBA", (half_width, canvas_height * 8 // 3))
    packed.paste(canvas.crop((0, 0, half_width, canvas_height)), (0, 0))
    packed.paste(canvas.crop((half_width, 0, canvas_width, canvas_height)),
                 (0, canvas_height))
    return indexed_png(packed, settings.alpha), size


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", nargs="?", type=Path, default=Path("work/text.txt"))
    parser.add_argument("output", nargs="?", type=Path, help="output folder (default: <text filename>_png beside the text)")
    parser.add_argument("--font", help="override the font setting for this run")
    parser.add_argument("--font-size", type=float, help="override font_size for this run")
    parser.add_argument("--list-fonts", action="store_true", help="list installed font names")
    parser.add_argument("--overwrite", action="store_true", help="replace existing output PNGs")
    parser.add_argument("--force", action="store_true", help="allow overflowing text; anything outside the canvas is clipped")
    args = parser.parse_args()
    try:
        if args.list_fonts:
            for family, style, path, index in sorted(system_fonts()):
                print(f"{family} | {style} | {path} | face {index}")
            return
        settings, blocks = read_text(args.source)
        if args.font is not None:
            settings.font = args.font
        if args.font_size is not None:
            settings.font_size = args.font_size
        validate(settings)
        print(f"Canvas: {settings.canvas_width}x{settings.canvas_height}; PNG: {settings.canvas_width // 2}x{settings.canvas_height * 8 // 3}")
        output = args.output or args.source.with_name(args.source.stem + "_png")
        if output.exists() and not output.is_dir():
            raise ValueError(f"output is not a folder: {output}")
        for name, _ in blocks:
            target = output / name
            if target.exists() and (not args.overwrite or not target.is_file()):
                raise ValueError(f"output already exists: {target}; use --overwrite to replace PNGs")
        font_spec = resolve_font(settings, args.source.parent)
        print(f"Font: {font_spec[0]} (face {font_spec[1]})")
        if font_spec[2] or font_spec[3]:
            print(f"Synthetic style: bold={font_spec[2]}, italic={font_spec[3]}")
        results = []
        for name, text in blocks:
            try:
                image, size = render(text, settings, font_spec, force=args.force, filename=name)
            except (ValueError, OSError) as exc:
                raise ValueError(f"{name}: {exc}") from exc
            results.append((name, image, size))
        output.mkdir(parents=True, exist_ok=True)
        for name, image, size in results:
            with (output / name).open("wb" if args.overwrite else "xb") as stream:
                image.save(stream, format="PNG", bits=8)
            print(f"Created {output / name} (font_size={size:g})")
        print(f"Created {len(results)} PNGs")
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Error: {exc}\n")


if __name__ == "__main__":
    main()
