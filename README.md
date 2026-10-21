# ICO (PAL): Краткая инструкция

## Sub creator

Создать PNG субтитров из `work\text_rus.txt`:

```cmd
python tools\ico_subtitles.py "work\text_rus.txt" "work\text_rus_png" --overwrite
```

Каждый блок `[XXX.png]` создает отдельную текстуру. Формат TXT и параметры запуска описаны в разделе 6. Созданные PNG используются в «Сборке обратно» ниже.

## Распаковка

1. Распаковать `data.df` в `work\data`

```cmd
python tools\ico_archive.py unpack "..\EXT\Dfdatas\data.df" "work\data"
```

2. Распаковать все `.DF` из `work\data\files`:

```cmd
python tools\ico_nested_df.py unpack-dir "work\data\files" "work\all_df"
```

3. Распаковать `data_EG01` и `data_EG02` в `work\EG01` и в `work\EG02`:

```cmd
python tools\ico_jim.py unpack "work\all_df\OTHERS1.DF\files\text\data_EG01.jim" "work\EG01"
python tools\ico_jim.py unpack "work\all_df\OTHERS1.DF\files\text\data_EG02.jim" "work\EG02"
```

4. Скопировать файлы шрифта и меню запуска из COMMON.DF в "work\menu_common":

```cmd
python -c "import shutil; shutil.copytree(r'work\all_df\COMMON.DF\files\Font', r'work\menu_common\Font')"
python -c "import shutil; shutil.copytree(r'work\all_df\COMMON.DF\files\text', r'work\menu_common\text')"
```

4. Скопировать все английские PAL текстуры из "work\all_df\STG13A2.DF\files\text\menu_PAL_EG" в "work\menu" для перевода:

```cmd
python -c "import shutil; shutil.copytree(r'work\all_df\STG13A2.DF\files\text\menu_PAL_EG', r'work\menu')"
```

5. Конвертировать `.tm2` в `.png`:

```cmd
python tools\ico_tm2.py unpack-dir "work\EG01\files" "work\EG01\files_png"
python tools\ico_tm2.py unpack-dir "work\EG02\files" "work\EG02\files_png"
python tools\ico_tm2.py unpack-dir "work\menu" "work\menu_png"
python tools\ico_tm2.py unpack-all "work\menu_common" "work\menu_common_png"
```

___

## Сборка обратно

1. Собрать PNG субтитров, созданные `ico_subtitles.py` в `work\text_rus_png`, в `work\text_rus_tm2`. Затем собрать PNG меню и шрифта:

```cmd
python tools\ico_tm2.py pack-dir "work\text_rus_png" "work\text_rus_tm2"
python tools\ico_tm2.py pack-dir "work\menu_png" "work\menu_new"
python tools\ico_tm2.py pack-dir "work\menu_common_png\Font" "work\menu_common_new\Font"
python tools\ico_tm2.py pack-dir "work\menu_common_png\text" "work\menu_common_new\text"
```

2. Вернуть текстуры шрифта и меню запуска с заменой исходных `.tm2`:

```cmd
copy /Y "work\menu_common_new\Font\*.tm2" "work\all_df\COMMON.DF\files\Font\"
copy /Y "work\menu_common_new\text\*.tm2" "work\all_df\COMMON.DF\files\text\"
```

3. Скопировать собранное английское меню во все 62 стадии:

```cmd
python tools\ico_menu_sync.py copy "work\menu_new" "work\all_df"
```

4. Скопировать созданные TM2 с заменой: в EG01 — только 35 разрешенных номеров, в EG02 — все, кроме 38 неиспользуемых. Копируются только файлы, имеющиеся в `work\text_rus_tm2`; остальные исходные текстуры сохраняются. Затем собрать `.jim` и обновить обе копии:

```cmd
python -c "from pathlib import Path; import shutil; allowed=set('000 001 002 004 005 006 007 008 010 011 012 013 019 025 026 027 034 035 036 037 038 043 088 093 096 097 098 099 100 104 105 106 109 110 111'.split()); [shutil.copy2(p, Path(r'work\EG01\files') / p.name) for p in Path(r'work\text_rus_tm2').glob('*.tm2') if p.stem in allowed]"
python -c "from pathlib import Path; import shutil; unused=set('003 014 015 017 018 022 023 024 028 030 033 039 040 041 042 044 051 073 075 078 080 082 084 085 087 089 090 092 094 095 101 102 103 107 108 113 114 115'.split()); [shutil.copy2(p, Path(r'work\EG02\files') / p.name) for p in Path(r'work\text_rus_tm2').glob('*.tm2') if p.stem not in unused]"
python tools\ico_jim.py pack "work\EG01" "work\data_EG01.jim"
python tools\ico_jim.py pack "work\EG02" "work\data_EG02.jim"
copy /Y "work\data_EG01.jim" "work\all_df\OTHERS1.DF\files\text\"
copy /Y "work\data_EG02.jim" "work\all_df\OTHERS1.DF\files\text\"
copy /Y "work\data_EG01.jim" "work\data\files\"
copy /Y "work\data_EG02.jim" "work\data\files\"
```

5. Собрать все `.DF` и скопировать их в `work\data\files` с заменой:

```cmd
python tools\ico_nested_df.py pack-dir "work\all_df" "work\all_df_packed"
copy /Y "work\all_df_packed\*.DF" "work\data\files\"
```

6. Собрать итоговый `data_new.df`:

```cmd
python tools\ico_archive.py pack "work\data" "work\data_new.df"
```

# ICO (PAL): Подробная распаковка и сборка

## 1. `data.df`

Распаковать `data.df` в `work\data`

```cmd
python tools\ico_archive.py unpack "..\EXT\Dfdatas\data.df" "work\data"
```

В архиве PAL 193 записи, но 192 разных имени: две одинаковые записи `24_2.int` имеют одинаковое содержимое. На диске будет один `24_2.int`; при сборке он попадёт в обе записи.  
`manifest.json` и `layout` хранится вместе с папкой `files`.

___

Собрать `data_new.df` из папки `work\data`:

```cmd
python tools\ico_archive.py pack "work\data" "work\data_new.df"
```

## 2. Вложенные `.DF`

Распаковать все `.DF` из `work\data\files`:

```cmd
python tools\ico_nested_df.py unpack-dir "work\data\files" "work\all_df"
```

Каждый `.DF` получит свою папку, например `work\all_df\OTHERS1.DF\files`.  
Файлы внутри сохраняют исходные имена и пути. Одинаковые записи с одинаковым содержимым также представлены одним файлом.  
Список архивов хранится в `work\all_df\manifest.json`;  
в каждой папке архива есть собственные `manifest.json` и `layout\header.bin`.

___

Собрать `.DF` из всех папок `work\all_df` в `work\all_df_packed`:

```cmd
python tools\ico_nested_df.py pack-dir "work\all_df" "work\all_df_packed"
```

___

Чтобы включить собранные/измененные `.DF` в основной архив `data.df`, скопируйте собранные файлы в `work\data` под теми же именами и соберите основной архив `data_new.df` из конца раздела 1.

## 2.5. Опционально: Распаковать один `OTHERS1.DF` в `work\OTHERS1`

Распаковать один `OTHERS1.DF` в `work\OTHERS1`:

```cmd
python tools\ico_nested_df.py unpack "work\data\files\OTHERS1.DF" "work\OTHERS1"
```

Собрать `OTHERS1_new.DF` из папки `work\OTHERS1`:

```cmd
python tools\ico_nested_df.py pack "work\OTHERS1" "work\OTHERS1_new.DF"
```

## 3. Субтитры `.jim`

Файлы текстур субтитров содержаться в  
`work\all_df\OTHERS1.DF\files\text`

В этой инструкции мы будем распаковывать вот эти английские субтитры:

- `data_EG01.jim` — содержит все обычные субтитры на английском и субтитры с рунами;
- `data_EG02.jim` — содержит все обычные субтитры на английском и субтитры для новой игры с расшифрованными рунами.

Для распаковки/запаковки других языков делайте по аналогии, либо по разделу 3.5.

Распаковать два файла в `work\EG01` и в `work\EG02`:

```cmd
python tools\ico_jim.py unpack "work\all_df\OTHERS1.DF\files\text\data_EG01.jim" "work\EG01"
python tools\ico_jim.py unpack "work\all_df\OTHERS1.DF\files\text\data_EG02.jim" "work\EG02"
```

___

Собрать `work\EG01` и `work\EG02` в `work\data_EG01.jim` и в `work\data_EG02.jim`:

```cmd
python tools\ico_jim.py pack "work\EG01" "work\data_EG01.jim"
python tools\ico_jim.py pack "work\EG02" "work\data_EG02.jim"
```

___

Чтобы включить собранные/измененные `.jim` во вложенные `.DF`, скопируйте собранные файлы в `work\all_df\OTHERS1.DF\files\text` под теми же именами и соберите все `.DF` из всех папок из раздела 2, либо для одного OTHERS1.DF из раздела 2.5.  
Для создания основного архива `data_new.df` с собранными/измененными `.DF` читайте конец раздела 2.

## 3.5. Опционально: распаковать все языки `.jim` в `all_df`

Распаковать все из `work\all_df\OTHERS1.DF\files\text` в `work\all_jim`:

```cmd
python tools\ico_jim.py unpack-dir "work\all_df\OTHERS1.DF\files\text" "work\all_jim"
```

Собрать `.jim` из всех папок `work\all_jim` в `work\all_jim_packed` :

```cmd
python tools\ico_jim.py pack-dir "work\all_jim" "work\all_jim_packed"
```

## 4. Шрифт и меню запуска из COMMON.DF

После распаковки всех `.DF` из раздела 2 в папке COMMON.DF содержатся:
- `font.tm2` - шрифт
- `exp.tm2` и `title.tm2` - меню при запуске игры

Скопировать их из COMMON.DF в "work\menu_common" для перевода:

```cmd
python -c "import shutil; shutil.copytree(r'work\all_df\COMMON.DF\files\Font', r'work\menu_common\Font')"
python -c "import shutil; shutil.copytree(r'work\all_df\COMMON.DF\files\text', r'work\menu_common\text')"
```

Отредактируйте нужные `.tm2` в `work\menu_common` по разделу 5 и поместите их обратно в:  
work\all_df\COMMON.DF\files\Font  
work\all_df\COMMON.DF\files\text

___

Для сборки `COMMON.DF` следуйте разделу 2.

## 4.5. Общее меню

После распаковки `.DF` из раздела 2 общие файлы для меню лежат в `work\all_df\STGxxx.DF.

В STGxxx.DF содержатся файлы меню по пути files\text\menu_PAL_XX`:
`menu_PAL_01.tm2`, `menu_PAL_02.tm2`, `menu_PAL_03.tm2`, `menu_PAL_04.tm2`, `scei.tm2`.

Они одинаковы для всех всех 62-х STGxxx (стадий), кроме STGMEMORY.DF

___

Скопировать все английские PAL текстуры из "work\all_df\STG13A2.DF\files\text\menu_PAL_EG" в "work\menu" для перевода:

```cmd
python -c "import shutil; shutil.copytree(r'work\all_df\STG13A2.DF\files\text\menu_PAL_EG', r'work\menu')"
```

___

Отредактируйте нужные `.tm2` в `work\menu` по разделу 5. Проверить число копий, которые изменятся:

```cmd
python tools\ico_menu_sync.py check "work\menu" "work\all_df"
```

Скопировать эти пять файлов во все 62 папки стадий с помощью ico_menu_sync.py:

```cmd
python tools\ico_menu_sync.py copy "work\menu" "work\all_df"
```

___

Для сборки всех измененных `.DF` следуйте разделу 2.

## 5. `.tm2` в `.png`

Распаковать текстуры субтитров, меню и шрифта:

```cmd
python tools\ico_tm2.py unpack-dir "work\EG01\files" "work\EG01\files_png"
python tools\ico_tm2.py unpack-dir "work\EG02\files" "work\EG02\files_png"
python tools\ico_tm2.py unpack-dir "work\menu" "work\menu_png"
python tools\ico_tm2.py unpack-all "work\menu_common" "work\menu_common_png"
```

`unpack-dir` обрабатывает одну папку. `unpack-all` обходит также вложенные папки и сохраняет их структуру.

Редактируйте PNG, сохраняя палитру и прозрачность. При наличии mipmap рядом появятся `имя_mip1.png`, `имя_mip2.png` и т. д.  
User Space сохраняется в `имя.user.bin`.  
При сборке скрипт автоматически подхватывает эти соседние файлы.

___

Собрать измененные PNG обратно в `.tm2`:

```cmd
python tools\ico_tm2.py pack-dir "work\EG01\files_png" "work\EG01\files_new"
python tools\ico_tm2.py pack-dir "work\EG02\files_png" "work\EG02\files_new"
python tools\ico_tm2.py pack-dir "work\menu_png" "work\menu_new"
python tools\ico_tm2.py pack-dir "work\menu_common_png\Font" "work\menu_common_new\Font"
python tools\ico_tm2.py pack-dir "work\menu_common_png\text" "work\menu_common_new\text"
```

Верните собранные `.tm2` под исходными именами:

| Откуда | Куда |
| --- | --- |
| `work\EG01\files_new` | `work\EG01\files` |
| `work\EG02\files_new` | `work\EG02\files` |
| `work\menu_new` | `work\menu` |
| `work\menu_common_new\Font` | `work\all_df\COMMON.DF\files\Font` |
| `work\menu_common_new\text` | `work\all_df\COMMON.DF\files\text` |

Затем соберите субтитры по разделу 3, скопируйте общее меню по разделу 4.5 и соберите `.DF` по разделу 2.

## 6. `.txt` в ICO `.png`

`tools\ico_subtitles.py` создает текстуры субтитров из txt файла. В `work\text.txt` настройки находятся перед первым блоком, затем идут имена PNG и текст:

```ini
canvas_width = 512
canvas_height = 48
debug_bounds = false

font = font/BalsamiqSans-Bold.ttf
font_size = 15
font_scale_x = 130
bold = true
italic = false

align = center
vertical_align = center
margin_x = 0
margin_y = 0
line_spacing = 2
letter_spacing = 0
overflow = error

[000.png] Комментарий к реплике
Принеси меч.

[001.png] Еще один комментарий
Не сердись на нас.
Так нужно ради блага деревни.
```

- `font` — имя системного шрифта (например, `Arial`) или путь относительно TXT: здесь `work\font\BalsamiqSans-Bold.ttf`.
- `font_size` допускает дробные значения через точку, например `17.5`; `font_scale_x` задаёт ширину букв в процентах.
- При `center` параметры `margin_x` и `margin_y` сдвигают текст от центра: положительные значения вправо и вниз, отрицательные — влево и вверх. `0` оставляет текст по центру.
- `line_spacing` — расстояние между строками, от нуля; `letter_spacing` — дополнительное расстояние между буквами.
- При холсте `512×48` получается PNG `256×128`: скрипт сам разделяет надпись на две половины для игры.
- `debug_bounds = true` закрашивает крайние допустимые пиксели красной рамкой. Для финальной генерации задайте `false`.

Остальные параметры, включая цвет, обводку и свечение, перечислены в начале `tools\ico_subtitles.py`. Неуказанные настройки используют значения по умолчанию.

Создать или обновить PNG:

```cmd
python tools\ico_subtitles.py "work\text_rus.txt" "work\text_rus_png" --overwrite
```

`--overwrite` разрешает перезапись PNG. `--force` разрешает обрезание текста за границами холста; `overflow = shrink` вместо этого уменьшает размер шрифта.

Посмотреть системные шрифты:

```cmd
python tools\ico_subtitles.py --list-fonts
```

### Распределение переведённых субтитров

В EG01 копируются только эти 35 номеров:

```text
000 001 002 004 005 006 007 008 010 011 012 013 019 025 026 027 034 035 036 037 038 043 088 093 096 097 098 099 100 104 105 106 109 110 111
```

Эти 38 номеров не используются игрой; переведённые версии не копируются ни в EG01, ни в EG02:

```text
003 014 015 017 018 022 023 024 028 030 033 039 040 041 042 044 051 073 075 078 080 082 084 085 087 089 090 092 094 095 101 102 103 107 108 113 114 115
```

Эти 43 номера нельзя заменять переводом из EG02 в EG01:

```text
009 016 020 021 029 031 032 045 046 047 048 049 050 052 053 054 055 056 057 058 059 060 061 062 063 064 065 066 067 068 069 070 071 072 074 076 077 079 081 083 086 091 112
```

В EG02 копируются все созданные субтитры, кроме неиспользуемых.
