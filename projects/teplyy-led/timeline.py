# -*- coding: utf-8 -*-
"""Раскладка текста по битам -> timeline.json

Каждая строка получает старт/конец на сетке битов, секции всегда
начинаются с границы такта. Так бит, субтитры и склейки кадров
сходятся без ручной правки.
"""
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import content

BEAT = 60.0 / content.BPM
BAR = BEAT * 4
SNAP = BEAT / 2


def snap(t, grid=SNAP):
    return round(t / grid) * grid


def build():
    cursor = 0.0
    sections = []
    for stype, idx, image, gap_bars, lines in content.SECTIONS:
        meta = content.SECTION_TYPES[stype]
        wps = meta["wps"]
        # пауза перед секцией кратна такту
        cursor = snap(cursor, BAR)
        start = cursor + gap_bars * BAR

        items = []
        t = start
        for line in lines:
            words = line.replace("—", " ").split()
            dur = len(words) / wps + 0.45
            beats = max(2, math.ceil(dur / BEAT))
            if beats % 2:
                beats += 1
            end = t + beats * BEAT
            items.append(dict(text=line, start=t, end=end))
            t = end

        # секция заканчивается на границе такта: добавляем воздуха
        end = math.ceil(t / BAR) * BAR
        sections.append(dict(
            type=stype,
            label=f'{meta["label"]} {idx}' if idx else meta["label"],
            image=image,
            start=round(start, 4),
            end=round(end, 4),
            lines=[dict(text=i["text"], start=round(i["start"], 4),
                        end=round(i["end"], 4)) for i in items],
        ))
        cursor = end

    total = sections[-1]["end"]
    return dict(bpm=content.BPM, beat=round(BEAT, 6), total=round(total, 4),
                sections=sections)


if __name__ == "__main__":
    tl = build()
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "timeline.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(tl, f, ensure_ascii=False, indent=2)
    print(f"секций: {len(tl['sections'])}  длительность: "
          f"{tl['total']:.1f} c ({int(tl['total'] // 60)}:"
          f"{tl['total'] % 60:04.1f})  тактов: {tl['total'] / (tl['beat'] * 4):.0f}")
    for s in tl["sections"]:
        print(f"  {s['start']:6.2f} - {s['end']:6.2f}  {s['label']:<14} "
              f"{s['image']}  строк: {len(s['lines'])}")
