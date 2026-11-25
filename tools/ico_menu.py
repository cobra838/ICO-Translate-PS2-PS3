"""Generate a menu PNG from UTF-8 text on a new transparent canvas.

Global settings before the first [block]:
texture (required): Output name, e.g. menu_PAL_01.tm2 or menu_PAL_01.png. Only a name; no source image or TM2 is opened.
canvas_width (512), canvas_height (256): Output dimensions in pixels.
color_mode (indexed): indexed uses a palette; rgba saves pixels without a palette.
colors (16): Palette size, 16 or 256; ignored when color_mode = rgba.
alpha (128): Output PNG alpha for fully opaque pixels, integer 0..255. 128 keeps PS2 alpha; 255 uses ordinary PNG alpha. Applies to the whole sheet, including shapes, outline and glow. Color AA still specifies opacity 0..255.
--alpha N: Override alpha from TXT for this run; integer 0..255.

Each [block] requires rect = X, Y, W, H.
Text blocks use text = followed by their text.
Rectangle blocks use shape = rectangle and color = #RRGGBBAA, without text =.
Rectangles fill every pixel of rect, replacing RGBA even where alpha is zero.
Polyline blocks use shape = polyline, points = X,Y; X,Y; ... and stroke_width = 1.
Points are relative to rect; fractional coordinates and widths are supported.
Polylines use color and antialiasing; they do not close automatically.
Shapes may use repeat = N and repeat_step = DX, DY (integer pixels).
N includes the first copy; all copies must fit the canvas.
Font, alignment, margins, outline and glow do not affect shapes.
Shape colors are reserved in the palette after PS2 alpha normalization.
Text continues up to the next [block]; settings after text = are literal text.
A comment may follow a [block] header. Blank lines at text edges are ignored.
Before text =, blank lines and whole-line # or ; comments are ignored.

Style settings may be global or per block; a block overrides only its own keys:
font (Arial): System name or font file path relative to the TXT.
font_size (15): Pixel size, including fractions such as 13.5.
font_scale_x (100): Horizontal scale in percent.
bold, italic (false): Request the face or synthesize the missing style.
color (#FFFFFFFF): Text or rectangle fill RGBA, in #RRGGBBAA format.
align (center): left/center/right within rect.
vertical_align (center): top/center/bottom within rect.
margin_x, margin_y (0): Signed placement; with center, positive shifts right/down; with left/right/top/bottom, an inset from that edge.
line_spacing (2): Nonnegative gap between outlined line boxes.
letter_spacing (0): Extra spacing before horizontal scaling; may be negative.
outline_width (1), outline_color (#000000FF): Outline radius/color.
glow_radius (2), glow_color (#000000C0): Gaussian halo radius/color. Glow does not affect alignment or fit; it is clipped to rect.
wrap (false): Wrap at spaces within rect; explicit newlines are preserved.
overflow (error): error or shrink; --force permits clipping to rect.
min_font_size (1): Minimum size for shrink, including fractions.
debug_bounds (false): Draw a red 1-pixel border on rect's outermost valid pixels, inside rect; it overwrites those pixels and is included in the final palette.

Blocks are drawn in TXT order: rectangles replace pixels; text and polylines alpha-composite.
Each block is clipped to its rect. No original textures or game tables are loaded.
--export-txt OUTPUT writes scaled settings without rendering;
--canvas-width/--canvas-height use the input canvas as reference.
--auto-scale "rect, points, repeat_step, font_size, min_font_size, margin_x, margin_y, letter_spacing, line_spacing, outline_width, glow_radius, stroke_width"
X/Y coordinates and spacing scale per axis. Fonts, effects and strokes use the smaller ratio. Integer values and rect edges are rounded.
--overwrite permits replacing the output TXT, never the source.
"""

from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass, fields, replace
import math
from pathlib import Path
import re
import sys

from ico_subtitles import (
    Settings, Image, ImageDraw, ImageFont, aligned, output_name, resolve_font,
    rgba, rgba_png, text_layer, scale_parameters, scale_style, SCALE_STYLE_KEYS, add_export_arguments, rewrite_txt,
)

STYLE_KEYS = {field.name for field in fields(Settings)} - {
    "canvas_width", "canvas_height", "background", "alpha", "color_mode",
}
SHEET_KEYS = {"texture", "canvas_width", "canvas_height", "colors", "alpha", "color_mode"}


@dataclass
class Block:
    name: str
    rect: tuple[int, int, int, int]
    settings: Settings
    text: str
    shape: str | None = None
    points: tuple[tuple[float, float], ...] = ()
    stroke_width: float = 1.0
    repeat: int = 1
    repeat_step: tuple[int, int] = (0, 0)


@dataclass
class Menu:
    filename: str
    width: int
    height: int
    colors: int | None
    blocks: list[Block]
    alpha: int = 128
    color_mode: str = "indexed"


def value_for(key: str, value: str, settings: Settings):
    if len(value) >= 2 and value[0] in "\"'" and value[-1] == value[0]:
        value = value[1:-1]
    kind = type(getattr(settings, key))
    if kind is bool:
        if value.lower() not in ("true", "false"):
            raise ValueError(f"{key} expects true or false")
        return value.lower() == "true"
    return kind(value)


def validate_style(s: Settings) -> None:
    for key in ("font_size", "min_font_size", "font_scale_x", "letter_spacing", "glow_radius"):
        if not math.isfinite(getattr(s, key)):
            raise ValueError(f"{key} must be finite")
    if s.font_size < 1 or not 1 <= s.min_font_size <= s.font_size:
        raise ValueError("font_size must be >= 1 and min_font_size between 1 and font_size")
    if s.font_scale_x <= 0:
        raise ValueError("font_scale_x must be positive")
    if s.line_spacing < 0 or s.outline_width < 0 or s.glow_radius < 0:
        raise ValueError("line_spacing, outline_width and glow_radius must be nonnegative")
    for key, allowed in (
        ("align", ("left", "center", "right")),
        ("vertical_align", ("top", "center", "bottom")),
        ("overflow", ("error", "shrink")),
    ):
        if getattr(s, key) not in allowed:
            raise ValueError(f"{key} must be one of {', '.join(allowed)}")
    for key in ("color", "outline_color", "glow_color"):
        rgba(getattr(s, key))
    if not s.font.strip():
        raise ValueError("font must not be empty")


def read_text(path: Path, *, contents: str | None = None, canvas_size=None, scale_keys: str | None = None, updates: list | None = None) -> Menu:
    defaults = Settings(font_size=15.0, margin_x=0, margin_y=0)
    sheet = {"texture": "", "canvas_width": 512, "canvas_height": 256, "colors": 16, "alpha": 128, "color_mode": "indexed"}
    assigned = set()
    names = set()
    raw_blocks = []
    current = None
    in_text = False
    contents = path.read_text(encoding="utf-8-sig") if contents is None else contents
    for number, line in enumerate(contents.splitlines(), 1):
        header = re.fullmatch(r"\[([^\]\r\n]+)\].*", line.strip())
        if header:
            name = header[1].strip()
            if not name or name.casefold() in names:
                raise ValueError(f"line {number}: empty or duplicate block name {name!r}")
            names.add(name.casefold())
            current = {"name": name, "settings": replace(defaults), "rect": None,
                       "assigned": set(), "lines": [], "has_text": False, "shape": None,
                       "points": (), "stroke_width": 1.0, "repeat": 1, "repeat_step": (0, 0)}
            raw_blocks.append(current)
            in_text = False
            continue
        if in_text:
            current["lines"].append(line)
            continue
        if not line.strip() or line.lstrip().startswith(("#", ";")):
            continue
        key, sep, value = line.partition("=")
        key, value = key.strip(), value.strip()
        try:
            if not sep:
                raise ValueError("expected key = value before text =")
            used = assigned if current is None else current["assigned"]
            if key in used:
                raise ValueError(f"repeated setting {key}")
            if key == "text" and current is not None:
                current["has_text"] = in_text = True
                if value:
                    current["lines"].append(value)
            elif key == "shape" and current is not None:
                if value not in ("rectangle", "polyline"):
                    raise ValueError("shape must be rectangle or polyline")
                current["shape"] = value
            elif key == "points" and current is not None:
                points = tuple(tuple(float(v.strip()) for v in pair.split(","))
                               for pair in value.split(";"))
                if len(points) < 2 or any(len(pair) != 2 for pair in points):
                    raise ValueError("points requires at least two X,Y pairs separated by semicolons")
                if any(not math.isfinite(v) for pair in points for v in pair):
                    raise ValueError("points must be finite")
                current["points"] = points
            elif key == "stroke_width" and current is not None:
                current["stroke_width"] = float(value)
                if not math.isfinite(current["stroke_width"]) or current["stroke_width"] <= 0:
                    raise ValueError("stroke_width must be finite and positive")
            elif key == "repeat" and current is not None:
                current["repeat"] = int(value)
                if current["repeat"] < 1:
                    raise ValueError("repeat must be positive")
            elif key == "repeat_step" and current is not None:
                step = tuple(int(v.strip()) for v in value.split(","))
                if len(step) != 2:
                    raise ValueError("repeat_step requires DX, DY")
                current["repeat_step"] = step
            elif key == "rect" and current is not None:
                parts = tuple(int(v.strip()) for v in value.split(","))
                if len(parts) != 4:
                    raise ValueError("rect requires X, Y, W, H")
                current["rect"] = parts
            elif key in STYLE_KEYS:
                settings = defaults if current is None else current["settings"]
                setattr(settings, key, value_for(key, value, settings))
            elif key in SHEET_KEYS and current is None:
                if key in ("texture", "color_mode", "colors"):
                    sheet[key] = value.strip("\"'")
                else:
                    sheet[key] = int(value)
            else:
                raise ValueError(f"unknown or misplaced setting {key!r}")
            used.add(key)
        except ValueError as exc:
            raise ValueError(f"line {number}: {exc}") from exc
    name = sheet["texture"]
    if not name or Path(name).suffix.lower() not in (".tm2", ".png"):
        raise ValueError("texture must be an output filename ending in .tm2 or .png")
    output_name(name)
    width, height = sheet["canvas_width"], sheet["canvas_height"]
    names, sx, sy = scale_parameters((width, height), canvas_size, scale_keys, {"rect", "points", "repeat_step", "stroke_width"})
    if canvas_size is not None:
        width, height = canvas_size
    if width < 1 or height < 1:
        raise ValueError("canvas_width and canvas_height must be positive")
    if sheet["color_mode"] not in ("indexed", "rgba"):
        raise ValueError("color_mode must be indexed or rgba")
    if sheet["color_mode"] == "indexed":
        sheet["colors"] = int(sheet["colors"])
        if sheet["colors"] not in (16, 256):
            raise ValueError("colors must be 16 or 256")
    else:
        sheet["colors"] = None
    if not 0 <= sheet["alpha"] <= 255:
        raise ValueError("alpha must be between 0 and 255")
    if not raw_blocks:
        raise ValueError("no [block] sections found")
    validate_style(defaults)
    if updates is not None:
        if not names:
            raise ValueError("--export-txt requires --canvas-width, --canvas-height and --auto-scale")
        scaled = scale_style(defaults, names, sx, sy)
        updates.append(dict(canvas_width=width, canvas_height=height, **{key: getattr(scaled, key) for key in sorted(names & SCALE_STYLE_KEYS)}))
    blocks = []
    for raw in raw_blocks:
        name = raw["name"]
        if raw["rect"] is None:
            raise ValueError(f"[{name}]: rect is required")
        if raw["shape"] and raw["has_text"]:
            raise ValueError(f"[{name}]: shape and text cannot be combined")
        if not raw["shape"] and not raw["has_text"]:
            raise ValueError(f"[{name}]: text or shape is required")
        if raw["shape"] == "polyline" and not raw["points"]:
            raise ValueError(f"[{name}]: polyline requires points")
        if raw["shape"] != "polyline" and raw["assigned"] & {"points", "stroke_width"}:
            raise ValueError(f"[{name}]: points and stroke_width require shape = polyline")
        if not raw["shape"] and raw["assigned"] & {"repeat", "repeat_step"}:
            raise ValueError(f"[{name}]: repeat and repeat_step require a shape")
        raw["settings"] = scale_style(raw["settings"], names, sx, sy)
        if "rect" in names:
            x, y, w, h = raw["rect"]
            # Scale edges together so adjacent rectangles stay adjacent after rounding.
            left, top = round(x * sx), round(y * sy)
            raw["rect"] = (left, top, round((x + w) * sx) - left, round((y + h) * sy) - top)
        if "points" in names:
            raw["points"] = tuple((x * sx, y * sy) for x, y in raw["points"])
        if "repeat_step" in names:
            dx, dy = raw["repeat_step"]
            raw["repeat_step"] = (round(dx * sx), round(dy * sy))
        if "stroke_width" in names:
            raw["stroke_width"] *= min(sx, sy)
        if raw["repeat"] > 1 and raw["repeat_step"] == (0, 0):
            raise ValueError(f"[{name}]: repeated shapes need a nonzero repeat_step")
        x, y, w, h = raw["rect"]
        dx, dy = raw["repeat_step"]
        last_x = x + (raw["repeat"] - 1) * dx
        last_y = y + (raw["repeat"] - 1) * dy
        if (min(x, last_x) < 0 or min(y, last_y) < 0 or w < 1 or h < 1
                or max(x, last_x) + w > width or max(y, last_y) + h > height):
            raise ValueError(f"[{name}]: rect and all copies must be inside the {width}x{height} canvas")
        try:
            if raw["shape"]:
                rgba(raw["settings"].color)
            else:
                validate_style(raw["settings"])
        except ValueError as exc:
            raise ValueError(f"[{name}]: {exc}") from exc
        if updates is not None:
            values = {key: getattr(raw["settings"], key) for key in names & SCALE_STYLE_KEYS & raw["assigned"]}
            for key in names & {"rect", "points", "repeat_step", "stroke_width"}:
                if key in raw["assigned"] or (key == "stroke_width" and raw["shape"] == "polyline"):
                    values[key] = raw[key]
            updates.append(values)
        lines = raw["lines"]
        while lines and not lines[0].strip():
            lines.pop(0)
        while lines and not lines[-1].strip():
            lines.pop()
        blocks.append(Block(name, raw["rect"], raw["settings"], "\n".join(lines),
                            raw["shape"], raw["points"], raw["stroke_width"],
                            raw["repeat"], raw["repeat_step"]))
    return Menu(Path(sheet["texture"]).with_suffix(".png").name,
                width, height, sheet["colors"], blocks, sheet["alpha"], sheet["color_mode"])


def render_block(block: Block, font_spec, force: bool) -> tuple[Image.Image, float]:
    s = block.settings
    _, _, w, h = block.rect
    tile = Image.new("RGBA", (w, h))
    size = s.font_size
    if block.shape == "rectangle":
        tile.paste(rgba(s.color), (0, 0, w, h))
    elif block.shape == "polyline":
        scale = 8
        mask = Image.new("L", (w * scale, h * scale))
        ImageDraw.Draw(mask).line(
            [(round(x * scale), round(y * scale)) for x, y in block.points],
            fill=255, width=max(1, round(block.stroke_width * scale)), joint="curve")
        mask = mask.resize((w, h), Image.Resampling.BOX)
        color = rgba(s.color)
        tile.paste(color, (0, 0, w, h))
        tile.putalpha(mask.point([round(a * color[3] / 255) for a in range(256)]))
    elif block.text:
        path, index, bold, italic = font_spec
        width = w if s.align == "center" else w - 2 * s.margin_x
        height = h if s.vertical_align == "center" else h - 2 * s.margin_y
        lower = s.min_font_size if s.overflow == "shrink" else s.font_size
        for step in range(math.ceil(s.font_size - lower) + 1):
            size = max(lower, s.font_size - step)
            font = ImageFont.truetype(str(path), size, index=index)
            layer, box, ink = text_layer(block.text, font, s, bold, italic, width)
            x = s.margin_x + aligned(width, box[2] - box[0], s.align) - box[0]
            y = s.margin_y + aligned(height, box[3] - box[1], s.vertical_align) - box[1]
            outside = {} if ink is None else {
                "left": max(0, -(x + ink[0])), "top": max(0, -(y + ink[1])),
                "right": max(0, x + ink[2] - w), "bottom": max(0, y + ink[3] - h),
            }
            if not any(outside.values()):
                break
        else:
            edges = ", ".join(f"{side}={n}px" for side, n in outside.items() if n)
            message = f"text/outline outside rect ({edges}) at font_size={size:g}"
            if not force:
                raise ValueError(message + "; adjust settings, use overflow=shrink or --force")
            print(f"Warning: [{block.name}]: {message}; clipped to rect", file=sys.stderr)
        tile.alpha_composite(layer, (x, y))
    if s.debug_bounds:
        ImageDraw.Draw(tile).rectangle((0, 0, w - 1, h - 1), outline=(255, 0, 0, 255))
    return tile, size


def indexed_png(image: Image.Image, count: int, fixed_colors=(), alpha_max: int = 128) -> Image.Image:
    def normalize_alpha(a):
        return (255 if a == 255 else a // 2 * 2) if alpha_max == 128 else a

    def normalize(im):
        pixels = bytearray(im.tobytes())
        pixels[3::4] = bytes(normalize_alpha(a) for a in pixels[3::4])
        for i in range(0, len(pixels), 4):
            if pixels[i + 3] == 0:
                pixels[i:i + 3] = b"\0\0\0"
        return Image.frombytes("RGBA", im.size, bytes(pixels))

    image = normalize(image)
    def pixels(im):
        raw = im.tobytes()
        return zip(raw[0::4], raw[1::4], raw[2::4], raw[3::4])

    colors = set(pixels(image))
    if len(colors | {(0, 0, 0, 0)}) > count:
        candidates = [(0, 0, 0, 0)]
        for r, g, b, a in fixed_colors:
            a = normalize_alpha(a)
            pixel = (r, g, b, a) if a else (0, 0, 0, 0)
            if pixel in colors and pixel not in candidates:
                candidates.append(pixel)
        if len(candidates) > count:
            raise ValueError("rectangle colors exceed the palette; use colors = 256")
        single_rgb = len({pixel[:3] for pixel in colors if pixel[3]}) == 1
        groups = {}
        available = count - len(candidates)
        if available:
            source = image
            if fixed_colors or single_rgb:
                reserved = set(candidates)
                remaining = b"".join(bytes(pixel) for pixel in pixels(image)
                                     if pixel not in reserved)
                source = Image.frombytes("RGBA", (len(remaining) // 4, 1), remaining)
            # For one RGB color, spend the palette on opacity rather than RGB octree bins.
            if single_rgb:
                reduced = source.getchannel("A").convert("RGB").quantize(
                    colors=available, method=Image.Quantize.MEDIANCUT,
                    dither=Image.Dither.NONE,
                )
            else:
                reduced = source.quantize(
                    colors=available, method=Image.Quantize.FASTOCTREE,
                    dither=Image.Dither.NONE,
                )
            for (index, pixel), frequency in Counter(
                    zip(reduced.tobytes(), pixels(source))).items():
                groups.setdefault(index, Counter())[pixel] = frequency
        for group in groups.values():
            opaque = [pixel for pixel in group if pixel[3] == 255]
            if opaque:
                candidate = max(opaque, key=group.get)
            else:
                rgb_counts = Counter()
                for pixel, frequency in group.items():
                    rgb_counts[pixel[:3]] += frequency * pixel[3]
                rgb = max(rgb_counts, key=rgb_counts.get)
                samples = [(pixel[3], frequency) for pixel, frequency in group.items()
                           if pixel[:3] == rgb]
                alpha = round(sum(a * n for a, n in samples) /
                              sum(n for _, n in samples))
                alpha = normalize_alpha(alpha)
                candidate = (*rgb, alpha) if alpha else (0, 0, 0, 0)
            if candidate not in candidates:
                candidates.append(candidate)

        by_rgb = {}
        for candidate in candidates:
            if candidate[3]:
                by_rgb.setdefault(candidate[:3], []).append(candidate)
        mapping = {}
        for pixel in colors:
            if not pixel[3] or not by_rgb:
                best = candidates[0]
            else:
                rgb = min(by_rgb, key=lambda rgb: sum(
                    (a - b) ** 2 for a, b in zip(pixel[:3], rgb)))
                best = min([candidates[0], *by_rgb[rgb]],
                           key=lambda candidate: abs(pixel[3] - candidate[3]))
            mapping[pixel] = bytes(best)
        image = Image.frombytes("RGBA", image.size,
                                b"".join(mapping[pixel] for pixel in pixels(image)))
        print(f"Palette: reduced rendered colors to fit {count} entries")
    palette = {(0, 0, 0, 0): 0}
    indices = bytearray()
    for pixel in pixels(image):
        if pixel not in palette:
            palette[pixel] = len(palette)
        indices.append(palette[pixel])
    entries = list(palette) + [(0, 0, 0, 0)] * (count - len(palette))
    result = Image.frombytes("P", image.size, bytes(indices))
    result.putpalette([c for entry in entries for c in entry[:3]])
    # Store final alpha bytes; the TIM2 packer copies them unchanged.
    result.info["transparency"] = bytes(
        (128 if entry[3] == 255 else entry[3] // 2) if alpha_max == 128
        else entry[3] * alpha_max // 255 for entry in entries)
    return result


def render_menu(menu: Menu, base: Path, force: bool = False) -> Image.Image:
    canvas = Image.new("RGBA", (menu.width, menu.height))
    fonts = {}
    fixed_colors = []
    for block in menu.blocks:
        s = block.settings
        key = (s.font, s.bold, s.italic)
        try:
            if not block.shape and key not in fonts:
                fonts[key] = resolve_font(s, base)
                print(f"Font: {fonts[key][0]} (face {fonts[key][1]})")
            tile, size = render_block(block, fonts.get(key), force)
        except (OSError, ValueError) as exc:
            raise ValueError(f"[{block.name}]: {exc}") from exc
        if block.shape:
            for copy in range(block.repeat):
                position = (block.rect[0] + copy * block.repeat_step[0],
                            block.rect[1] + copy * block.repeat_step[1])
                if block.shape == "rectangle":
                    canvas.paste(tile, position)
                else:
                    canvas.alpha_composite(tile, position)
            fixed_colors.append(rgba(s.color))
            print(f"[{block.name}]: rect={block.rect}, shape={block.shape}")
        else:
            canvas.alpha_composite(tile, block.rect[:2])
            print(f"[{block.name}]: rect={block.rect}, font_size={size:g}")
    if menu.color_mode == "rgba":
        return rgba_png(canvas, menu.alpha)
    return indexed_png(canvas, menu.colors, fixed_colors, menu.alpha)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("source", type=Path, help="UTF-8 menu TXT")
    parser.add_argument("output", nargs="?", type=Path, help="output folder (default: beside the TXT)")
    parser.add_argument("--alpha", type=int, metavar="0..255", help="override alpha from TXT")
    parser.add_argument("--overwrite", action="store_true", help="replace the output PNG")
    parser.add_argument("--force", action="store_true", help="allow text clipping to each rect")
    add_export_arguments(parser, {"rect", "points", "repeat_step", "stroke_width"})
    args = parser.parse_args()
    try:
        if args.export_txt:
            if args.output is not None or args.force or args.alpha is not None:
                raise ValueError("--export-txt accepts scaling options and --overwrite; omit rendering options")
        elif args.canvas_width is not None or args.canvas_height is not None or args.auto_scale is not None:
            raise ValueError("scaling command-line options require --export-txt")
        updates = [] if args.export_txt else None
        canvas_size = (args.canvas_width, args.canvas_height) if args.export_txt else None
        menu = read_text(args.source, canvas_size=canvas_size, scale_keys=args.auto_scale, updates=updates)
        if args.alpha is not None:
            if not 0 <= args.alpha <= 255:
                raise ValueError("alpha must be between 0 and 255")
            menu.alpha = args.alpha
        if args.export_txt:
            rewrite_txt(args.source, args.export_txt, updates, menu=True, overwrite=args.overwrite)
            return
        folder = args.output or args.source.parent
        target = folder / menu.filename
        if target.exists() and (not args.overwrite or not target.is_file()):
            raise ValueError(f"output already exists: {target}; use --overwrite")
        image = render_menu(menu, args.source.parent, args.force)
        folder.mkdir(parents=True, exist_ok=True)
        with target.open("wb" if args.overwrite else "xb") as stream:
            image.save(stream, format="PNG", **({"bits": 4 if menu.colors == 16 else 8} if image.mode == "P" else {}))
        mode = "RGBA" if menu.color_mode == "rgba" else f"{menu.colors} colors"
        print(f"Created {target} ({menu.width}x{menu.height}, {mode})")
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Error: {exc}\n")


if __name__ == "__main__":
    main()
