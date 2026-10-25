# ICO (PAL): Quick guide

## Sub creator

Create subtitle PNGs from `work\text_rus.txt`:

```cmd
python tools\ico_subtitles.py "work\text_rus.txt" "work\text_rus_png" --overwrite
```

Each `[XXX.png]` block creates a separate texture. The TXT format and command-line options are described in section 6. The generated PNGs are used in “Repacking” below.

___

Create menu PNGs from `work\menu\menu_RU`:

```cmd
python tools\ico_menu.py "work\menu\menu_RU\menu_PAL_01.txt" "work\menu_png" --overwrite
python tools\ico_menu.py "work\menu\menu_RU\menu_PAL_02.txt" "work\menu_png" --overwrite
python tools\ico_menu.py "work\menu\menu_RU\menu_PAL_03.txt" "work\menu_png" --overwrite
python tools\ico_menu.py "work\menu\menu_RU\menu_PAL_04.txt" "work\menu_png" --overwrite
python tools\ico_menu.py "work\menu\menu_RU\scei.txt" "work\menu_png" --overwrite
```

For the COMMON startup menu with language selection, use the prepared full-color RGB `work\menu\COMMON_RU\text\title.png`.


## Unpacking

1. Unpack `data.df` to `work\data`

```cmd
python tools\ico_archive_df.py unpack "..\EXT\Dfdatas\data.df" "work\data"
```

2. Unpack all `.DF` files from `work\data\files`:

```cmd
python tools\ico_nested_df.py unpack-dir "work\data\files" "work\all_df"
```

3. Unpack `data_EG01` and `data_EG02` to `work\EG01` and `work\EG02`:

```cmd
python tools\ico_jim.py unpack "work\data\files\data_EG01.jim" "work\EG01"
python tools\ico_jim.py unpack "work\data\files\data_EG02.jim" "work\EG02"
```

4. Convert `.tm2` to `.png`:

```cmd
python tools\ico_tm2.py unpack-dir "work\EG01\files" "work\EG01\files_png"
python tools\ico_tm2.py unpack-dir "work\EG02\files" "work\EG02\files_png"
```

___

## Repacking

1. Pack the subtitle PNGs created by `ico_subtitles.py` in `work\text_rus_png` into `work\text_rus_tm2`. Then pack the PAL menu and startup menu PNGs:

```cmd
python tools\ico_tm2.py pack-dir "work\text_rus_png" "work\text_rus_tm2"
python tools\ico_tm2.py pack-dir "work\menu_png" "work\menu_new"
python tools\ico_tm2.py pack "work\menu\COMMON_RU\text\title.png" "work\menu_common_new\text\title.tm2"
```

2. Copy the packed startup menu texture into COMMON.DF:

```cmd
copy /Y "work\menu_common_new\text\title.tm2" "work\all_df\COMMON.DF\files\text\"
```

3. Copy the packed English menu to all 62 stages:

```cmd
python tools\ico_menu_sync.py copy "work\menu_new" "work\all_df"
```

4. Copy the generated TM2 files, replacing existing files: only the 35 allowed numbers into EG01, and all except the 38 unused ones into EG02. Only files present in `work\text_rus_tm2` are copied; the remaining original textures are preserved. Then pack the `.jim` files and update the files in `work\data\files`, which the game reads:

```cmd
python -c "from pathlib import Path; import shutil; allowed=set('000 001 002 004 005 006 007 008 010 011 012 013 019 025 026 027 034 035 036 037 038 043 088 093 096 097 098 099 100 104 105 106 109 110 111'.split()); [shutil.copy2(p, Path(r'work\EG01\files') / p.name) for p in Path(r'work\text_rus_tm2').glob('*.tm2') if p.stem in allowed]"
python -c "from pathlib import Path; import shutil; unused=set('003 014 015 017 018 022 023 024 028 030 033 039 040 041 042 044 051 073 075 078 080 082 084 085 087 089 090 092 094 095 101 102 103 107 108 113 114 115'.split()); [shutil.copy2(p, Path(r'work\EG02\files') / p.name) for p in Path(r'work\text_rus_tm2').glob('*.tm2') if p.stem not in unused]"
python tools\ico_jim.py pack "work\EG01" "work\data_EG01.jim"
python tools\ico_jim.py pack "work\EG02" "work\data_EG02.jim"
copy /Y "work\data_EG01.jim" "work\data\files\"
copy /Y "work\data_EG02.jim" "work\data\files\"
```

The commands below also update the duplicates in `OTHERS1.DF`, this additional replacement is not required to display the translation:

```cmd
copy /Y "work\data_EG01.jim" "work\all_df\OTHERS1.DF\files\text\"
copy /Y "work\data_EG02.jim" "work\all_df\OTHERS1.DF\files\text\"
```

5. Pack all `.DF` files and copy them into `work\data\files`, replacing existing files:

```cmd
python tools\ico_nested_df.py pack-dir "work\all_df" "work\all_df_packed"
copy /Y "work\all_df_packed\*.DF" "work\data\files\"
```

6. Build the final `data_new.df`:

```cmd
python tools\ico_archive_df.py pack "work\data" "work\data_new.df"
```

# ICO (PAL): Detailed unpacking and repacking

## 1. ico_archive_df.py — `data.df`

Unpack `data.df` to `work\data`

```cmd
python tools\ico_archive_df.py unpack "..\EXT\Dfdatas\data.df" "work\data"
```

The PAL archive has 193 entries but 192 distinct names: the two identical `24_2.int` entries have identical contents. There will be one `24_2.int` on disk; when repacking, it will be used for both entries.  
`manifest.json` and `layout` are stored alongside the `files` folder.

___

Build `data_new.df` from the `work\data` folder:

```cmd
python tools\ico_archive_df.py pack "work\data" "work\data_new.df"
```

## 2. ico_nested_df.py — Nested `.DF` files

Unpack all `.DF` files from `work\data\files`:

```cmd
python tools\ico_nested_df.py unpack-dir "work\data\files" "work\all_df"
```

Each `.DF` gets its own folder, for example `work\all_df\OTHERS1.DF\files`.  
The files inside retain their original names and paths. Identical entries with identical contents are also represented by a single file.  
The archive list is stored in `work\all_df\manifest.json`;  
each archive folder has its own `manifest.json` and `layout\header.bin`.

___

Pack `.DF` files from all folders in `work\all_df` into `work\all_df_packed`:

```cmd
python tools\ico_nested_df.py pack-dir "work\all_df" "work\all_df_packed"
```

## 2.5. ico_nested_df.py — Optional: Unpack a single `OTHERS1.DF` to `work\OTHERS1`

Unpack a single `OTHERS1.DF` to `work\OTHERS1`:

```cmd
python tools\ico_nested_df.py unpack "work\data\files\OTHERS1.DF" "work\OTHERS1"
```

Build `OTHERS1_new.DF` from the `work\OTHERS1` folder:

```cmd
python tools\ico_nested_df.py pack "work\OTHERS1" "work\OTHERS1_new.DF"
```

## 3. ico_jim.py — `.jim` subtitles

The game reads the top-level `.jim` entries in `data.df`, extracted to `work\data\files`. The original copies in `work\all_df\OTHERS1.DF\files\text` are byte-identical and are not used by the subtitle loader. `build.py` takes its source `.jim` files from `OTHERS1.DF` and updates both locations when building.

In this guide, we will unpack these English subtitles:

- `data_EG01.jim` — contains all regular English subtitles and subtitles with runes;
- `data_EG02.jim` — contains all regular English subtitles and subtitles for a new game with deciphered runes.

To unpack/pack other languages, follow the same procedure or section 3.5.

Unpack the two files to `work\EG01` and `work\EG02`:

```cmd
python tools\ico_jim.py unpack "work\data\files\data_EG01.jim" "work\EG01"
python tools\ico_jim.py unpack "work\data\files\data_EG02.jim" "work\EG02"
```

___

Pack `work\EG01` and `work\EG02` into `work\data_EG01.jim` and `work\data_EG02.jim`:

```cmd
python tools\ico_jim.py pack "work\EG01" "work\data_EG01.jim"
python tools\ico_jim.py pack "work\EG02" "work\data_EG02.jim"
```

## 3.5. ico_jim.py — Optional: unpack all `.jim` languages from `data.df`

Unpack all `.jim` files from `work\data\files` to `work\all_jim`:

```cmd
python tools\ico_jim.py unpack-dir "work\data\files" "work\all_jim"
```

Pack `.jim` files from all folders in `work\all_jim` into `work\all_jim_packed` :

```cmd
python tools\ico_jim.py pack-dir "work\all_jim" "work\all_jim_packed"
```

## 4. ico_menu_sync.py — Shared menu

This automated script is only for the European version of the game. It collects your prepared tm2 files from the specified folder and copies them to 62 STGxxx.DF directories (located in work\all_df after unpacking the `.DF` files in section 2).

STGxxx.DF contains menu files at files\text\menu_PAL_XX`:
`menu_PAL_01.tm2`, `menu_PAL_02.tm2`, `menu_PAL_03.tm2`, `menu_PAL_04.tm2`, `scei.tm2`.

They are identical across all 62 STGxxx (stages), except STGMEMORY.DF

Copy all English PAL textures from "work\all_df\STG13A2.DF\files\text\menu_PAL_EG" to "work\menu" for inspection:

```cmd
python -c "import shutil; shutil.copytree(r'work\all_df\STG13A2.DF\files\text\menu_PAL_EG', r'work\menu')"
```

___

Copy tm2 files from work\menu to all 62 stage folders:

```cmd
python tools\ico_menu_sync.py copy "work\menu" "work\all_df"
```

## 5. ico_tm2.py — `.tm2` to `.png`

Unpack the original subtitle, menu, and font textures for inspection:

```cmd
python tools\ico_tm2.py unpack-dir "work\EG01\files" "work\EG01\files_png"
python tools\ico_tm2.py unpack-dir "work\EG02\files" "work\EG02\files_png"
python tools\ico_tm2.py unpack-dir "work\menu" "work\menu_png"
python tools\ico_tm2.py unpack-all "work\menu_common" "work\menu_common_png"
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
python tools\ico_tm2.py pack-dir "work\EG01\files_png" "work\EG01\files_new"
python tools\ico_tm2.py pack-dir "work\EG02\files_png" "work\EG02\files_new"
python tools\ico_tm2.py pack-dir "work\menu_png" "work\menu_new"
python tools\ico_tm2.py pack-dir "work\menu_common_png\Font" "work\menu_common_new\Font"
python tools\ico_tm2.py pack-dir "work\menu_common_png\text" "work\menu_common_new\text"
```

## 6. ico_subtitles.py — subtitles from TXT to ICO PNG

`tools\ico_subtitles.py` creates subtitle textures from a txt file.

```cmd
python tools\ico_subtitles.py "work\text_rus.txt" "work\text_rus_png" --overwrite
```

`--overwrite` allows PNGs to be overwritten. `--force` allows text to be clipped beyond the canvas boundaries; `overflow = shrink` reduces the font size instead.

List system fonts:

```cmd
python tools\ico_subtitles.py --list-fonts
```

### Settings at the beginning of the txt file

- `font` — a system font name (for example, `Arial`) or a path relative to the TXT: here, `work\font\BalsamiqSans-Bold.ttf`.
- `font_size` accepts fractional values with a decimal point, for example `17.5`.
- `font_scale_x` sets letter width as a percentage.
- With `center`, `margin_x` and `margin_y` shift the text from the center: positive values move it right and down, negative values move it left and up. `0` keeps the text centered.
- `line_spacing` — the distance between lines, starting at zero.
- `letter_spacing` — additional spacing between letters.
- A `512×48` canvas produces a `256×128` PNG: the script splits the text into two halves for the game automatically.
- `debug_bounds = true` marks the outermost allowed pixels with a red border. Set it to `false` for final generation.

Unspecified settings use default values.

The parameter list in English is at the beginning of `tools\ico_subtitles.py`.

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
python tools\ico_menu.py "work\menu\menu_RU\menu_PAL_01.txt" "work\menu\menu_RU\menu_PAL_01.png"
```

Settings at the top apply to all blocks. Settings before `text =` inside `[name]` override the shared settings for that text only.

`rect = X, Y, W, H` defines the text area. Alignment and margins apply within it.  
Everything outside the area is clipped, which will cause an error.  
`--overwrite` allows PNGs to be overwritten. `--force` allows text to be clipped beyond the canvas boundaries; `overflow = shrink` reduces the font size instead.

`colors = 16` saves an indexed 4-bit PNG.  
`colors = 256` — 8-bit.  
The palette is selected for the entire new image, and transparency is adjusted to PS2 values.

The parameter list in English is at the beginning of `tools/ico_menu.py`.
