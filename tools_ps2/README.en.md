# ICO PS2 tools

Run commands from the repository root.

## ico_archive_df.py

Unpack and rebuild the main `data.df`.

```cmd
python tools_ps2\ico_archive_df.py unpack "data.df" "work_build\data"
python tools_ps2\ico_archive_df.py pack "work_build\data" "data_new.df"
```

`list "data.df"` lists files.

## ico_nested_df.py

Unpack and rebuild nested DF archives.

```cmd
python tools_ps2\ico_nested_df.py unpack-dir "work_build\data\files" "work_build\all_df"
python tools_ps2\ico_nested_df.py pack-dir "work_build\all_df" "work_build\all_df_packed"
```

- `unpack` extracts one DF.
- `pack` rebuilds one DF.
- `list` lists files in a DF.
- `--gzip PATH` selects another gzip for packing.

## ico_jim.py

Extract TM2 images from JIM and pack them back.

```cmd
python tools_ps2\ico_jim.py unpack "data_EG01.jim" "work_build\EG01"
python tools_ps2\ico_jim.py pack "work_build\EG01" "data_EG01_new.jim"
```

- `list` lists images.
- `unpack-dir` extracts JIM files from a folder.
- `pack-dir` rebuilds JIM files from unpacked folders.

## ico_tm2.py

Convert TM2 ↔ PNG.

```cmd
python tools_ps2\ico_tm2.py unpack "image.tm2" "image.png"
python tools_ps2\ico_tm2.py pack "image.png" "image_new.tm2"
```

- `unpack-dir` extracts files from a folder.
- `pack-dir` packs files from a folder.
- `unpack-all` extracts files including subfolders.
- `--alpha raw|png` when unpacking keeps raw alpha or rescales 128 → 255.
- `--bpp 4|8` sets palette bit depth when packing.
- `--mipmaps files|json` uses separate mip PNGs or regenerates levels from JSON.
- `verify TM2 PNG` checks byte-exact rebuilding of one TM2.
- `verify-all FOLDER` checks every TM2 in a folder and its subfolders.

## ico_menu.py

Generate menu and subtitle PNGs from TXT.

```cmd
python tools_ps2\ico_menu.py "work_ps2\text_rus.txt" "work_build\text_rus_png" --overwrite
```

- `--alpha N` sets alpha 0–255.
- `--overwrite` replaces outputs.
- `--force` allows text clipping.
- `--export-txt FILE` saves a rescaled TXT instead of rendering.
- `--canvas-width W` sets the target width for TXT export.
- `--canvas-height H` sets the target height for TXT export.
- `--auto-scale "PARAMETERS"` selects comma-separated parameters to rescale, together with the target width and height.

Convert the generated PNG to TM2 with `ico_tm2.py pack`.

## ico_menu_sync.py

Replace menus across unpacked stage DF archives.

Accepts a folder containing `menu_PAL_01.tm2`–`menu_PAL_04.tm2` and `scei.tm2`.

Convert PNGs to TM2 first:

```cmd
python tools_ps2\ico_tm2.py pack-dir "work_build\menu_png" "work_build\menu_tm2"
python tools_ps2\ico_menu_sync.py copy "work_build\menu_tm2" "work_build\all_df" --language EG
```

- `check` checks without replacing files.
- `copy` copies menus.
- `--language EG|FR|GR|IT|SP` selects the language, default EG.

## srgb_to_tm2.py

Create a 32-bit TM2 from RGB/RGBA PNG without a palette or mipmaps.

```cmd
python tools_ps2\srgb_to_tm2.py "image.png" "image.tm2"
```

# Notes

## PS2 menus

- Original `menu_PAL_01.tm2`–`menu_PAL_04.tm2` and `scei.tm2` are in `work_build\all_df\<archive>.DF\files\text\menu_PAL_EG`.
- These menus appear in several DF archives, and `ico_menu_sync.py` replaces their copies.
- Shared textures are in `work_build\all_df\COMMON.DF\files\Font` and `work_build\all_df\COMMON.DF\files\text`.

## PS2 subtitles

The game reads the top-level JIM files from `data.df`, extracted to `work_build\data\files`:

- `data_EG01.jim` — regular English subtitles and runic subtitles.
- `data_EG02.jim` — regular English subtitles and new-game subtitles with deciphered runes.

`work_build\all_df\OTHERS1.DF\files\text` contains byte-identical original copies that the subtitle loader does not use.

### Distributing translated subtitles

Copy only these 35 numbers into EG01:

```text
000 001 002 004 005 006 007 008 010 011 012 013 019 025 026 027 034 035 036 037 038 043 088 093 096 097 098 099 100 104 105 106 109 110 111
```

These 38 numbers are unused by the game:

```text
003 014 015 017 018 022 023 024 028 030 033 039 040 041 042 044 051 073 075 078 080 082 084 085 087 089 090 092 094 095 101 102 103 107 108 113 114 115
```

Do not copy these 43 numbers into EG01:

```text
009 016 020 021 029 031 032 045 046 047 048 049 050 052 053 054 055 056 057 058 059 060 061 062 063 064 065 066 067 068 069 070 071 072 074 076 077 079 081 083 086 091 112
```

All generated subtitles can be copied into EG02.
