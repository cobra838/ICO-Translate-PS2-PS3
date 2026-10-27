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

## TEXTURE_LOD

- Unpack writes a private DDS marker only when the source CTXR has `TEXTURE_LOD=1`. Pack restores the flag automatically; without the marker it writes `0`.
- `pack` / `pack-dir --texture-lod`: force the flag to `1`, including when an editor removes the marker. For `pack-dir`, this applies to every input file.
- The marker occupies DDS `dwReserved1[0:3]` (file offset `0x20`): `ICOL`, version `1`, flags `1` (little-endian integers). Editors may discard it when saving.

```cmd
python tools_ps3\ico_ctxr.py pack "work\fog1.dds" "work\fog1.ctxr" --texture-lod
```

These 34 original textures have `TEXTURE_LOD=1`. Paths are relative to `PS3_GAME/USRDIR/ICO/ico`:

```text
bp_precache/object/sdf/enemy/anim/_ps3/fractal.ctxr
dfdatas/stg24a4d/object/sdf/st24a/texture/_ps3/fog1.ctxr
dfdatas/stg26b2/object/sdf/st26a/texture/_ps3/fog1.ctxr
dfdatas/stg4a2nd/object/sdf/st04b/texture/_ps3/solar_fractal.ctxr
dfdatas/stgend/object/sdf/home/_ps3/kuro.ctxr
dfdatas/stglog/object/sdf/st26a/texture/_ps3/fog1.ctxr
dfdatas/stgop2/object/sdf/st26a/texture/_ps3/fog1.ctxr
dfdatas/stgst00a/object/sdf/st00a/texture/_ps3/fractal_st00a.ctxr
dfdatas/stgst01b/object/sdf/st01b/texture/_ps3/st01b_fractal.ctxr
dfdatas/stgst02a/object/sdf/st02a/texture/_ps3/2a_fractal.ctxr
dfdatas/stgst02a/object/sdf/st02a/texture/_ps3/fog1.ctxr
dfdatas/stgst03t/object/sdf/st03t/texture/_ps3/fractal_3t.ctxr
dfdatas/stgst04a/object/sdf/st04b/texture/_ps3/solar_fractal.ctxr
dfdatas/stgst04b1/object/sdf/st04b/texture/_ps3/solar_fractal.ctxr
dfdatas/stgst04b2/object/sdf/st04b/texture/_ps3/solar_fractal.ctxr
dfdatas/stgst04l1/object/sdf/st04l/texture/_ps3/solar_fractal.ctxr
dfdatas/stgst04l2/object/sdf/st04l/texture/_ps3/solar_fractal.ctxr
dfdatas/stgst04l3/object/sdf/st04l/texture/_ps3/solar_fractal.ctxr
dfdatas/stgst05c/object/sdf/st04l/texture/_ps3/solar_fractal.ctxr
dfdatas/stgst05d/object/sdf/st04l/texture/_ps3/solar_fractal.ctxr
dfdatas/stgst05e/object/sdf/st04l/texture/_ps3/solar_fractal.ctxr
dfdatas/stgst06a/object/sdf/st06a/texture/_ps3/fractal_2.ctxr
dfdatas/stgst06a/object/sdf/st06a/texture/_ps3/taki_fog.ctxr
dfdatas/stgst13a/object/sdf/st13a/texture/_ps3/fog.ctxr
dfdatas/stgst13c/object/sdf/st13c/texture/_ps3/fog.ctxr
dfdatas/stgst13c/object/sdf/st13c/texture/_ps3/st13c_fractal.ctxr
dfdatas/stgst17a/object/sdf/st17a/texture/_ps3/fog1.ctxr
dfdatas/stgst17a/object/sdf/st17a/texture/_ps3/fractal_st00a.ctxr
dfdatas/stgst22a/object/sdf/st22a/texture/_ps3/kuro.ctxr
dfdatas/stgst24a/object/sdf/st24a/texture/_ps3/fog1.ctxr
dfdatas/stgst25a/object/sdf/st25a/texture/_ps3/st25a_fog1.ctxr
dfdatas/stgst26a/object/sdf/st26a/texture/_ps3/fog1.ctxr
dfdatas/stgstaff3/object/sdf/st13c/texture/_ps3/fog.ctxr
dfdatas/stgstaff3/object/sdf/st13c/texture/_ps3/st13c_fractal.ctxr
```

## Subtitles from TXT

```cmd
python tools_ps3\ico_subtitles.py "work_ps3\text_rus.txt" "work_ps3\text_rus_dds" --overwrite
python tools_ps3\ico_subtitles.py "work_ps3\text_rus.txt" "work_ps3\text_rus_png" --png --overwrite
```

- Uses text rendering from `tools/ico_subtitles.py`.
- `[000.png]` and `[000.dds]` both produce `000.dds` by default, or `000.png` with `--png`.
- `canvas_width` and `canvas_height` are the complete texture dimensions; both accept any positive integers. No splitting or automatic font scaling. Transparent DDS with non-power-of-two dimensions can be generated; packing them into CTXR is not yet supported.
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

## Menu from TXT

```cmd
python tools_ps3\ico_menu.py "work_ps3\menu\menu_RU\menu_PAL_01.txt"
python tools_ps3\ico_menu.py "work_ps3\menu\menu_RU\s3d_alert_uk.txt" --mipmaps 1
python tools_ps3\ico_menu.py "work_ps3\menu\menu_RU\menu_PAL_01.txt" --png --overwrite
python tools_ps3\ico_ctxr.py pack-dir "work_ps3\menu\menu_RU" "work_ps3\menu\ctxr_RU"
```

- Same TXT settings and rendering as `tools/ico_menu.py`; outputs go beside TXT, or into the optional output folder.
- DDS uses RGBA16_FLOAT with a full BOX-filtered mipmap chain. `mipmaps = N` in TXT selects the level count, including the base; `--mipmaps N` overrides it. Without either, a full chain is generated.
- Original menu_PAL_01/02/03 and scei use 11 levels; menu_PAL_04 uses 10; s3d_alert_uk uses 1.
- `--png`: base PNG. `--alpha N`: override TXT alpha. PNG alpha 255 becomes DDS alpha 1.0 and CTXR alpha 128.
- `--overwrite`: replace output. `--force`: allow text clipping.
