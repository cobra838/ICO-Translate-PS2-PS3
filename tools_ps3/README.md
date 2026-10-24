# ICO PS3 CTXR

```cmd
python tools_ps3\ico_ctxr.py unpack "work\data_eg01_000.ctxr" "work\data_eg01_000.dds"
python tools_ps3\ico_ctxr.py pack "work\data_eg01_000.dds" "work\data_eg01_000_new.ctxr"
python tools_ps3\ico_ctxr.py unpack-dir "work\ctxr" "work\dds"
python tools_ps3\ico_ctxr.py unpack-all "work\ctxr" "work\dds_all"
python tools_ps3\ico_ctxr.py pack-dir "work\dds" "work\ctxr_packed"
```

PNG previews:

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
- RGB is divided by 255. For A8 textures, alpha is divided by 128 and values above 1 are preserved. D8 RGB textures are opaque and use the standard DDS OPAQUE alpha mode.
- Save edited DDS as RGBA16_FLOAT or RGBA32_FLOAT, preserving its straight or opaque alpha mode. Keep the mipmaps you want to include; packing uses the levels present in the DDS.
- No gamma conversion or automatic mipmap generation. Packing rounds edited channel values to CTXR bytes.
- Supports swizzled A8R8G8B8 (`0x85`), swizzled D8R8G8B8 (`0x9E`), and single-level linear D8R8G8B8 (`0xBE`), including 1920x1080 and 1280x720 splashscreens. Other layouts produce an error.
- When packing, DDS OPAQUE alpha mode selects D8 RGB: power-of-two dimensions use `0x9E`, other dimensions use `0xBE`. Straight/unknown alpha selects `0x85`.
- `pack` / `pack-dir --ctxr-format 85|9e|be`: explicitly select the CTXR format, for example if an editor removes the DDS OPAQUE flag or a linear RGB texture uses power-of-two dimensions.

## Subtitles from TXT

```cmd
python tools_ps3\ico_subtitles.py "work_ps3\text_rus.txt" "work_ps3\text_rus_dds" --overwrite
python tools_ps3\ico_subtitles.py "work_ps3\text_rus.txt" "work_ps3\text_rus_png" --png --overwrite
```

- Uses text rendering from `tools/ico_subtitles.py`.
- `[000.png]` and `[000.dds]` both produce `000.dds` by default, or `000.png` with `--png`.
- `canvas_width` and `canvas_height` are the complete texture dimensions; both must be powers of two. No splitting or automatic font scaling.
- DDS includes a full mipmap chain generated with BOX filtering.  
`--mipmaps N` sets the number of levels including the base.  
`--mipmaps 1` keeps only the base.

- `--png`: base-level preview.
- `--overwrite`: replace outputs.
- `--force`: allow text clipping.
- `--font`
- `--font-size`: override TXT settings.
- `--list-fonts`: list installed fonts.
- Other TXT settings work as in the PS2 subtitle generator.
