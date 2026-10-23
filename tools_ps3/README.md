# ICO PS3 CTXR

Requires NumPy: `python -m pip install numpy`.

```cmd
python tools_ps3\ico_ctxr.py unpack "work\data_eg01_000.ctxr" "work\data_eg01_000.dds"
python tools_ps3\ico_ctxr.py pack "work\data_eg01_000.dds" "work\data_eg01_000_new.ctxr"
python tools_ps3\ico_ctxr.py unpack-dir "work\ctxr" "work\dds"
python tools_ps3\ico_ctxr.py unpack-all "work\ctxr" "work\dds_all"
python tools_ps3\ico_ctxr.py pack-dir "work\dds" "work\ctxr_packed"
```

PNG previews (requires Pillow: `python -m pip install Pillow`):

```cmd
python tools_ps3\ico_ctxr.py unpack "work\data_eg01_000.ctxr" "work\data_eg01_000.png" --png
python tools_ps3\ico_ctxr.py unpack-dir "work\ctxr" "work\png" --png
python tools_ps3\ico_ctxr.py unpack-all "work\ctxr" "work\png_all" --png
```

- `--png`: unpack the base level as a PNG preview instead of DDS. Alpha 128 becomes 255; higher values are clipped. PNG is for viewing; packing still requires DDS Float.
- `--overwrite`: overwrite existing output files.
- `unpack-dir` and `pack-dir` process files directly inside the folder.
- `unpack-all` finds CTXR files recursively and preserves relative folder paths. Conversion errors are reported per file; remaining files are still processed.
- DDS format: **RGBA16_FLOAT**, with all mipmaps inside the same DDS.
- RGB is divided by 255; alpha is divided by 128. Alpha above 1 is preserved.
- Save edited DDS as RGBA16_FLOAT or RGBA32_FLOAT with straight alpha. Keep the mipmaps you want to include; packing uses the levels present in the DDS.
- No gamma conversion or automatic mipmap generation. Packing rounds edited channel values to CTXR bytes.
- Supports the swizzled A8R8G8B8 CTXR layout used by ICO PS3 subtitles and menus. Other layouts produce an error.
- No JSON or original CTXR is required for packing.

DDS header reference: [Microsoft DDS documentation](https://learn.microsoft.com/en-us/windows/win32/direct3ddds/dds-header).

## Subtitles from TXT

```cmd
python tools_ps3\ico_subtitles.py "work_ps3\text_rus.txt" "work_ps3\text_rus_dds" --overwrite
python tools_ps3\ico_subtitles.py "work_ps3\text_rus.txt" "work_ps3\text_rus_png" --png --overwrite
```

- Requires Pillow and NumPy. Uses text rendering from `tools/ico_subtitles.py`.
- `[000.png]` and `[000.dds]` both produce `000.dds` by default, or `000.png` with `--png`.
- `canvas_width` and `canvas_height` are the complete texture dimensions; both must be powers of two. No splitting or automatic font scaling.
- DDS includes a full mipmap chain generated with BOX filtering. `--mipmaps N` sets the number of levels including the base; `--mipmaps 1` keeps only the base.
- `--png`: base-level preview. `--overwrite`: replace outputs. `--force`: allow text clipping.
- `--font`, `--font-size`: override TXT settings. `--list-fonts`: list installed fonts.
- Other TXT settings work as in the PS2 subtitle generator: font, colors, effects, alignment, margins, spacing, wrapping and overflow.
