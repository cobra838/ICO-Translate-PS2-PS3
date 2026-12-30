# Инструменты ICO PS3

Команды выполняются из корня репозитория.

## ico_ctxr.py

Преобразование CTXR ↔ DDS с сохранением альфы и всех уровней mipmap.

```cmd
python tools_ps3\ico_ctxr.py unpack "image.ctxr" "image.dds"
python tools_ps3\ico_ctxr.py pack "image.dds" "image_new.ctxr"
```

- `unpack-dir` — распаковать файлы из папки.
- `pack-dir` — собрать файлы из папки.
- `unpack-all` — распаковать с подпапками и сохранением путей.
- `--png` при извлечении — PNG основного уровня для просмотра вместо DDS.
- `--overwrite` — перезапись.
- `--texture-lod` при сборке — включить TEXTURE_LOD, если в DDS нет сохранённой отметки.
- `--ctxr-format 85|9e|be` при сборке — ARGB, непрозрачный RGB или непрозрачный линейный RGB.

## ico_menu.py

Создание DDS меню и субтитров из TXT.

```cmd
python tools_ps3\ico_menu.py "work_ps3\text_rus.txt" "work_build_ps3\text_rus_png" --overwrite --png
```

- `--png` — PNG вместо DDS.
- `--mipmaps N` — число уровней DDS, включая основной (по умолчанию полная цепочка).
- `--alpha N` — альфа 0–255.
- `--overwrite` — перезапись.
- `--force` — разрешить обрезание текста.
- `--export-txt FILE` — сохранить пересчитанный TXT вместо рендера.
- `--canvas-width W` — целевая ширина для экспорта TXT.
- `--canvas-height H` — целевая высота для экспорта TXT.
- `--auto-scale "PARAMETERS"` — параметры для пересчёта через запятую, вместе с целевой шириной и высотой.

Полученный DDS преобразуйте в CTXR командой `ico_ctxr.py pack`.

## Субтитры PS3

Текстура — 1024×128, игра выводит верхние 1024×96.

При `vertical_align = center` задайте `margin_y = -16`, чтобы центрировать текст в этой области.
