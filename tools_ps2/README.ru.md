# ICO (PAL): Краткая инструкция

## Sub creator

Создать PNG субтитров из `work_ps2\text_rus.txt`:

```cmd
python tools_ps2\ico_subtitles.py "work_ps2\text_rus.txt" "work_ps2\text_rus_png" --overwrite
```

Каждый блок `[XXX.png]` создает отдельную текстуру. Формат TXT и параметры запуска описаны в разделе 6. Созданные PNG используются в «Сборке обратно» ниже.

___

Создать PNG меню из `work_ps2\menu\menu_RU`:

```cmd
python tools_ps2\ico_menu.py "work_ps2\menu\menu_RU\menu_PAL_01.txt" "work_ps2\menu_png" --overwrite
python tools_ps2\ico_menu.py "work_ps2\menu\menu_RU\menu_PAL_02.txt" "work_ps2\menu_png" --overwrite
python tools_ps2\ico_menu.py "work_ps2\menu\menu_RU\menu_PAL_03.txt" "work_ps2\menu_png" --overwrite
python tools_ps2\ico_menu.py "work_ps2\menu\menu_RU\menu_PAL_04.txt" "work_ps2\menu_png" --overwrite
python tools_ps2\ico_menu.py "work_ps2\menu\menu_RU\scei.txt" "work_ps2\menu_png" --overwrite
```

Для меню запуска COMMON с выбором языка используем подготовленный полноцветный RGB `work_ps2\menu\COMMON_RU\text\title.png`.


## Распаковка

1. Распаковать `data.df` в `work_ps2\data`

```cmd
python tools_ps2\ico_archive_df.py unpack "..\EXT\Dfdatas\data.df" "work_ps2\data"
```

2. Распаковать все `.DF` из `work_ps2\data\files`:

```cmd
python tools_ps2\ico_nested_df.py unpack-dir "work_ps2\data\files" "work_ps2\all_df"
```

3. Распаковать `data_EG01` и `data_EG02` в `work_ps2\EG01` и в `work_ps2\EG02`:

```cmd
python tools_ps2\ico_jim.py unpack "work_ps2\data\files\data_EG01.jim" "work_ps2\EG01"
python tools_ps2\ico_jim.py unpack "work_ps2\data\files\data_EG02.jim" "work_ps2\EG02"
```

4. Конвертировать `.tm2` в `.png`:

```cmd
python tools_ps2\ico_tm2.py unpack-dir "work_ps2\EG01\files" "work_ps2\EG01\files_png"
python tools_ps2\ico_tm2.py unpack-dir "work_ps2\EG02\files" "work_ps2\EG02\files_png"
```

___

## Сборка обратно

1. Собрать PNG субтитров, созданные `ico_subtitles.py` в `work_ps2\text_rus_png`, в `work_ps2\text_rus_tm2`. Затем собрать PNG PAL меню и меню запуска:

```cmd
python tools_ps2\ico_tm2.py pack-dir "work_ps2\text_rus_png" "work_ps2\text_rus_tm2"
python tools_ps2\ico_tm2.py pack-dir "work_ps2\menu_png" "work_ps2\menu_new"
python tools_ps2\ico_tm2.py pack "work_ps2\menu\COMMON_RU\text\title.png" "work_ps2\menu_common_new\text\title.tm2"
```

2. Скопировать собранную текстуру меню запуска в COMMON.DF:

```cmd
copy /Y "work_ps2\menu_common_new\text\title.tm2" "work_ps2\all_df\COMMON.DF\files\text\"
```

3. Скопировать собранное английское меню во все 62 стадии:

```cmd
python tools_ps2\ico_menu_sync.py copy "work_ps2\menu_new" "work_ps2\all_df"
```

4. Скопировать созданные TM2 с заменой: в EG01 — только 35 разрешенных номеров, в EG02 — все, кроме 38 неиспользуемых. Копируются только файлы, имеющиеся в `work_ps2\text_rus_tm2`; остальные исходные текстуры сохраняются. Затем собрать `.jim` и обновить файлы в `work_ps2\data\files`:

```cmd
python -c "from pathlib import Path; import shutil; allowed=set('000 001 002 004 005 006 007 008 010 011 012 013 019 025 026 027 034 035 036 037 038 043 088 093 096 097 098 099 100 104 105 106 109 110 111'.split()); [shutil.copy2(p, Path(r'work_ps2\EG01\files') / p.name) for p in Path(r'work_ps2\text_rus_tm2').glob('*.tm2') if p.stem in allowed]"
python -c "from pathlib import Path; import shutil; unused=set('003 014 015 017 018 022 023 024 028 030 033 039 040 041 042 044 051 073 075 078 080 082 084 085 087 089 090 092 094 095 101 102 103 107 108 113 114 115'.split()); [shutil.copy2(p, Path(r'work_ps2\EG02\files') / p.name) for p in Path(r'work_ps2\text_rus_tm2').glob('*.tm2') if p.stem not in unused]"
python tools_ps2\ico_jim.py pack "work_ps2\EG01" "work_ps2\data_EG01.jim"
python tools_ps2\ico_jim.py pack "work_ps2\EG02" "work_ps2\data_EG02.jim"
copy /Y "work_ps2\data_EG01.jim" "work_ps2\data\files\"
copy /Y "work_ps2\data_EG02.jim" "work_ps2\data\files\"
```

Команды ниже также обновляют дубликаты в `OTHERS1.DF`, для показа перевода эта дополнительная замена не обязательна:

```cmd
copy /Y "work_ps2\data_EG01.jim" "work_ps2\all_df\OTHERS1.DF\files\text\"
copy /Y "work_ps2\data_EG02.jim" "work_ps2\all_df\OTHERS1.DF\files\text\"
```

5. Собрать все `.DF` и скопировать их в `work_ps2\data\files` с заменой:

```cmd
python tools_ps2\ico_nested_df.py pack-dir "work_ps2\all_df" "work_ps2\all_df_packed"
copy /Y "work_ps2\all_df_packed\*.DF" "work_ps2\data\files\"
```

6. Собрать итоговый `data_new.df`:

```cmd
python tools_ps2\ico_archive_df.py pack "work_ps2\data" "work_ps2\data_new.df"
```

# ICO (PAL): Подробная распаковка и сборка

## 1. ico_archive_df.py — `data.df`

Распаковать `data.df` в `work_ps2\data`

```cmd
python tools_ps2\ico_archive_df.py unpack "..\EXT\Dfdatas\data.df" "work_ps2\data"
```

В архиве PAL 193 записи, но 192 разных имени: две одинаковые записи `24_2.int` имеют одинаковое содержимое. На диске будет один `24_2.int`; при сборке он попадёт в обе записи.  
`manifest.json` и `layout` хранится вместе с папкой `files`.

___

Собрать `data_new.df` из папки `work_ps2\data`:

```cmd
python tools_ps2\ico_archive_df.py pack "work_ps2\data" "work_ps2\data_new.df"
```

## 2. ico_nested_df.py — Вложенные `.DF`

Распаковать все `.DF` из `work_ps2\data\files`:

```cmd
python tools_ps2\ico_nested_df.py unpack-dir "work_ps2\data\files" "work_ps2\all_df"
```

Каждый `.DF` получит свою папку, например `work_ps2\all_df\OTHERS1.DF\files`.  
Файлы внутри сохраняют исходные имена и пути. Одинаковые записи с одинаковым содержимым также представлены одним файлом.  
Список архивов хранится в `work_ps2\all_df\manifest.json`;  
в каждой папке архива есть собственные `manifest.json` и `layout\header.bin`.

___

Собрать `.DF` из всех папок `work_ps2\all_df` в `work_ps2\all_df_packed`:

```cmd
python tools_ps2\ico_nested_df.py pack-dir "work_ps2\all_df" "work_ps2\all_df_packed"
```

## 2.5. ico_nested_df.py — Опционально: Распаковать один `OTHERS1.DF` в `work_ps2\OTHERS1`

Распаковать один `OTHERS1.DF` в `work_ps2\OTHERS1`:

```cmd
python tools_ps2\ico_nested_df.py unpack "work_ps2\data\files\OTHERS1.DF" "work_ps2\OTHERS1"
```

Собрать `OTHERS1_new.DF` из папки `work_ps2\OTHERS1`:

```cmd
python tools_ps2\ico_nested_df.py pack "work_ps2\OTHERS1" "work_ps2\OTHERS1_new.DF"
```

## 3. ico_jim.py — Субтитры `.jim`

Игра читает `.jim` верхнего уровня `data.df`. После распаковки они находятся в  
`work_ps2\data\files`

В  
`work_ps2\all_df\OTHERS1.DF\files\text`  
лежат побайтово одинаковые исходные копии, которые загрузчик субтитров не использует.

В этой инструкции мы будем распаковывать вот эти английские субтитры:

- `data_EG01.jim` — содержит все обычные субтитры на английском и субтитры с рунами;
- `data_EG02.jim` — содержит все обычные субтитры на английском и субтитры для новой игры с расшифрованными рунами.

Для распаковки/запаковки других языков делайте по аналогии, либо по разделу 3.5.

Распаковать два файла в `work_ps2\EG01` и в `work_ps2\EG02`:

```cmd
python tools_ps2\ico_jim.py unpack "work_ps2\data\files\data_EG01.jim" "work_ps2\EG01"
python tools_ps2\ico_jim.py unpack "work_ps2\data\files\data_EG02.jim" "work_ps2\EG02"
```

___

Собрать `work_ps2\EG01` и `work_ps2\EG02` в `work_ps2\data_EG01.jim` и в `work_ps2\data_EG02.jim`:

```cmd
python tools_ps2\ico_jim.py pack "work_ps2\EG01" "work_ps2\data_EG01.jim"
python tools_ps2\ico_jim.py pack "work_ps2\EG02" "work_ps2\data_EG02.jim"
```

## 3.5. ico_jim.py — Опционально: распаковать все языки `.jim` из `data.df`

Распаковать все `.jim` из `work_ps2\data\files` в `work_ps2\all_jim`:

```cmd
python tools_ps2\ico_jim.py unpack-dir "work_ps2\data\files" "work_ps2\all_jim"
```

Собрать `.jim` из всех папок `work_ps2\all_jim` в `work_ps2\all_jim_packed` :

```cmd
python tools_ps2\ico_jim.py pack-dir "work_ps2\all_jim" "work_ps2\all_jim_packed"
```

## 4. ico_menu_sync.py — Общее меню

Это автоматический скрипт только для европейской версии игры, который собирает ваши готовые tm2-файлы из указанной папки и копирует их в 62 директории STGxxx.DF (которые лежат в work_ps2\all_df после распаковки `.DF` из раздела 2).

В STGxxx.DF содержатся файлы меню по пути files\text\menu_PAL_XX`:
`menu_PAL_01.tm2`, `menu_PAL_02.tm2`, `menu_PAL_03.tm2`, `menu_PAL_04.tm2`, `scei.tm2`.

Они одинаковы для всех всех 62-х STGxxx (стадий), кроме STGMEMORY.DF

Скопировать все английские PAL текстуры из "work_ps2\all_df\STG13A2.DF\files\text\menu_PAL_EG" в "work_ps2\menu" для изучения:

```cmd
python -c "import shutil; shutil.copytree(r'work_ps2\all_df\STG13A2.DF\files\text\menu_PAL_EG', r'work_ps2\menu')"
```

___

Скопировать tm2 из work_ps2\menu во все 62 папки стадий:

```cmd
python tools_ps2\ico_menu_sync.py copy "work_ps2\menu" "work_ps2\all_df"
```

## 5. ico_tm2.py — `.tm2` в `.png`

Распаковать оригинальные текстуры субтитров, меню и шрифта для изучения:

```cmd
python tools_ps2\ico_tm2.py unpack-dir "work_ps2\EG01\files" "work_ps2\EG01\files_png"
python tools_ps2\ico_tm2.py unpack-dir "work_ps2\EG02\files" "work_ps2\EG02\files_png"
python tools_ps2\ico_tm2.py unpack-dir "work_ps2\menu" "work_ps2\menu_png"
python tools_ps2\ico_tm2.py unpack-all "work_ps2\menu_common" "work_ps2\menu_common_png"
```

`unpack-dir` обрабатывает одну папку.  
`unpack-all` обходит также вложенные папки и сохраняет их структуру.

Редактируйте PNG, сохраняя палитру и прозрачность. При наличии mipmap рядом появятся `имя_mip1.png`, `имя_mip2.png` и т. д.  
User Space сохраняется в `имя.user.bin`.  
При сборке скрипт автоматически подхватывает эти соседние файлы.
`--alpha raw`: альфа без изменений (по умолчанию). `--alpha png`: удвоить 0-127, заменить 128 на 255; значения выше 128 вызывают ошибку.  
Если для точной сборки нужны дополнительные параметры TIM2 (например, версия 3 или RGB24-палитра), они сохраняются в `имя.json` и читаются автоматически.  
Несколько изображений одного TIM2: `имя.png`, `имя_pic1.png` и далее; mipmap каждого — `имя_pic1_mip1.png` и далее. JSON один на TIM2, User Space — отдельный `.user.bin` для каждого изображения.

___

Собрать PNG обратно в `.tm2`:

```cmd
python tools_ps2\ico_tm2.py pack-dir "work_ps2\EG01\files_png" "work_ps2\EG01\files_new"
python tools_ps2\ico_tm2.py pack-dir "work_ps2\EG02\files_png" "work_ps2\EG02\files_new"
python tools_ps2\ico_tm2.py pack-dir "work_ps2\menu_png" "work_ps2\menu_new"
python tools_ps2\ico_tm2.py pack-dir "work_ps2\menu_common_png\Font" "work_ps2\menu_common_new\Font"
python tools_ps2\ico_tm2.py pack-dir "work_ps2\menu_common_png\text" "work_ps2\menu_common_new\text"
```

## 6. ico_subtitles.py — субтитры из TXT в ICO PNG

`tools_ps2\ico_subtitles.py` создает текстуры субтитров из txt файла.

```cmd
python tools_ps2\ico_subtitles.py "work_ps2\text_rus.txt" "work_ps2\text_rus_png" --overwrite
```

`--overwrite` разрешает перезапись PNG. `--force` разрешает обрезание текста за границами холста; `overflow = shrink` вместо этого уменьшает размер шрифта.

Посмотреть системные шрифты:

```cmd
python tools_ps2\ico_subtitles.py --list-fonts
```

### Настройки в начале txt-файла

- `font` — имя системного шрифта (например, `Arial`) или путь относительно TXT: здесь `work_ps2\font\BalsamiqSans-Bold.ttf`.
- `font_size` допускает дробные значения через точку, например `17.5`.
- `font_scale_x` задаёт ширину букв в процентах.
- При `center` параметры `margin_x` и `margin_y` сдвигают текст от центра: положительные значения вправо и вниз, отрицательные — влево и вверх. `0` оставляет текст по центру.
- `line_spacing` — расстояние между строками, от нуля.
- `letter_spacing` — дополнительное расстояние между буквами.
- При холсте `512×48` получается PNG `256×128`: скрипт сам разделяет надпись на две половины для игры.
- `debug_bounds = true` закрашивает крайние допустимые пиксели красной рамкой. Для финальной генерации задайте `false`.

Неуказанные настройки используют значения по умолчанию.

Список параметров на английском находится в начале `tools_ps2\ico_subtitles.py`.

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

## 7. ico_menu.py — меню из TXT

```cmd
python tools_ps2\ico_menu.py "work_ps2\menu\menu_RU\menu_PAL_01.txt" "work_ps2\menu\menu_RU\menu_PAL_01.png"
```

Настройки сверху общие для всех блоков. Настройки перед `text =` внутри `[имя]` переопределяют общие только для этой надписи.

`rect = X, Y, W, H` задает область надписи. Выравнивание и отступы действуют внутри нее.  
Все за границами области обрезается, что приведет к ошибке.  
`--overwrite` разрешает перезапись PNG. `--force` разрешает обрезание текста за границами холста; `overflow = shrink` вместо этого уменьшает размер шрифта.

`colors = 16` сохраняет индексированный 4-битный PNG.  
`colors = 256` — 8-битный.  
Палитра подбирается для всего нового изображения, прозрачность приводится к значениям для PS2.

Список параметров на английском находится в начале `tools_ps2/ico_menu.py`.
