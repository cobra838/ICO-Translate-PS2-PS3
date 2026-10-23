# Build

```cmd
python build.py --data "..\ICO PAL\Dfdatas\data.df" --text "work\text_rus.txt" --language EG --menu-png "work\menu\menu_RU" --common-png "work\menu\COMMON_RU" --output "data_new.df"
```

- `--data`: original `data.df` (required).
- `--text`: UTF-8 subtitle TXT (required).
- `--language`: language to replace: `EG` English (default), `FR` French, `GR` German, `IT` Italian, `SP` Spanish.
- `--menu-png`: optional PAL menu folder containing PNGs and/or TXTs. TXT-generated PNGs take precedence.
- `--common-png`: optional COMMON folder containing `Font` and/or `text` subfolders with PNGs and/or TXTs.
- `--output`: output archive path (default: `data_new.df` beside `build.py`). Overwrites an existing file.
- `--force`: allow text clipping when generating subtitles and menus.

Instructions: [English](tools/README.en.md) | [Russian](tools/README.ru.md)
