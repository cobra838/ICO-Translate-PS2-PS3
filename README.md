# ICO (PAL): распаковка и сборка

## 1. `data.df`

```cmd
python tools\ico_archive.py unpack "..\EXT\Dfdatas\data.df" "work\data"
```

Файлы появятся в `work\data\files` под исходными именами, например `OTHERS1.DF` и `data_SP01.jim`.  
В архиве PAL 193 записи, но 192 разных имени: две одинаковые записи `24_2.int` имеют одинаковое содержимое. На диске будет один `24_2.int`; при сборке он попадёт в обе записи.  
`manifest.json` и `layout` хранится вместе с папкой `files`.

Собрать архив:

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

Собрать все `.DF`:

```cmd
python tools\ico_nested_df.py pack-dir "work\all_df" "work\all_df_packed"
```

Для одного `.DF`:

```cmd
python tools\ico_nested_df.py unpack "work\data\files\COMMON.DF" "work\common"
```

собрать:

```cmd
python tools\ico_nested_df.py pack "work\common" "work\COMMON_new.DF"
```

Чтобы включить собранные `.DF` в `data.df`, скопируйте нужные файлы из `work\all_df_packed` в `work\data\files` под теми  именами и выполните `pack` из раздела 1.

## 3. Английские субтитры `.jim`

В `work\all_df\OTHERS1.DF\files\text` два файла: `data_EG01.jim` и `data_EG02.jim`.  
Распакуйте их по отдельности:

```cmd
python tools\ico_jim.py unpack "work\all_df\OTHERS1.DF\files\text\data_EG01.jim" "work\EG01"
python tools\ico_jim.py unpack "work\all_df\OTHERS1.DF\files\text\data_EG02.jim" "work\EG02"
```

После правок соберите оба файла:

```cmd
python tools\ico_jim.py pack "work\EG01" "work\data_EG01.jim"
python tools\ico_jim.py pack "work\EG02" "work\data_EG02.jim"
```

Полученные `.jim` скопируйте под исходными именами в `work\all_df\OTHERS1.DF\files\text` и `work\data\files`.  
Соберите `.DF` по разделу 2, скопируйте новый `OTHERS1.DF` из `work\all_df_packed` в `work\data\files`, затем соберите `data.df` по разделу 1.

## 3.5. Языковые `.jim` из `all_df`

Внутри `OTHERS1.DF` находятся 10 языковых `.jim`. Распаковать все:

```cmd
python tools\ico_jim.py unpack-dir "work\all_df\OTHERS1.DF\files\text" "work\all_jim"
```

Каждый `.jim` получит отдельную папку, например `work\all_jim\data_SP01.jim\files`. После правок собрать все:

```cmd
python tools\ico_jim.py pack-dir "work\all_jim" "work\all_jim_packed"
```

Для одного `.jim`:

```cmd
python tools\ico_jim.py unpack "work\all_df\OTHERS1.DF\files\text\data_SP01.jim" "work\SP01"
python tools\ico_jim.py pack "work\SP01" "work\SP01_new.jim"
```

Чтобы включить правки в `data.df`, скопируйте собранные `.jim` из `work\all_jim_packed` в `work\all_df\OTHERS1.DF\files\text` и в `work\data\files` под теми же именами.  
Затем соберите `.DF` командой из раздела 2, скопируйте `OTHERS1.DF` из `work\all_df_packed` в `work\data\files`  
Потом соберите `data.df` командой из раздела 1.

## 4. Английское меню во всех стадиях

После распаковки вложенных `.DF` из раздела 2 файлы меню лежат в `work\all_df\STGST00A.DF\files\text\menu_PAL_EG`: `menu_PAL_01.tm2`, `menu_PAL_02.tm2`, `menu_PAL_03.tm2`, `menu_PAL_04.tm2`, `scei.tm2`.

Скопировать английские текстуры в отдельную папку для перевода:

```cmd
python -c "import shutil; shutil.copytree(r'work\all_df\STGST00A.DF\files\text\menu_PAL_EG', r'work\menu')"
```

Отредактируйте нужные `.tm2` в `work\menu`. Проверить число копий, которые изменятся:

```cmd
python tools\ico_menu_sync.py check "work\menu" "work\all_df"
```

Скопировать эти пять файлов во все 62 папки стадий:

```cmd
python tools\ico_menu_sync.py copy "work\menu" "work\all_df"
```

Скрипт меняет только распакованные `.tm2`. После этого соберите `.DF` командой `pack-dir` из раздела 2.
