# ICO (PAL): Quick guide

## Sub creator

Create subtitle PNGs from `work_ps2\text_rus.txt`:

```cmd
python tools_ps2\ico_subtitles.py "work_ps2\text_rus.txt" "work_ps2\text_rus_png" --overwrite
```

Each `[XXX.png]` block creates a separate texture. The TXT format and command-line options are described in section 6. The generated PNGs are used in “Repacking” below.

___

Create menu PNGs from `work_ps2\menu\menu_RU`:

```cmd
python tools_ps2\ico_menu.py "work_ps2\menu\menu_RU\menu_PAL_01.txt" "work_ps2\menu_png" --overwrite
python tools_ps2\ico_menu.py "work_ps2\menu\menu_RU\menu_PAL_02.txt" "work_ps2\menu_png" --overwrite
python tools_ps2\ico_menu.py "work_ps2\menu\menu_RU\menu_PAL_03.txt" "work_ps2\menu_png" --overwrite
python tools_ps2\ico_menu.py "work_ps2\menu\menu_RU\menu_PAL_04.txt" "work_ps2\menu_png" --overwrite
python tools_ps2\ico_menu.py "work_ps2\menu\menu_RU\scei.txt" "work_ps2\menu_png" --overwrite
```

For the COMMON startup menu with language selection, use the prepared full-color RGB `work_ps2\menu\COMMON_RU\text\title.png`.


## Unpacking

1. Unpack `data.df` to `work_ps2\data`

```cmd
python tools_ps2\ico_archive_df.py unpack "..\EXT\Dfdatas\data.df" "work_ps2\data"
```

2. Unpack all `.DF` files from `work_ps2\data\files`:

```cmd
python tools_ps2\ico_nested_df.py unpack-dir "work_ps2\data\files" "work_ps2\all_df"
```

3. Unpack `data_EG01` and `data_EG02` to `work_ps2\EG01` and `work_ps2\EG02`:

```cmd
python tools_ps2\ico_jim.py unpack "work_ps2\data\files\data_EG01.jim" "work_ps2\EG01"
python tools_ps2\ico_jim.py unpack "work_ps2\data\files\data_EG02.jim" "work_ps2\EG02"
```

4. Convert `.tm2` to `.png`:

```cmd
python tools_ps2\ico_tm2.py unpack-dir "work_ps2\EG01\files" "work_ps2\EG01\files_png"
python tools_ps2\ico_tm2.py unpack-dir "work_ps2\EG02\files" "work_ps2\EG02\files_png"
```

___

## Repacking

1. Pack the subtitle PNGs created by `ico_subtitles.py` in `work_ps2\text_rus_png` into `work_ps2\text_rus_tm2`. Then pack the PAL menu and startup menu PNGs:

```cmd
python tools_ps2\ico_tm2.py pack-dir "work_ps2\text_rus_png" "work_ps2\text_rus_tm2"
python tools_ps2\ico_tm2.py pack-dir "work_ps2\menu_png" "work_ps2\menu_new"
python tools_ps2\ico_tm2.py pack "work_ps2\menu\COMMON_RU\text\title.png" "work_ps2\menu_common_new\text\title.tm2"
```

2. Copy the packed startup menu texture into COMMON.DF:

```cmd
copy /Y "work_ps2\menu_common_new\text\title.tm2" "work_ps2\all_df\COMMON.DF\files\text\"
```

3. Copy the packed English menu to all 62 stages:

```cmd
python tools_ps2\ico_menu_sync.py copy "work_ps2\menu_new" "work_ps2\all_df"
```

4. Copy the generated TM2 files, replacing existing files: only the 35 allowed numbers into EG01, and all except the 38 unused ones into EG02. Only files present in `work_ps2\text_rus_tm2` are copied; the remaining original textures are preserved. Then pack the `.jim` files and update the files in `work_ps2\data\files`, which the game reads:

```cmd
python -c "from pathlib import Path; import shutil; allowed=set('000 001 002 004 005 006 007 008 010 011 012 013 019 025 026 027 034 035 036 037 038 043 088 093 096 097 098 099 100 104 105 106 109 110 111'.split()); [shutil.copy2(p, Path(r'work_ps2\EG01\files') / p.name) for p in Path(r'work_ps2\text_rus_tm2').glob('*.tm2') if p.stem in allowed]"
python -c "from pathlib import Path; import shutil; unused=set('003 014 015 017 018 022 023 024 028 030 033 039 040 041 042 044 051 073 075 078 080 082 084 085 087 089 090 092 094 095 101 102 103 107 108 113 114 115'.split()); [shutil.copy2(p, Path(r'work_ps2\EG02\files') / p.name) for p in Path(r'work_ps2\text_rus_tm2').glob('*.tm2') if p.stem not in unused]"
python tools_ps2\ico_jim.py pack "work_ps2\EG01" "work_ps2\data_EG01.jim"
python tools_ps2\ico_jim.py pack "work_ps2\EG02" "work_ps2\data_EG02.jim"
copy /Y "work_ps2\data_EG01.jim" "work_ps2\data\files\"
copy /Y "work_ps2\data_EG02.jim" "work_ps2\data\files\"
```

The commands below also update the duplicates in `OTHERS1.DF`, this additional replacement is not required to display the translation:

```cmd
copy /Y "work_ps2\data_EG01.jim" "work_ps2\all_df\OTHERS1.DF\files\text\"
copy /Y "work_ps2\data_EG02.jim" "work_ps2\all_df\OTHERS1.DF\files\text\"
```

5. Pack all `.DF` files and copy them into `work_ps2\data\files`, replacing existing files:

```cmd
python tools_ps2\ico_nested_df.py pack-dir "work_ps2\all_df" "work_ps2\all_df_packed"
copy /Y "work_ps2\all_df_packed\*.DF" "work_ps2\data\files\"
```

6. Build the final `data_new.df`:

```cmd
python tools_ps2\ico_archive_df.py pack "work_ps2\data" "work_ps2\data_new.df"
```

# ICO (PAL): Detailed unpacking and repacking

## 1. ico_archive_df.py — `data.df`

Unpack `data.df` to `work_ps2\data`

```cmd
python tools_ps2\ico_archive_df.py unpack "..\EXT\Dfdatas\data.df" "work_ps2\data"
```

The PAL archive has 193 entries but 192 distinct names: the two identical `24_2.int` entries have identical contents. There will be one `24_2.int` on disk; when repacking, it will be used for both entries.  
`manifest.json` and `layout` are stored alongside the `files` folder.

___

Build `data_new.df` from the `work_ps2\data` folder:

```cmd
python tools_ps2\ico_archive_df.py pack "work_ps2\data" "work_ps2\data_new.df"
```

## 2. ico_nested_df.py — Nested `.DF` files

Unpack all `.DF` files from `work_ps2\data\files`:

```cmd
python tools_ps2\ico_nested_df.py unpack-dir "work_ps2\data\files" "work_ps2\all_df"
```

Each `.DF` gets its own folder, for example `work_ps2\all_df\OTHERS1.DF\files`.  
The files inside retain their original names and paths. Identical entries with identical contents are also represented by a single file.  
The archive list is stored in `work_ps2\all_df\manifest.json`;  
each archive folder has its own `manifest.json` and `layout\header.bin`.

___

Pack `.DF` files from all folders in `work_ps2\all_df` into `work_ps2\all_df_packed`:

```cmd
python tools_ps2\ico_nested_df.py pack-dir "work_ps2\all_df" "work_ps2\all_df_packed"
```

## 2.5. ico_nested_df.py — Optional: Unpack a single `OTHERS1.DF` to `work_ps2\OTHERS1`

Unpack a single `OTHERS1.DF` to `work_ps2\OTHERS1`:

```cmd
python tools_ps2\ico_nested_df.py unpack "work_ps2\data\files\OTHERS1.DF" "work_ps2\OTHERS1"
```

Build `OTHERS1_new.DF` from the `work_ps2\OTHERS1` folder:

```cmd
python tools_ps2\ico_nested_df.py pack "work_ps2\OTHERS1" "work_ps2\OTHERS1_new.DF"
```

## 3. ico_jim.py — `.jim` subtitles

The game reads the top-level `.jim` entries in `data.df`, extracted to `work_ps2\data\files`. The original copies in `work_ps2\all_df\OTHERS1.DF\files\text` are byte-identical and are not used by the subtitle loader. `build_ps2.py` takes its source `.jim` files from `OTHERS1.DF` and updates both locations when building.

In this guide, we will unpack these English subtitles:

- `data_EG01.jim` — contains all regular English subtitles and subtitles with runes;
- `data_EG02.jim` — contains all regular English subtitles and subtitles for a new game with deciphered runes.

To unpack/pack other languages, follow the same procedure or section 3.5.

Unpack the two files to `work_ps2\EG01` and `work_ps2\EG02`:

```cmd
python tools_ps2\ico_jim.py unpack "work_ps2\data\files\data_EG01.jim" "work_ps2\EG01"
python tools_ps2\ico_jim.py unpack "work_ps2\data\files\data_EG02.jim" "work_ps2\EG02"
```

___

Pack `work_ps2\EG01` and `work_ps2\EG02` into `work_ps2\data_EG01.jim` and `work_ps2\data_EG02.jim`:

```cmd
python tools_ps2\ico_jim.py pack "work_ps2\EG01" "work_ps2\data_EG01.jim"
python tools_ps2\ico_jim.py pack "work_ps2\EG02" "work_ps2\data_EG02.jim"
```

## 3.5. ico_jim.py — Optional: unpack all `.jim` languages from `data.df`

Unpack all `.jim` files from `work_ps2\data\files` to `work_ps2\all_jim`:

```cmd
python tools_ps2\ico_jim.py unpack-dir "work_ps2\data\files" "work_ps2\all_jim"
```

Pack `.jim` files from all folders in `work_ps2\all_jim` into `work_ps2\all_jim_packed` :

```cmd
python tools_ps2\ico_jim.py pack-dir "work_ps2\all_jim" "work_ps2\all_jim_packed"
```

## 4. ico_menu_sync.py — Shared menu

This automated script is only for the European version of the game. It collects your prepared tm2 files from the specified folder and copies them to 62 STGxxx.DF directories (located in work_ps2\all_df after unpacking the `.DF` files in section 2).

STGxxx.DF contains menu files at files\text\menu_PAL_XX`:
`menu_PAL_01.tm2`, `menu_PAL_02.tm2`, `menu_PAL_03.tm2`, `menu_PAL_04.tm2`, `scei.tm2`.

They are identical across all 62 STGxxx (stages), except STGMEMORY.DF

Copy all English PAL textures from "work_ps2\all_df\STG13A2.DF\files\text\menu_PAL_EG" to "work_ps2\menu" for inspection:

```cmd
python -c "import shutil; shutil.copytree(r'work_ps2\all_df\STG13A2.DF\files\text\menu_PAL_EG', r'work_ps2\menu')"
```

___

Copy tm2 files from work_ps2\menu to all 62 stage folders:

```cmd
python tools_ps2\ico_menu_sync.py copy "work_ps2\menu" "work_ps2\all_df"
```

## 5. ico_tm2.py — `.tm2` to `.png`

Unpack the original subtitle, menu, and font textures for inspection:

```cmd
python tools_ps2\ico_tm2.py unpack-dir "work_ps2\EG01\files" "work_ps2\EG01\files_png"
python tools_ps2\ico_tm2.py unpack-dir "work_ps2\EG02\files" "work_ps2\EG02\files_png"
python tools_ps2\ico_tm2.py unpack-dir "work_ps2\menu" "work_ps2\menu_png"
python tools_ps2\ico_tm2.py unpack-all "work_ps2\menu_common" "work_ps2\menu_common_png"
```

`unpack-dir` processes one folder.  
`unpack-all` also traverses subfolders and preserves their structure.

Edit the PNGs while preserving the palette and transparency. If mipmaps are present, `name_mip1.png`, `name_mip2.png`, etc. will appear alongside them.  
User Space is saved in `name.user.bin`.  
When repacking, the script automatically picks up these adjacent files.  
`--alpha raw`: copy alpha unchanged (default). `--alpha png`: double 0-127, map 128 to 255; reject values above 128.  
When exact rebuilding needs additional TIM2 settings (such as version 3 or an RGB24 palette), they are saved in `name.json` and read automatically.

___

Pack PNGs back into `.tm2`:

```cmd
python tools_ps2\ico_tm2.py pack-dir "work_ps2\EG01\files_png" "work_ps2\EG01\files_new"
python tools_ps2\ico_tm2.py pack-dir "work_ps2\EG02\files_png" "work_ps2\EG02\files_new"
python tools_ps2\ico_tm2.py pack-dir "work_ps2\menu_png" "work_ps2\menu_new"
python tools_ps2\ico_tm2.py pack-dir "work_ps2\menu_common_png\Font" "work_ps2\menu_common_new\Font"
python tools_ps2\ico_tm2.py pack-dir "work_ps2\menu_common_png\text" "work_ps2\menu_common_new\text"
```

## 6. ico_subtitles.py — subtitles from TXT to ICO PNG

`tools_ps2\ico_subtitles.py` creates subtitle textures from a txt file.

```cmd
python tools_ps2\ico_subtitles.py "work_ps2\text_rus.txt" "work_ps2\text_rus_png" --overwrite
```

`--overwrite` allows PNGs to be overwritten. `--force` allows text to be clipped beyond the canvas boundaries; `overflow = shrink` reduces the font size instead.

List system fonts:

```cmd
python tools_ps2\ico_subtitles.py --list-fonts
```

### Settings at the beginning of the txt file

- `font` — a system font name (for example, `Arial`) or a path relative to the TXT: here, `work_ps2\font\BalsamiqSans-Bold.ttf`.
- `font_size` accepts fractional values with a decimal point, for example `17.5`.
- `font_scale_x` sets letter width as a percentage.
- With `center`, `margin_x` and `margin_y` shift the text from the center: positive values move it right and down, negative values move it left and up. `0` keeps the text centered.
- `line_spacing` — the distance between lines, starting at zero.
- `letter_spacing` — additional spacing between letters.
- A `512×48` canvas produces a `256×128` PNG: the script splits the text into two halves for the game automatically.
- `debug_bounds = true` marks the outermost allowed pixels with a red border. Set it to `false` for final generation.

Unspecified settings use default values.

The parameter list in English is at the beginning of `tools_ps2\ico_subtitles.py`.

### Distributing translated subtitles

Only these 35 numbers should be copied into EG01:

```text
000 001 002 004 005 006 007 008 010 011 012 013 019 025 026 027 034 035 036 037 038 043 088 093 096 097 098 099 100 104 105 106 109 110 111
```

These 38 numbers are not used by the game:

```text
003 014 015 017 018 022 023 024 028 030 033 039 040 041 042 044 051 073 075 078 080 082 084 085 087 089 090 092 094 095 101 102 103 107 108 113 114 115
```

These 43 numbers must not be copied into EG01:

```text
009 016 020 021 029 031 032 045 046 047 048 049 050 052 053 054 055 056 057 058 059 060 061 062 063 064 065 066 067 068 069 070 071 072 074 076 077 079 081 083 086 091 112
```

All generated subtitles can be copied into EG02.

## 7. ico_menu.py — menus from TXT

```cmd
python tools_ps2\ico_menu.py "work_ps2\menu\menu_RU\menu_PAL_01.txt" "work_ps2\menu\menu_RU\menu_PAL_01.png"
```

Settings at the top apply to all blocks. Settings before `text =` inside `[name]` override the shared settings for that text only.

`rect = X, Y, W, H` defines the text area. Alignment and margins apply within it.  
Everything outside the area is clipped, which will cause an error.  
`--overwrite` allows PNGs to be overwritten. `--force` allows text to be clipped beyond the canvas boundaries; `overflow = shrink` reduces the font size instead.

`colors = 16` saves an indexed 4-bit PNG.  
`colors = 256` — 8-bit.  
The palette is selected for the entire new image, and transparency is adjusted to PS2 values.

The parameter list in English is at the beginning of `tools_ps2/ico_menu.py`.
