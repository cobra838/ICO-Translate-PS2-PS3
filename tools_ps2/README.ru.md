# Инструменты ICO PS2

Команды выполняются из корня репозитория.

## ico_archive_df.py

Распаковка и сборка основного `data.df`.

```cmd
python tools_ps2\ico_archive_df.py unpack "data.df" "work_build\data"
python tools_ps2\ico_archive_df.py pack "work_build\data" "data_new.df"
```

`list "data.df"` — список файлов.

## ico_nested_df.py

Распаковка и сборка вложенных DF.

```cmd
python tools_ps2\ico_nested_df.py unpack-dir "work_build\data\files" "work_build\all_df"
python tools_ps2\ico_nested_df.py pack-dir "work_build\all_df" "work_build\all_df_packed"
```

- `unpack` — распаковать один DF.
- `pack` — собрать один DF.
- `list` — список файлов DF.
- `--gzip PATH` — другой gzip для сборки.

## ico_jim.py

Извлечение TM2 из JIM и обратная сборка.

```cmd
python tools_ps2\ico_jim.py unpack "data_EG01.jim" "work_build\EG01"
python tools_ps2\ico_jim.py pack "work_build\EG01" "data_EG01_new.jim"
```

- `list` — список изображений.
- `unpack-dir` — распаковать JIM из папки.
- `pack-dir` — собрать JIM из распакованных папок.

## ico_tm2.py

Преобразование TM2 ↔ PNG.

```cmd
python tools_ps2\ico_tm2.py unpack "image.tm2" "image.png"
python tools_ps2\ico_tm2.py pack "image.png" "image_new.tm2"
```

- `unpack-dir` — распаковать файлы из папки.
- `pack-dir` — собрать файлы из папки.
- `unpack-all` — распаковать с подпапками.
- `--alpha raw|png` при извлечении — исходная альфа или пересчёт 128 → 255.
- `--bpp 4|8` при сборке — разрядность палитры.
- `--mipmaps files|json` — отдельные PNG уровней или пересоздание уровней из JSON.
- `verify TM2 PNG` — проверить побайтовую пересборку одного TM2.
- `verify-all FOLDER` — проверить все TM2 в папке и подпапках.

## ico_menu.py

Создание PNG меню и субтитров из TXT.

```cmd
python tools_ps2\ico_menu.py "work_ps2\text_rus.txt" "work_build\text_rus_png" --overwrite
```

- `--alpha N` — альфа 0–255.
- `--overwrite` — перезапись.
- `--force` — разрешить обрезание текста.
- `--export-txt FILE` — сохранить пересчитанный TXT вместо рендера.
- `--canvas-width W` — целевая ширина для экспорта TXT.
- `--canvas-height H` — целевая высота для экспорта TXT.
- `--auto-scale "PARAMETERS"` — параметры для пересчёта через запятую, вместе с целевой шириной и высотой.

Полученный PNG преобразуйте в TM2 командой `ico_tm2.py pack`.

## ico_menu_sync.py

Замена меню во всех распакованных DF этапов.

Принимает папку с `menu_PAL_01.tm2`–`menu_PAL_04.tm2` и `scei.tm2`.

PNG сначала преобразуйте в TM2:

```cmd
python tools_ps2\ico_tm2.py pack-dir "work_build\menu_png" "work_build\menu_tm2"
python tools_ps2\ico_menu_sync.py copy "work_build\menu_tm2" "work_build\all_df" --language EG
```

- `check` — проверить без замены.
- `copy` — скопировать меню.
- `--language EG|FR|GR|IT|SP` — язык, по умолчанию EG.

## srgb_to_tm2.py

Создание 32-битного TM2 из RGB/RGBA PNG без палитры и mipmap.

```cmd
python tools_ps2\srgb_to_tm2.py "image.png" "image.tm2"
```
# Пояснения

## Меню PS2

- Оригинальные `menu_PAL_01.tm2`–`menu_PAL_04.tm2` и `scei.tm2` лежат в `work_build\all_df\<архив>.DF\files\text\menu_PAL_EG`.
- Эти меню повторяются в нескольких DF, их копии заменяет `ico_menu_sync.py`.
- Общие текстуры лежат в `work_build\all_df\COMMON.DF\files\Font` и `work_build\all_df\COMMON.DF\files\text`.

## Субтитры PS2

Игра читает JIM верхнего уровня `data.df`, распакованные в `work_build\data\files`:

- `data_EG01.jim` — обычные английские субтитры и субтитры с рунами.
- `data_EG02.jim` — обычные английские субтитры и субтитры для новой игры с расшифрованными рунами.

В `work_build\all_df\OTHERS1.DF\files\text` лежат побайтово одинаковые исходные копии, которые загрузчик субтитров не использует.

### Распределение переведённых субтитров

В EG01 должны копироваться только эти 35 номеров:

```text
000 001 002 004 005 006 007 008 010 011 012 013 019 025 026 027 034 035 036 037 038 043 088 093 096 097 098 099 100 104 105 106 109 110 111
```

Эти 38 номеров не используются игрой:

```text
003 014 015 017 018 022 023 024 028 030 033 039 040 041 042 044 051 073 075 078 080 082 084 085 087 089 090 092 094 095 101 102 103 107 108 113 114 115
```

Эти 43 номера нельзя копировать в EG01:

```text
009 016 020 021 029 031 032 045 046 047 048 049 050 052 053 054 055 056 057 058 059 060 061 062 063 064 065 066 067 068 069 070 071 072 074 076 077 079 081 083 086 091 112
```

В EG02 можно копировать все созданные субтитры.
