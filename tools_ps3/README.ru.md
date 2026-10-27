# ICO PS3 CTXR

```cmd
python tools_ps3\ico_ctxr.py unpack "work\data_eg01_000.ctxr" "work\data_eg01_000.dds"
python tools_ps3\ico_ctxr.py pack "work\data_eg01_000.dds" "work\data_eg01_000_new.ctxr"
python tools_ps3\ico_ctxr.py unpack-dir "work\ctxr" "work\dds"
python tools_ps3\ico_ctxr.py unpack-all "work\ctxr" "work\dds_all"
python tools_ps3\ico_ctxr.py pack-dir "work\dds" "work\ctxr_packed"
```

PNG для просмотра:

```cmd
python tools_ps3\ico_ctxr.py unpack "work\data_eg01_000.ctxr" "work\data_eg01_000.png" --png
python tools_ps3\ico_ctxr.py unpack-dir "work\ctxr" "work\png" --png
python tools_ps3\ico_ctxr.py unpack-all "work\ctxr" "work\png_all" --png
```

- `--png`: распаковать основной уровень в PNG для просмотра вместо DDS. Альфа 128 превращается в 255; более высокие значения обрезаются. PNG предназначен для просмотра; для сборки нужен DDS Float.
- `--overwrite`: перезаписать существующие выходные файлы.
- `unpack-dir` и `pack-dir` обрабатывают файлы непосредственно в указанной папке.
- `unpack-all` находит CTXR рекурсивно и сохраняет структуру папок. Ошибки преобразования выводятся для каждого файла; обработка остальных продолжается.
- Формат DDS: **RGBA16_FLOAT**, все уровни mipmap находятся внутри одного DDS.
- RGB делится на 255. Для текстур A8 альфа делится на 128, значения выше 1 сохраняются. Текстуры D8 RGB непрозрачны и используют стандартный режим альфы DDS OPAQUE.
- Сохраняйте отредактированный DDS как RGBA16_FLOAT или RGBA32_FLOAT, сохраняя режим альфы straight или opaque. Оставьте нужные уровни mipmap: при сборке используются уровни из DDS.
- Без преобразования гаммы и автоматической генерации mipmap. При сборке изменённые значения каналов округляются до байтов CTXR.
- Поддерживаются A8R8G8B8 (`0x85`) и D8R8G8B8 (`0x9E`) с перестановкой пикселей (swizzle), а также линейный D8R8G8B8 (`0xBE`) с одним уровнем, включая заставки 1920x1080 и 1280x720. Другие варианты вызывают ошибку.
- При сборке режим альфы DDS OPAQUE выбирает D8 RGB: для размеров, равных степеням двойки, используется `0x9E`, для остальных — `0xBE`. Режим straight или unknown выбирает `0x85`.
- `pack` / `pack-dir --ctxr-format 85|9e|be`: явно выбрать формат CTXR, например если редактор удалил флаг DDS OPAQUE или у линейной RGB-текстуры размеры равны степеням двойки.

## TEXTURE_LOD

- При распаковке служебная метка записывается в DDS только при `TEXTURE_LOD=1` в исходном CTXR. При сборке флаг восстанавливается автоматически; без метки записывается `0`.
- `pack` / `pack-dir --texture-lod`: принудительно установить флаг в `1`, в том числе если редактор удалил метку. Для `pack-dir` применяется ко всем входным файлам.
- Метка занимает DDS `dwReserved1[0:3]` (смещение в файле `0x20`): `ICOL`, версия `1`, флаги `1` (целые числа little-endian). Редакторы могут удалять её при сохранении.

```cmd
python tools_ps3\ico_ctxr.py pack "work\fog1.dds" "work\fog1.ctxr" --texture-lod
```

У этих 34 исходных текстур установлен `TEXTURE_LOD=1`. Пути указаны относительно `PS3_GAME/USRDIR/ICO/ico`:

```text
bp_precache/object/sdf/enemy/anim/_ps3/fractal.ctxr
dfdatas/stg24a4d/object/sdf/st24a/texture/_ps3/fog1.ctxr
dfdatas/stg26b2/object/sdf/st26a/texture/_ps3/fog1.ctxr
dfdatas/stg4a2nd/object/sdf/st04b/texture/_ps3/solar_fractal.ctxr
dfdatas/stgend/object/sdf/home/_ps3/kuro.ctxr
dfdatas/stglog/object/sdf/st26a/texture/_ps3/fog1.ctxr
dfdatas/stgop2/object/sdf/st26a/texture/_ps3/fog1.ctxr
dfdatas/stgst00a/object/sdf/st00a/texture/_ps3/fractal_st00a.ctxr
dfdatas/stgst01b/object/sdf/st01b/texture/_ps3/st01b_fractal.ctxr
dfdatas/stgst02a/object/sdf/st02a/texture/_ps3/2a_fractal.ctxr
dfdatas/stgst02a/object/sdf/st02a/texture/_ps3/fog1.ctxr
dfdatas/stgst03t/object/sdf/st03t/texture/_ps3/fractal_3t.ctxr
dfdatas/stgst04a/object/sdf/st04b/texture/_ps3/solar_fractal.ctxr
dfdatas/stgst04b1/object/sdf/st04b/texture/_ps3/solar_fractal.ctxr
dfdatas/stgst04b2/object/sdf/st04b/texture/_ps3/solar_fractal.ctxr
dfdatas/stgst04l1/object/sdf/st04l/texture/_ps3/solar_fractal.ctxr
dfdatas/stgst04l2/object/sdf/st04l/texture/_ps3/solar_fractal.ctxr
dfdatas/stgst04l3/object/sdf/st04l/texture/_ps3/solar_fractal.ctxr
dfdatas/stgst05c/object/sdf/st04l/texture/_ps3/solar_fractal.ctxr
dfdatas/stgst05d/object/sdf/st04l/texture/_ps3/solar_fractal.ctxr
dfdatas/stgst05e/object/sdf/st04l/texture/_ps3/solar_fractal.ctxr
dfdatas/stgst06a/object/sdf/st06a/texture/_ps3/fractal_2.ctxr
dfdatas/stgst06a/object/sdf/st06a/texture/_ps3/taki_fog.ctxr
dfdatas/stgst13a/object/sdf/st13a/texture/_ps3/fog.ctxr
dfdatas/stgst13c/object/sdf/st13c/texture/_ps3/fog.ctxr
dfdatas/stgst13c/object/sdf/st13c/texture/_ps3/st13c_fractal.ctxr
dfdatas/stgst17a/object/sdf/st17a/texture/_ps3/fog1.ctxr
dfdatas/stgst17a/object/sdf/st17a/texture/_ps3/fractal_st00a.ctxr
dfdatas/stgst22a/object/sdf/st22a/texture/_ps3/kuro.ctxr
dfdatas/stgst24a/object/sdf/st24a/texture/_ps3/fog1.ctxr
dfdatas/stgst25a/object/sdf/st25a/texture/_ps3/st25a_fog1.ctxr
dfdatas/stgst26a/object/sdf/st26a/texture/_ps3/fog1.ctxr
dfdatas/stgstaff3/object/sdf/st13c/texture/_ps3/fog.ctxr
dfdatas/stgstaff3/object/sdf/st13c/texture/_ps3/st13c_fractal.ctxr
```

## Субтитры из TXT

```cmd
python tools_ps3\ico_subtitles.py "work_ps3\text_rus.txt" "work_ps3\text_rus_dds" --overwrite
python tools_ps3\ico_subtitles.py "work_ps3\text_rus.txt" "work_ps3\text_rus_png" --png --overwrite
```

- Используется отрисовка текста из `tools/ico_subtitles.py`.
- Блоки `[000.png]` и `[000.dds]` по умолчанию создают `000.dds`, а с `--png` — `000.png`.
- `canvas_width` и `canvas_height` задают полный размер текстуры; принимают любые положительные целые числа. Без разделения изображения и автоматического масштабирования шрифта. Можно создавать прозрачные DDS с размерами, не равными степеням двойки; их сборка в CTXR пока не поддерживается.
- DDS содержит полную цепочку mipmap, созданную фильтром BOX.  
`--mipmaps N` задаёт количество уровней, включая основной.  
`--mipmaps 1` оставляет только основной уровень.

- `--png`: основной уровень в PNG для просмотра.
- `--overwrite`: перезаписать результаты.
- `--force`: разрешить обрезание текста.
- `--font`
- `--font-size`: переопределить настройки TXT.
- `--list-fonts`: вывести список установленных шрифтов.
- Остальные настройки TXT работают так же, как в генераторе субтитров PS2.

## Меню из TXT

```cmd
python tools_ps3\ico_menu.py "work_ps3\menu\menu_RU\menu_PAL_01.txt"
python tools_ps3\ico_menu.py "work_ps3\menu\menu_RU\s3d_alert_uk.txt" --mipmaps 1
python tools_ps3\ico_menu.py "work_ps3\menu\menu_RU\menu_PAL_01.txt" --png --overwrite
python tools_ps3\ico_ctxr.py pack-dir "work_ps3\menu\menu_RU" "work_ps3\menu\ctxr_RU"
```

- Настройки TXT и отрисовка такие же, как в `tools/ico_menu.py`; результаты сохраняются рядом с TXT или в указанную выходную папку.
- DDS использует RGBA16_FLOAT с полной цепочкой mipmap, созданной фильтром BOX. `mipmaps = N` в TXT задаёт количество уровней, включая основной; `--mipmaps N` переопределяет его. Если не указано ни то ни другое, создаётся полная цепочка.
- В оригинале menu_PAL_01/02/03 и scei используют 11 уровней, menu_PAL_04 — 10, s3d_alert_uk — 1.
- `--png`: основной уровень в PNG. `--alpha N`: переопределить альфу из TXT. Альфа PNG 255 превращается в альфу DDS 1.0 и альфу CTXR 128.
- `--overwrite`: перезаписать результат. `--force`: разрешить обрезание текста.
