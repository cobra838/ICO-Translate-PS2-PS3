# ICO (PAL): распаковка и сборка

Команды запускаются из каталога `RUS` в `cmd.exe`. Каждый формат обрабатывается отдельным скриптом. `pack` принимает **только папку после `unpack` и путь нового архива**. Исходный архив при сборке не требуется.

## 1. `data.df`

```cmd
python tools\ico_archive.py unpack "..\EXT\Dfdatas\data.df" "work\data"
```

Файлы появятся в `work\data\files` под исходными именами, например `OTHERS1.DF` и `data_SP01.jim`. В архиве 193 записи, но 192 разных имени: две одинаковые записи `24_2.int` имеют одинаковое содержимое. На диске будет один `24_2.int`; при сборке он попадёт в обе записи. `manifest.json` и `layout` храните вместе с папкой `files`.

После правок собрать архив:

```cmd
python tools\ico_archive.py pack "work\data" "work\data_new.df"
```

## 2. Вложенные `.DF`

Распаковать все `.DF` из `work\data\files`:

```cmd
python tools\ico_nested_df.py unpack-dir "work\data\files" "work\all_df"
```

Каждый `.DF` получит свою папку, например `work\all_df\OTHERS1.DF\files`. Файлы внутри сохраняют исходные имена и пути. Одинаковые записи с одинаковым содержимым представлены одним файлом. Список архивов хранится в `work\all_df\manifest.json`; в каждой папке архива есть собственные `manifest.json` и `layout\header.bin`.

После правок собрать все `.DF`:

```cmd
python tools\ico_nested_df.py pack-dir "work\all_df" "work\all_df_packed"
```

Чтобы включить собранные `.DF` в `data.df`, скопируйте нужные файлы из `work\all_df_packed` в `work\data\files` под теми  именами и выполните `pack` из раздела 1.

Для одного `.DF`:

```cmd
python tools\ico_nested_df.py unpack "work\data\files\COMMON.DF" "work\common"
```

собрать:

```cmd
python tools\ico_nested_df.py pack "work\common" "work\COMMON_new.DF"
```


## 3. Языковые `.jim` из `all_df`

Внутри `OTHERS1.DF` находятся 10 языковых `.jim`. Распаковать все:

```cmd
python tools\ico_jim.py unpack-dir "work\all_df\OTHERS1.DF\files\text" "work\all_jim"
```

Каждый `.jim` получит отдельную папку, например `work\all_jim\data_SP01.jim\files`. После правок собрать все:

```cmd
python tools\ico_jim.py pack-dir "work\all_jim" "work\all_jim_packed"
```

Чтобы включить правки в `data.df`, скопируйте собранные `.jim` из `work\all_jim_packed` в `work\all_df\OTHERS1.DF\files\text` и в `work\data\files` под теми же именами. Затем соберите `.DF` командой из раздела 2, скопируйте `OTHERS1.DF` из `work\all_df_packed` в `work\data\files` и соберите `data.df` командой из раздела 1. PNG из HD мода сначала нужно преобразовать в TIM2.

Для одного `.jim`:

```cmd
python tools\ico_jim.py unpack "work\all_df\OTHERS1.DF\files\text\data_SP01.jim" "work\SP01"
python tools\ico_jim.py pack "work\SP01" "work\SP01_new.jim"
```

## Если размер перевода изменился

- Внутри `.DF` скрипт дополняет каждый файл нулями до кратности 16 байтам, пересчитывает размеры и смещения записей, затем сжимает `.DF` заново. Размер сжатого файла может измениться даже без правок.
- При сборке `data.df` скрипт обновляет размеры записей. Если новый файл не помещается в старое место, смещения пересчитываются с выравниванием по 2048 байт; итоговый `data.df` может вырасти. Для консоли затем потребуется пересобрать ISO.
- В языковом `.jim` каждая ячейка TIM2 имеет фиксированный размер 34816 байт. Изменённый `.tm2` должен помещаться в эту ячейку; больший файл скрипт отклонит. Исходный TIM2 занимает 33856 байт.

Каждый этап выполняется вручную. Скрипты не перезаписывают существующие результаты и не собирают ISO. Старый `tools\ico_df.py` сохранён.