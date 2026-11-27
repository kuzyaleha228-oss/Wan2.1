# -*- coding: utf-8 -*-
"""Рендер вертикального lyric-видео 1080x1920 (9:16) для «Тёплого льда».

Что внутри кадра:
  * фон-кадр с медленным наездом/панорамой (Ken Burns) и сменой кадров по секциям;
  * цветокор: тёмный teal/amber, виньетка, зерно, лёгкий bloom;
  * караоке-текст: слово, которое сейчас звучит, подсвечено янтарным;
  * плашка секции, прогресс-бар, титульная и финальная карточки;
  * пульс тёплого свечения от огибающей бита.

Кадры уходят в ffmpeg через pipe (rawvideo rgb24) — без гигабайтов PNG.

    python3 render.py                 # полное видео
    python3 render.py --from 40 --to 60 --out preview.mp4   # кусок
    python3 render.py --stills 12,55,170                     # PNG-кадры
"""
import argparse
import json
import os
import re
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageChops

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import content

W, H = 1080, 1920
FPS = 30
XFADE = 0.65

AMBER = (255, 178, 104)
AMBER_DEEP = (232, 132, 56)
INK = (12, 14, 18)
WHITE = (247, 246, 244)
DIM = (196, 202, 214)

FONT_DISPLAY = os.path.join(HERE, "fonts", "Unbounded.ttf")
FONT_TEXT = os.path.join(HERE, "fonts", "Montserrat.ttf")

_font_cache = {}


def font(path, size, variant):
    key = (path, size, variant)
    if key not in _font_cache:
        f = ImageFont.truetype(path, size)
        try:
            f.set_variation_by_name(variant)
        except Exception:
            pass
        _font_cache[key] = f
    return _font_cache[key]


def ease_in_out(t):
    t = min(max(t, 0.0), 1.0)
    return t * t * (3 - 2 * t)


def clamp01(x):
    return min(max(x, 0.0), 1.0)


# --------------------------------------------------------------- подготовка фона
def grade(img):
    """Тёмный киногрейд: приглушить, сдвинуть в холодный teal, тёплые света."""
    a = np.asarray(img.convert("RGB"), dtype=np.float32) / 255.0
    # лёгкая S-кривая
    a = a ** 1.06
    a = a * 0.92
    lum = a.mean(axis=2, keepdims=True)
    # тени в синеву, света в янтарь
    shadow = np.clip(1.0 - lum * 2.2, 0, 1)
    light = np.clip((lum - 0.45) * 2.0, 0, 1)
    a[..., 0] += -0.045 * shadow[..., 0] + 0.10 * light[..., 0]
    a[..., 1] += -0.010 * shadow[..., 0] + 0.045 * light[..., 0]
    a[..., 2] += 0.055 * shadow[..., 0] - 0.03 * light[..., 0]
    # насыщенность чуть ниже, контраст чуть выше
    m = a.mean(axis=2, keepdims=True)
    a = m + (a - m) * 1.06
    a = (a - 0.5) * 1.05 + 0.5
    return Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8))


def add_bloom(img, amount=0.34, radius=26):
    small = img.resize((img.width // 4, img.height // 4), Image.BILINEAR).filter(
        ImageFilter.GaussianBlur(radius / 4))
    bright = small.point(lambda v: max(0, v - 118) * 2)
    bright = bright.filter(ImageFilter.GaussianBlur(radius / 5))
    glow = bright.resize(img.size, Image.BILINEAR)
    return Image.blend(img, ImageChops.screen(img, glow), amount)


BG_SCALE = 1.18   # запас под наезд


def prepare_backgrounds(sections):
    """Готовим по кадру на изображение: апскейл с запасом + грейд + bloom."""
    cache = {}
    for sec in sections:
        name = sec["image"]
        if name in cache:
            continue
        path = None
        for ext in (".png", ".jpg", ".jpeg"):
            cand = os.path.join(HERE, "art", name + ext)
            if os.path.exists(cand):
                path = cand
                break
        if path is None:
            raise SystemExit(f"нет картинки для кадра {name} в art/")
        im = Image.open(path).convert("RGB")
        # cover-кроп под 9:16 с запасом BG_SCALE
        tw, th = int(W * BG_SCALE), int(H * BG_SCALE)
        r = max(tw / im.width, th / im.height)
        im = im.resize((int(im.width * r + 0.5), int(im.height * r + 0.5)), Image.LANCZOS)
        left = (im.width - tw) // 2
        top = int((im.height - th) * 0.30)
        im = im.crop((left, top, left + tw, top + th))
        im = grade(im)
        im = add_bloom(im)
        cache[name] = im
        print(f"  фон: {name} {im.size}")
    return cache


def make_vignette():
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    cx, cy = W / 2, H * 0.46
    r = np.sqrt(((x - cx) / (W * 0.72)) ** 2 + ((y - cy) / (H * 0.70)) ** 2)
    v = np.clip(1.06 - 0.42 * np.clip(r - 0.45, 0, 3) ** 1.5, 0.42, 1.0)
    v = np.dstack([v, v, v])
    return Image.fromarray((v * 255).astype(np.uint8))


def make_gradient_bottom():
    """Затемнение снизу, чтобы текст всегда читался."""
    y = np.arange(H, dtype=np.float32)[:, None]
    col = (np.clip((y / H - 0.30) / 0.70, 0, 1) ** 1.5 * 0.95)
    g = np.repeat(col, W, axis=1)
    im = Image.fromarray((g * 255).astype(np.uint8))
    return im


def make_glow(color=AMBER, size=(W // 4, H // 4), softness=18):
    """Мягкое радиальное свечение (используется как пульс на бит)."""
    w, h = size
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    cx, cy = w / 2, h * 0.74
    r = np.sqrt((x - cx) ** 2 + (y - cy) ** 2) / (w * 0.62)
    a = np.clip(1 - r, 0, 1) ** 2.2
    arr = np.zeros((h, w, 3), dtype=np.float32)
    for i in range(3):
        arr[..., i] = color[i] * a
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))


def make_grain_tiles(n=6):
    tiles = []
    for i in range(n):
        rng = np.random.default_rng(100 + i)
        a = rng.normal(0, 1, (H // 4, W // 4)).clip(-2.2, 2.2)
        # зерно ±3 значения: мягкое, но всё ещё кинематографичное и дешёвое по битрейту
        off = (a * 3.2).astype(np.int16)
        arr = np.stack([np.clip(128 + off, 0, 255)] * 3, axis=2).astype(np.uint8)
        im = Image.fromarray(arr).resize((W, H), Image.BILINEAR)
        tiles.append(im.filter(ImageFilter.GaussianBlur(0.6)))
    return tiles


# ---------------------------------------------------------------- подготовка текста
def split_words(text):
    return text.split()


def wrap_words(words, fnt, max_w, draw):
    lines, cur = [], []
    for w in words:
        trial = cur + [w]
        width = draw.textlength(" ".join(trial), font=fnt)
        if width > max_w and cur:
            lines.append(cur)
            cur = [w]
        else:
            cur = trial
    if cur:
        lines.append(cur)
    return lines


class Lyric:
    """Строка с разбивкой на слова и таймингом каждого слова."""

    def __init__(self, text, start, end):
        self.text = text
        self.start = start
        self.end = end
        self.words = split_words(text)
        weights = [max(2, len(w.strip(".,—!?"))) + 1.4 for w in self.words]
        total = sum(weights)
        self.times = []
        t = start
        for w, wt in zip(self.words, weights):
            d = (end - start) * wt / total
            self.times.append((t, t + d))
            t += d

    def word_state(self, t):
        """Список (слово, 0=ещё не звучало, 1=звучит, 2=прозвучало)."""
        out = []
        for w, (a, b) in zip(self.words, self.times):
            if t >= b:
                out.append((w, 2))
            elif t >= a:
                out.append((w, 1))
            else:
                out.append((w, 0))
        return out


def build_lyrics(tl):
    rows = []
    for sec in tl["sections"]:
        for ln in sec["lines"]:
            rows.append(Lyric(ln["text"], ln["start"], ln["end"]))
    return rows


def draw_tracked(draw, xy, text, fnt, fill, tracking=0.0, anchor_center=True):
    """Текст с межбуквенным интервалом (PIL не умеет из коробки)."""
    widths = [draw.textlength(ch, font=fnt) for ch in text]
    total = sum(widths) + tracking * (len(text) - 1)
    x, y = xy
    if anchor_center:
        x -= total / 2
    for ch, w in zip(text, widths):
        draw.text((x, y), ch, font=fnt, fill=fill)
        x += w + tracking
    return total


def text_shadow(draw, xy, text, fnt, fill, shadow=(0, 0, 0, 190), off=3):
    draw.text((xy[0] + off, xy[1] + off), text, font=fnt, fill=shadow)
    draw.text(xy, text, font=fnt, fill=fill)


# ---------------------------------------------------------------- кадр
class Renderer:
    def __init__(self, tl, bgs, envelope, audio_dur):
        self.tl = tl
        self.bgs = bgs
        self.sections = tl["sections"]
        self.lyrics = build_lyrics(tl)
        self.env = envelope
        self.total = tl["total"]
        self.audio_dur = audio_dur
        self.vignette = make_vignette()
        self.bottom = make_gradient_bottom()
        self.glow = make_glow()
        self.grain = make_grain_tiles()
        self.draw_probe = ImageDraw.Draw(Image.new("RGB", (8, 8)))
        self._plate_cache = {}

    # --- фон: выбор кадра + кроссфейд + движение камеры
    def background(self, t):
        idx = 0
        for i, s in enumerate(self.sections):
            if s["start"] <= t:
                idx = i
        sec = self.sections[idx]
        frame = self._bg_frame(sec, t)
        # кроссфейд с предыдущей секцией
        if idx > 0:
            prev = self.sections[idx - 1]
            if prev["image"] != sec["image"]:
                dt = t - sec["start"]
                if 0 <= dt < XFADE:
                    k = ease_in_out(dt / XFADE)
                    frame = Image.blend(self._bg_frame(prev, t, frozen_end=True), frame, k)
        return frame

    def _bg_frame(self, sec, t, frozen_end=False):
        img = self.bgs[sec["image"]]
        s0, s1 = sec["start"], max(sec["end"], sec["start"] + 1)
        p = clamp01((t - s0) / (s1 - s0))
        if frozen_end:
            p = 1.0
        # траектория наезда зависит от номера кадра, чтобы кадры не были «одинаковые»
        seed = abs(hash(sec["image"])) % 997 / 997.0
        z = 0.02 + 0.10 * p if seed < 0.5 else 0.12 - 0.10 * p
        z = max(0.0, z)
        cw = int(W * BG_SCALE * (1 - z))
        ch = int(H * BG_SCALE * (1 - z))
        max_l = BG_SCALE * W - cw
        max_t = BG_SCALE * H - ch
        cx = (0.35 + 0.30 * seed) * max_l + (0.05 * np.sin(t * 0.11)) * max_l * 0.5
        cy = (0.12 + 0.45 * (p if not frozen_end else 1.0)) * max_t
        cx = min(max(cx, 0), max_l)
        cy = min(max(cy, 0), max_t)
        box = (int(cx), int(cy), int(cx + cw), int(cy + ch))
        return img.crop(box).resize((W, H), Image.BILINEAR)

    # --- титульная и финальная карточки
    def title_alpha(self, t):
        if t > self.sections[0]["end"]:
            return 0.0
        return ease_in_out((t - 0.15) / 0.9) * (1 - ease_in_out((t - (self.sections[0]["end"] - 0.7)) / 0.7))

    def outro_alpha(self, t):
        last = self.sections[-1]
        t0 = last["lines"][-1]["end"] + 0.6
        if t < t0:
            return 0.0
        return ease_in_out((t - t0) / 1.2)

    def current_section(self, t):
        cur = self.sections[0]
        for s in self.sections:
            if s["start"] <= t:
                cur = s
        return cur

    def env_at(self, t):
        i = int(t * 60)
        if 0 <= i < len(self.env):
            return self.env[i]
        return 0.0

    def frame(self, t):
        base = self.background(t)

        # виньетка + низ под текст
        base = ImageChops.multiply(base, self.vignette)
        base = Image.composite(Image.new("RGB", (W, H), INK), base,
                               self.bottom.point(lambda v: v))
        # пульс на бит
        e = self.env_at(t)
        if e > 0.05:
            g = self.glow.resize((W, H), Image.BILINEAR)
            amt = int(38 * e)
            if amt:
                g = g.point(lambda v: min(255, v * amt // 100))
                base = ImageChops.add(base, g)
        # зерно
        base = ImageChops.add(base, self.grain[int(t * 8) % len(self.grain)], 1.0, -128)

        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)

        # --- титул
        ta = self.title_alpha(t)
        if ta > 0.01:
            self.draw_title(d, ta)

        # --- плашка секции
        sec = self.current_section(t)
        self.draw_section_label(d, sec, t)

        # --- текст песни
        if ta < 0.95:
            self.draw_lyric_plate(d, t)
            self.draw_lyrics(d, t)

        # --- финальная карточка
        oa = self.outro_alpha(t)
        if oa > 0.01:
            self.draw_outro(d, oa)

        # --- прогресс и подпись
        self.draw_progress(d, t)

        out = base.convert("RGBA")
        out.alpha_composite(layer)
        return out.convert("RGB")

    # ------------------------------------------------------------- элементы
    def draw_title(self, d, a):
        alpha = int(255 * a)
        f_big = font(FONT_DISPLAY, 92, "ExtraBold")
        f_sub = font(FONT_TEXT, 30, "Medium")
        y = 620 - int(18 * (1 - a))
        draw_tracked(d, (W / 2, y), content.TITLE, f_big, (255, 255, 255, alpha), tracking=2)
        # янтарная линия
        lw = int(300 * a)
        d.rectangle([W / 2 - lw / 2, y + 132, W / 2 + lw / 2, y + 135],
                    fill=(*AMBER, alpha))
        s = content.SUBTITLE.upper()
        draw_tracked(d, (W / 2, y + 172), s, f_sub, (*AMBER, int(alpha * 0.9)), tracking=4)
        draw_tracked(d, (W / 2, y + 218), content.ARTIST_LINE, f_sub,
                     (*DIM, int(alpha * 0.55)), tracking=3)

    def draw_section_label(self, d, sec, t):
        intro_done = t > self.sections[0]["end"]
        if not intro_done:
            return
        label = sec["label"].upper()
        fade = clamp01((t - self.sections[0]["end"]) / 0.8)
        d_alpha = int(255 * fade)
        f = font(FONT_TEXT, 24, "Bold")
        y = 176
        key = (label,)
        plate = self._plate_cache.get(key) if fade >= 1.0 else None
        probe_w = sum(self.draw_probe.textlength(ch, font=f) for ch in label) + 7 * (len(label) - 1)
        pad_x, pad_y = 26, 14
        box = [W / 2 - probe_w / 2 - pad_x, y - pad_y,
               W / 2 + probe_w / 2 + pad_x, y + 34 + pad_y]
        if plate is None:
            plate = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            pd = ImageDraw.Draw(plate)
            pd.rounded_rectangle(box, radius=22, fill=(8, 10, 14, int(d_alpha * 0.55)))
            if fade >= 1.0:
                self._plate_cache[key] = plate
        d._image.paste(plate, (0, 0), plate)
        draw_tracked(d, (W / 2, y), label, f, (*AMBER, int(d_alpha * 0.95)), tracking=7)

    def draw_lyric_plate(self, d, t):
        """Мягкая тёмная полоса под строками: текст читается на любом кадре."""
        if not any(ln.start - 0.30 <= t <= ln.end + 0.10 for ln in self.lyrics):
            return
        top, bot = 940, 1580
        steps = 64
        for i in range(steps):
            y = top + (bot - top) * i // steps
            k = i / (steps - 1)
            a = int(186 * (1 - abs(k - 0.5) * 2) ** 0.75)
            d.rectangle([0, y, W, y + (bot - top) // steps + 1],
                        fill=(6, 8, 12, a))

    def draw_lyrics(self, d, t):
        cur = None
        for i, ln in enumerate(self.lyrics):
            if ln.start - 0.25 <= t <= ln.end + 0.05:
                cur = (i, ln)
                break
        if cur is None:
            return
        i, ln = cur
        entered = clamp01((t - (ln.start - 0.25)) / 0.45)
        slide = int(14 * (1 - ease_in_out(entered)))
        alpha_line = int(255 * ease_in_out(entered))

        max_w = 940
        size, rows = 78, None
        for cand in (78, 72, 68, 64, 60, 56, 52):
            f = font(FONT_TEXT, cand, "Bold")
            rws = wrap_words(ln.words, f, max_w, self.draw_probe)
            size, rows = cand, rws
            if len(rws) <= 2:
                break
        f = font(FONT_TEXT, size, "Bold")
        line_h = int(size * 1.30)
        beat_bob = int(round(3 * self.env_at(t)))
        y0 = 1300 - (len(rows) - 1) * line_h + slide - beat_bob

        state = dict(zip([w for w in ln.words], [s for _, s in ln.word_state(t)]))
        # собираем отрисованные слова, чтобы центрировать каждую строку
        idx = 0
        for r, row in enumerate(rows):
            text_w = self.draw_probe.textlength(" ".join(row), font=f)
            x = (W - text_w) / 2
            y = y0 + r * line_h
            for w in row:
                st = state.get(w, 0)
                if st == 2:
                    col = (255, 255, 255, alpha_line)
                elif st == 1:
                    col = (*AMBER, alpha_line)
                else:
                    col = (214, 219, 228, int(alpha_line * 0.62))
                d.text((x + 2, y + 3), w, font=f, fill=(0, 0, 0, int(alpha_line * 0.55)))
                d.text((x, y), w, font=f, fill=col)
                x += self.draw_probe.textlength(w + " ", font=f)

        # следующая строка призраком
        if i + 1 < len(self.lyrics):
            nxt = self.lyrics[i + 1]
            gap = nxt.start - ln.end
            if 0 < gap < 2.2:
                a2 = int(70 * clamp01((1.4 - gap) / 0.9) * clamp01((t - ln.end + 0.9) / 0.6))
                if a2 > 4:
                    f2 = font(FONT_TEXT, 40, "Medium")
                    nrow = wrap_words(nxt.words, f2, 880, self.draw_probe)
                    yy = 1290 + (len(rows)) * line_h + 26
                    for k, rw in enumerate(nrow[:2]):
                        tw = self.draw_probe.textlength(" ".join(rw), font=f2)
                        d.text(((W - tw) / 2, yy + k * 54), " ".join(rw), font=f2,
                               fill=(*DIM, a2))

    def draw_outro(self, d, a):
        f_big = font(FONT_DISPLAY, 60, "Bold")
        f_sub = font(FONT_TEXT, 26, "Medium")
        alpha = int(255 * a)
        y = 760
        draw_tracked(d, (W / 2, y), content.TITLE, f_big, (255, 255, 255, alpha), tracking=2)
        d.rectangle([W / 2 - 120, y + 96, W / 2 + 120, y + 98], fill=(*AMBER, alpha))
        draw_tracked(d, (W / 2, y + 136), "COLD WARMTH · 140 BPM · Gm",
                     f_sub, (*DIM, int(alpha * 0.75)), tracking=3)
        draw_tracked(d, (W / 2, y + 184), "ТЕКСТ ДЛЯ SUNO",
                     f_sub, (*AMBER, int(alpha * 0.85)), tracking=5)

    def draw_progress(self, d, t):
        p = clamp01(t / self.audio_dur)
        d.rectangle([0, H - 5, W, H], fill=(255, 255, 255, 26))
        d.rectangle([0, H - 5, int(W * p), H], fill=(*AMBER, 210))
        # нижняя подпись
        f = font(FONT_TEXT, 21, "SemiBold")
        draw_tracked(d, (W / 2, H - 62), "ТЁПЛЫЙ ЛЁД", f, (255, 255, 255, 92), tracking=6)


# ---------------------------------------------------------------- SRT
def write_srt(tl, path):
    def ts(x):
        h = int(x // 3600)
        m = int(x % 3600 // 60)
        s = int(x % 60)
        ms = int((x % 1) * 1000)
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

    with open(path, "w", encoding="utf-8") as f:
        n = 1
        for sec in tl["sections"]:
            for ln in sec["lines"]:
                f.write(f"{n}\n{ts(ln['start'])} --> {ts(ln['end'])}\n{ln['text']}\n\n")
                n += 1


def find_ffmpeg():
    """ffmpeg: сначала системный (Termux/Android: pkg install ffmpeg),
    потом бандл из imageio-ffmpeg (Linux/macOS/Windows на десктопе)."""
    import shutil
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        from imageio_ffmpeg import get_ffmpeg_exe
        return get_ffmpeg_exe()
    except Exception:
        raise SystemExit(
            "Не найден ffmpeg.\n"
            "Android/Termux:  pkg install ffmpeg\n"
            "десктоп:         pip install imageio-ffmpeg")


def load_audio_duration(path):
    """Длительность без ffprobe: wave для wav, иначе считаем по ffmpeg."""
    import wave
    if path.lower().endswith(".wav"):
        with wave.open(path) as w:
            return w.getnframes() / w.getframerate()
    ff = find_ffmpeg()
    out = subprocess.run([ff, "-hide_banner", "-i", path], capture_output=True,
                         text=True).stderr
    m = re.search(r"Duration: (\d+):(\d+):(\d+\.\d+)", out)
    if not m:
        return None
    h, mi, sec = m.groups()
    return int(h) * 3600 + int(mi) * 60 + float(sec)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="t0", type=float, default=0.0)
    ap.add_argument("--to", dest="t1", type=float, default=None)
    ap.add_argument("--out", default=os.path.join(HERE, "teplyy_led_lyric.mp4"))
    ap.add_argument("--audio", default=None, help="свой трек (mp3/wav) вместо демо")
    ap.add_argument("--stills", default=None, help="секунды через запятую: только PNG")
    ap.add_argument("--crf", type=int, default=22)
    ap.add_argument("--scale", type=float, default=1.0, help="1.0 = 1080x1920")
    args = ap.parse_args()

    tl = json.load(open(os.path.join(HERE, "timeline.json"), encoding="utf-8"))
    env = json.load(open(os.path.join(HERE, "audio", "envelope.json")))
    audio = args.audio or os.path.join(HERE, "audio", "demo_beat.wav")
    audio_dur = load_audio_duration(audio) or tl["total"]

    t1 = args.t1 if args.t1 is not None else min(tl["total"], audio_dur)
    print("подготовка фонов…")
    bgs = prepare_backgrounds(tl["sections"])
    r = Renderer(tl, bgs, env, audio_dur)

    write_srt(tl, os.path.join(HERE, "lyrics.srt"))

    if args.stills:
        for s in args.stills.split(","):
            t = float(s)
            img = r.frame(t)
            p = os.path.join(HERE, "build", f"still_{int(t * 10):05d}.png")
            os.makedirs(os.path.dirname(p), exist_ok=True)
            img.save(p)
            print("кадр:", p)
        return

    ff = find_ffmpeg()
    n = int(round((t1 - args.t0) * FPS))
    cmd = [ff, "-hide_banner", "-loglevel", "error", "-y",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
           "-i", "-",
           "-ss", f"{args.t0:.3f}", "-t", f"{t1 - args.t0:.3f}", "-i", audio,
           "-filter_complex", "[1:a]loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[a]",
           "-map", "0:v", "-map", "[a]",
           "-vf", f"scale={int(W * args.scale)}:{int(H * args.scale)}:flags=bicubic",
           "-c:v", "libx264", "-preset", "medium", "-crf", str(args.crf),
           "-pix_fmt", "yuv420p", "-profile:v", "high", "-level", "4.1",
           "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-shortest",
           "-movflags", "+faststart", args.out]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    print(f"рендер {n} кадров -> {args.out}")
    step = max(1, n // 20)
    for i in range(n):
        t = args.t0 + i / FPS
        proc.stdin.write(r.frame(t).tobytes())
        if i % step == 0:
            print(f"  {i / n * 100:5.1f}%  t={t:6.1f}c", flush=True)
    proc.stdin.close()
    proc.wait()
    print("готово:", args.out, os.path.getsize(args.out) // 1024, "КБ")


if __name__ == "__main__":
    main()
