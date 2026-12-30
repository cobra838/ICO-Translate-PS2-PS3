# ICO PS3 tools

Run commands from the repository root.

## ico_ctxr.py

Convert CTXR ↔ DDS while preserving alpha and all mipmap levels.

```cmd
python tools_ps3\ico_ctxr.py unpack "image.ctxr" "image.dds"
python tools_ps3\ico_ctxr.py pack "image.dds" "image_new.ctxr"
```

- `unpack-dir` extracts files from a folder.
- `pack-dir` packs files from a folder.
- `unpack-all` extracts files including subfolders and preserves paths.
- `--png` exports a base-level PNG preview instead of DDS when unpacking.
- `--overwrite` replaces outputs.
- `--texture-lod` enables TEXTURE_LOD when packing if the DDS has no saved marker.
- `--ctxr-format 85|9e|be` selects ARGB, opaque RGB or opaque linear RGB when packing.

## ico_menu.py

Generate menu and subtitle DDS files from TXT.

```cmd
python tools_ps3\ico_menu.py "work_ps3\text_rus.txt" "work_build_ps3\text_rus_png" --overwrite --png
```

- `--png` outputs PNG instead of DDS.
- `--mipmaps N` sets the DDS level count, including the base (default: full chain).
- `--alpha N` sets alpha 0–255.
- `--overwrite` replaces outputs.
- `--force` allows text clipping.
- `--export-txt FILE` saves a rescaled TXT instead of rendering.
- `--canvas-width W` sets the target width for TXT export.
- `--canvas-height H` sets the target height for TXT export.
- `--auto-scale "PARAMETERS"` selects comma-separated parameters to rescale, together with the target width and height.

Convert the generated DDS to CTXR with `ico_ctxr.py pack`.

## PS3 subtitles

The texture is 1024×128, but the game displays the top 1024×96.

With `vertical_align = center`, set `margin_y = -16` to center the text in this area.
