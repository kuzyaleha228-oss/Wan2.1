# «Тёплый лёд» — клип к треку

Вертикальный (9:16, 1080×1920) lyric-видео к тексту «Тёплый лёд»
(melodic trap / autotune, 140 BPM, Gm), который мы писали для Suno.

**Готовое видео:** `teplyy_led_lyric.mp4` — 3:55, H.264 + AAC, −14 LUFS.
**Только музыка (минус):** `audio/demo_beat.mp3` / `audio/demo_beat.wav`.
**Субтитры:** `lyrics.srt` (импортируются в Premiere/CapCut/YouTube).

## Что в кадре

| Приём | Как сделано |
|---|---|
| 6 кинокадров под сцены | `art/01_street … 06_sunrise` — туман и окно-маяк, изморозь, объятия, крыша, рука на стекле, рассвет |
| Движение камеры | Ken Burns: наезд + панорама, у каждого кадра своя траектория |
| Кроссфейды между кадрами | 0.65 с, только при смене изображения |
| Цветокор | teal-тени / янтарные света, S-кривая, виньетка, bloom, зерно 35 мм |
| Караоке-текст | слово, которое звучит сейчас — янтарное, прошедшие — белые, будущие — серые |
| Пульс на бит | нижнее тёплое свечение от огибающей микса |
| Плашка секции | ИНТРО / КУПЛЕТ / ПРЕДПРИПЕВ / ПРИПЕВ / БРИДЖ / АУТРО |
| Титул и финал | карточка с названием и финальная плашка |
| Прогресс | янтарная полоса по низу кадра |

## Пайплайн

```
content.py     текст, секции, гармония, BPM
   │
timeline.py → timeline.json     раскладка строк по сетке битов
   │
audio_render.py → audio/demo_beat.wav   минус: 808, кик, снейр, хэты, пианино, струнные
   │                     └→ audio/envelope.json   огибающая для пульса
   │
render.py → teplyy_led_lyric.mp4   кадры в ffmpeg через pipe (rawvideo)
                                  └→ lyrics.srt
```

## Запуск

```bash
cd projects/teplyy-led
python3 timeline.py                                  # пересчитать тайминги
python3 audio_render.py                              # минус (≈25 с)
python3 render.py                                    # видео (≈20 мин, 2 ядра)
python3 render.py --from 48 --to 60 --out cut.mp4    # кусок на пробу
python3 render.py --stills 1.2,55,232                # PNG-кадры в build/
```

Зависимости: `numpy pillow scipy imageio-ffmpeg` (ffmpeg приходит вместе с
`imageio-ffmpeg`), шрифты `Unbounded` и `Montserrat` (OFL) лежат в `fonts/`.

## Когда трек из Suno готов

Suno отдаёт свой микс — вокал уже внутри. Достаточно положить файл и
перерендерить звук поверх готовой картинки:

```bash
python3 render.py --audio ~/Downloads/teplyy_led.mp3 \
                  --from 0 --to 235 \
                  --out teplyy_led_suno.mp4
```

Тайминги строк в `timeline.json` рассчитаны на 140 BPM и длину 3:55. Если
Suno споёт в другом темпе — поправь `BPM` и `SECTION_TYPES` (слов/сек) в
`content.py`, затем перезапусти `timeline.py`; картинка пересоберётся под
новую сетку.

## Файлы

```
art/           6 кадров 941×1672 (апскейл до 1274×2265 при рендере)
build/         временные кадры, бенчмарки, лог рендера
fonts/         Unbounded, Montserrat (variable, OFL)
audio/         demo_beat.wav/.mp3, envelope.json
content.py     текст и структура
timeline.py    сетка битов → timeline.json
audio_render.py  синтез минуса
render.py      сборка видео
```
