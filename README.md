# Build

Unpack/pack ISO using [N4gtan/mkps2iso](https://github.com/N4gtan/mkps2iso)


```cmd
python build_ps2.py --data "..\ICO PAL\Dfdatas\data.df" --text "work_ps2\text_rus.txt" --language EG --menu "work_ps2\menu\menu_RU" --menu-common "work_ps2\menu\COMMON_RU" --output "data_new.df"
```

- `--data`: original `data.df` (required).
- `--text`: UTF-8 subtitle TXT (required).
- `--language`: language to replace: `EG` English (default), `FR` French, `GR` German, `IT` Italian, `SP` Spanish.
- `--menu`: optional PAL menu folder containing PNGs and/or TXTs. TXT-generated PNGs take precedence.
- `--menu-common`: optional COMMON folder containing `Font` and/or `text` subfolders with PNGs and/or TXTs.
- `--output`: output archive path (default: `data_new.df` beside `build_ps2.py`). Overwrites an existing file.
- `--force`: allow text clipping when generating subtitles and menus.

PS2: [English](tools_ps2/README.en.md) | [Russian](tools_ps2/README.ru.md)

___

# Build PS3

Unpack/pack ico.psarc using [cobra838/rpsarc](https://github.com/cobra838/rpsarc)

```cmd
python build_ps3.py --data "work_ps3\ico" --text "work_ps3\text_rus.txt" --language EG --menu "work_ps3\menu\menu_RU" --splash "work_ps3\splash_screen\splash_RU"
```

- `--data`: extracted ICO PSARC folder containing `dfdatas`, `bp_precache` and `bp_splashscreens`. Selected CTXR files are overwritten in place.
- `--text`: UTF-8 subtitle TXT (required); same 01/02 copy rules as PS2.
- `--language`: `EG` (default), `US`, `FR`, `GR`, `IT`, `SP`. US selects US menus and shared EG subtitles.
- `--menu`: optional menu folder with TXT, DDS and/or PNG. Priority: TXT > DDS > PNG.
- `--menu-common`: optional common folder with `Font` and/or `text`; affects all languages.
- `--splash`: optional splashscreen folder with unsuffixed filenames; language suffixes are selected automatically. GR/IT epilepsy screens are skipped.
- `--force`: allow text clipping. Temporary files are removed after success and kept on error.

PS3: [English](tools_ps3/README.en.md) | [Russian](tools_ps3/README.ru.md)
