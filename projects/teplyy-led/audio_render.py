# -*- coding: utf-8 -*-
"""Демо-инструментал «Тёплый лёд» — мелодичный трэп, 140 BPM, Gm.

Зачем: чтобы видео было смонтировано в ритм ещё до генерации в Suno
и чтобы сразу был слышен вайб (808, тёмное пианино, хэты).

Вокала здесь нет — это минус. Готовый трек из Suno кладётся поверх
видео тем же скриптом build_video.py (флаг --audio).

Схема сведения: отдельные шины -> фильтры/EQ -> сайдчейн саба от кика ->
сумма -> мастер-компрессия, низкий срез, воздух, лимитер.
"""
import json
import os
import sys
import wave

import numpy as np
from scipy.signal import butter, sosfilt, fftconvolve

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import content

SR = 44100
BEAT = 60.0 / content.BPM
BAR = BEAT * 4
RNG = np.random.default_rng(7)
NOTES = content.CHORDS


def mtof(m):
    return 440.0 * 2 ** ((m - 69) / 12)


def midi_of(freq):
    return int(round(69 + 12 * np.log2(freq / 440.0)))


# ------------------------------------------------------------------ шины
class Bus:
    """Стерео-шина фиксированной длины."""

    def __init__(self, dur):
        self.n = int(dur * SR) + SR
        self.x = np.zeros((self.n, 2), dtype=np.float32)

    def add(self, start, sig, gain=1.0, pan=0.0):
        i = int(round(start * SR))
        if i >= self.n or sig.size == 0:
            return
        sig = np.asarray(sig, dtype=np.float32)[:self.n - i]
        l = np.sqrt(0.5 * (1 - pan))
        r = np.sqrt(0.5 * (1 + pan))
        self.x[i:i + sig.size, 0] += sig * gain * l
        self.x[i:i + sig.size, 1] += sig * gain * r


def lowpass(x, f, order=2):
    sos = butter(order, f / (SR / 2), btype="low", output="sos")
    return sosfilt(sos, x, axis=0).astype(np.float32)


def highpass(x, f, order=2):
    sos = butter(order, f / (SR / 2), btype="high", output="sos")
    return sosfilt(sos, x, axis=0).astype(np.float32)


def bandpass(x, lo, hi, order=2):
    sos = butter(order, [lo / (SR / 2), hi / (SR / 2)], btype="band", output="sos")
    return sosfilt(sos, x, axis=0).astype(np.float32)


def shelf_high(x, f, gain_db, order=2):
    """Грубый хай-шелф: прибавляем отфильтрованную верхнюю часть."""
    hp = highpass(x, f, order)
    k = 10 ** (gain_db / 20) - 1
    return (x + hp * k).astype(np.float32)


def reverb(x, decay=1.0, mix=0.25, predelay=0.012, damp=5200):
    """Дешёвый ревер: свёртка с затухающим шумом (декоррелировано по каналам)."""
    n_ir = int(decay * SR)
    t = np.arange(n_ir) / SR
    ir = RNG.normal(0, 1, (n_ir, 2)) * np.exp(-t / (decay * 0.32))[:, None]
    ir = lowpass(ir.astype(np.float32), damp, 1)
    ir /= np.sqrt((ir ** 2).sum(axis=0, keepdims=True)) + 1e-9
    pd = int(predelay * SR)
    wet = np.zeros_like(x)
    for ch in range(2):
        buf = np.concatenate([np.zeros(pd, np.float32), x[:, ch]])
        conv = fftconvolve(buf, ir[:, ch])[:len(buf)]
        wet[:, ch] = conv[:x.shape[0]]
    return ((1 - mix) * x + mix * wet * 1.4).astype(np.float32)


def env_follow(x, attack=0.002, release=0.120):
    """Огибающая для сайдчейна (пик-детектор с разными атакой/спадом)."""
    a_att = np.exp(-1.0 / (attack * SR))
    a_rel = np.exp(-1.0 / (release * SR))
    peak = np.abs(x)
    env = np.empty_like(peak)
    prev = 0.0
    # быстрый проход по блокам для скорости: сэмпл за сэмплом на 10M — долго,
    # поэтому считаем по максимуму в окнах 64 сэмпла и растягиваем
    w = 64
    m = peak[: peak.shape[0] // w * w].reshape(-1, w).max(axis=1)
    out = np.empty(m.size, np.float32)
    for i, v in enumerate(m):
        coef = a_att if v > prev else a_rel
        prev = coef * prev + (1 - coef) * v
        out[i] = prev
    out = np.repeat(out, w)
    env[: out.size] = out
    env[out.size:] = out[-1] if out.size else 0
    return env


# ------------------------------------------------------------ инструменты
def kick(vel=1.0):
    n = int(0.40 * SR)
    t = np.arange(n) / SR
    f = 55 + 110 * np.exp(-t / 0.030)
    ph = 2 * np.pi * np.cumsum(f) / SR
    body = np.sin(ph) * np.exp(-t / 0.15)
    click = RNG.normal(0, 1, n) * np.exp(-t / 0.003) * 0.30
    return np.tanh((body + click) * 1.7) * 0.9 * vel


def snare(vel=1.0):
    n = int(0.26 * SR)
    t = np.arange(n) / SR
    noise = RNG.normal(0, 1, n)
    body = np.sin(2 * np.pi * 195 * t) * np.exp(-t / 0.055) * 0.55
    tone = np.sin(2 * np.pi * 330 * t) * np.exp(-t / 0.030) * 0.25
    return np.tanh((noise * np.exp(-t / 0.085) * 1.1 + body + tone) * 1.2) * 0.75 * vel


def clap(vel=1.0):
    n = int(0.30 * SR)
    t = np.arange(n) / SR
    out = np.zeros(n)
    for d, g in ((0.0, 0.55), (0.010, 0.7), (0.021, 0.85), (0.034, 1.0)):
        idx = np.where(t >= d)[0]
        if idx.size == 0:
            continue
        out[idx] += RNG.normal(0, 1, idx.size) * np.exp(-(t[idx] - d) / 0.05) * g
    return np.tanh(out * 0.9) * 0.8 * vel


def hat(open_=False, vel=1.0):
    n = int((0.18 if open_ else 0.05) * SR)
    t = np.arange(n) / SR
    noise = RNG.normal(0, 1, n)
    hp = noise - np.convolve(noise, np.ones(7) / 7, mode="same")
    return hp * np.exp(-t / (0.070 if open_ else 0.011)) * 0.55 * vel


def bass808(midi, dur, vel=1.0):
    n = int(dur * SR)
    t = np.arange(n) / SR
    f0 = mtof(midi)
    f = f0 * (1 + 0.5 * np.exp(-t / 0.05))
    ph = 2 * np.pi * np.cumsum(f) / SR
    sig = np.tanh(np.sin(ph) * 2.0)
    e = np.clip(t / 0.006, 0, 1) * np.exp(-t / (dur * 0.6))
    return sig * e * vel


def piano(midi, vel=1.0, bright=0.55, dur=2.2):
    f0 = mtof(midi)
    n = int(dur * SR)
    t = np.arange(n) / SR
    sig = np.zeros(n)
    for k, amp, dec in ((1, 1.0, 1.4), (2, 0.34 * bright, 0.65),
                        (3, 0.15 * bright, 0.40), (4, 0.07 * bright, 0.26),
                        (5, 0.03, 0.16)):
        det = 1 + RNG.normal(0, 0.0005)
        sig += amp * np.sin(2 * np.pi * f0 * k * det * t) * np.exp(-t / dec)
    sig += RNG.normal(0, 1, n) * np.exp(-t / 0.005) * 0.06   # молоточек
    sig *= np.clip(t / 0.004, 0, 1)
    return (sig * 0.3 * vel).astype(np.float32)


def pad(midis, dur, vel=1.0):
    n = int(dur * SR)
    t = np.arange(n) / SR
    sig = np.zeros(n)
    for m in midis:
        f0 = mtof(m)
        for det in (0.9965, 1.0, 1.0035):
            sig += np.sin(2 * np.pi * f0 * det * t + RNG.uniform(0, 6.28))
        sig += 0.25 * np.sin(2 * np.pi * f0 * 2.005 * t)
    e = np.clip(t / 0.9, 0, 1) * np.clip((dur - t) / 1.3, 0, 1)
    sig *= (0.86 + 0.14 * np.sin(2 * np.pi * 0.13 * t)) * e
    return (sig / (len(midis) * 4.2) * vel).astype(np.float32)


def riser(dur, vel=1.0):
    n = int(dur * SR)
    t = np.arange(n) / SR
    noise = RNG.normal(0, 1, n)
    hi = noise - np.convolve(noise, np.ones(5) / 5, mode="same")
    lo = np.convolve(noise, np.ones(40) / 40, mode="same")
    x = np.clip(t / dur, 0, 1)
    return ((lo * (1 - x) + hi * x) * x ** 1.5 * 0.20 * vel).astype(np.float32)


def crackle(dur, vel=1.0):
    n = int(dur * SR)
    sig = RNG.normal(0, 1, n) * 0.010
    idx = RNG.integers(0, n, int(dur * 8))
    sig[idx] += RNG.normal(0, 1, idx.size) * 0.22
    return (sig * vel).astype(np.float32)


# --------------------------------------------------------------- аранжировка
def kind_of(label):
    return label.split()[0].lower()


def main():
    tl = json.load(open(os.path.join(HERE, "timeline.json"), encoding="utf-8"))
    total = tl["total"]
    dur = total + 1.5

    b_kick, b_sub, b_snare, b_hat = (Bus(dur) for _ in range(4))
    b_piano, b_pad, b_fx = Bus(dur), Bus(dur), Bus(dur)

    # атмосфера на весь трек
    b_fx.add(0.0, crackle(total), gain=0.6)
    b_fx.add(0.0, pad([NOTES[0]["root"], NOTES[0]["root"] * 2, NOTES[0]["root"] * 3],
                      BAR * 2.2), gain=0.55)

    bar_i = 0
    for sec in tl["sections"]:
        kind = kind_of(sec["label"])
        s0, s1 = sec["start"], sec["end"]
        nbars = int(round((s1 - s0) / BAR))
        chords = [NOTES[(bar_i + i) % 4] for i in range(nbars)]

        chorus = kind == "припев"
        bridge = kind == "бридж"
        drums = kind in ("куплет", "предприпев", "припев")
        quiet = kind in ("интро", "аутро")

        for i in range(nbars):
            ch, bt = chords[i], s0 + i * BAR

            # ---- пианино
            if chorus:
                arp = [ch["notes"][0] * 2, ch["notes"][2], ch["notes"][3], ch["notes"][2]]
                for j in range(8):
                    f = arp[j % 4] * (2 if j >= 4 else 1)
                    b_piano.add(bt + j * BEAT / 2, piano(midi_of(f), 0.8), gain=0.62, pan=-0.18)
            elif bridge:
                b_piano.add(bt, piano(midi_of(ch["notes"][0] * 2), 1.0), gain=0.8, pan=-0.12)
                b_piano.add(bt + 2 * BEAT, piano(midi_of(ch["notes"][2] * 2), 0.8), gain=0.7, pan=-0.12)
            elif quiet:
                b_piano.add(bt, piano(midi_of(ch["notes"][1] * 2), 0.95), gain=0.75, pan=-0.12)
            else:
                b_piano.add(bt, piano(midi_of(ch["notes"][0] * 2), 0.9), gain=0.6, pan=-0.15)
                b_piano.add(bt + 2.5 * BEAT, piano(midi_of(ch["notes"][3] * 2), 0.65), gain=0.42, pan=-0.15)

            # ---- струнные/пэд
            if kind in ("припев", "бридж", "интро", "аутро", "предприпев"):
                g = 0.62 if chorus else (0.46 if bridge else 0.34)
                b_pad.add(bt, pad(ch["notes"], BAR * 1.02), gain=g)

            if not drums:
                continue

            # ---- барабаны и бас
            kicks = [0.0, 2.5, 3.75] if chorus else [0.0, 2.75]
            for k in kicks:
                b_kick.add(bt + k * BEAT, kick(1.0 if chorus else 0.88), gain=0.95)
            # 808: корень аккорда, на такт, чуть короче такта
            b_sub.add(bt, bass808(midi_of(ch["root"]), BAR * 0.94), gain=0.75)

            for b in (1, 3):
                b_snare.add(bt + b * BEAT, snare(0.9), gain=0.46, pan=0.04)
                if chorus:
                    b_snare.add(bt + b * BEAT, clap(0.95), gain=0.30, pan=0.10)

            steps = 16 if (chorus or kind == "предприпев") else 8
            for j in range(steps):
                swing = 0.055 * BEAT if j % 2 else 0.0
                vel = 0.55 if j % 2 else 0.85
                b_hat.add(bt + j * (BAR / steps) + swing, hat(False, vel),
                          gain=0.30, pan=0.24)
                if chorus and j % 8 == 6:
                    b_hat.add(bt + j * (BAR / steps) + swing, hat(True, 0.7),
                              gain=0.22, pan=0.30)

        # райзер + снейр-ролл на выходе из предприпева
        if kind == "предприпев":
            b_fx.add(s1 - BAR, riser(BAR), gain=0.9)
            for j in range(8):
                b_snare.add(s1 - BAR + j * (BAR / 8), snare(0.34 + 0.06 * j), gain=0.34, pan=0.12)
        if bridge:
            b_fx.add(s1 - BEAT * 2, riser(BEAT * 2), gain=0.7)

        bar_i += nbars

    n_total = int(total * SR)

    # ------------------------------------------------------------- обработка
    # кик: убрать инфраниз, чуть «щелчка» сверху
    kick_x = highpass(b_kick.x, 32, 2)
    kick_x = shelf_high(kick_x, 2500, 3.0)

    # 808: только низ + гармоники для слышимости на телефонах
    sub_low = lowpass(b_sub.x, 130, 2)
    sub_mid = bandpass(np.tanh(b_sub.x * 2.6), 140, 420, 2)
    sub_x = sub_low * 1.0 + sub_mid * 0.55
    # сайдчейн от кика
    duck = env_follow(kick_x.mean(axis=1), 0.004, 0.13)
    duck = np.clip(duck / (duck.max() + 1e-9), 0, 1)
    sub_x *= (1 - 0.55 * duck)[:, None]

    # снейр/клэп: убрать низ, добавить тела и «хруста»
    snare_x = highpass(b_snare.x, 170, 2)
    snare_x = shelf_high(snare_x, 4200, 2.5)
    snare_x = lowpass(snare_x, 14000, 2)
    snare_x = reverb(snare_x, decay=0.7, mix=0.10)

    hat_x = highpass(b_hat.x, 6500, 2)
    hat_x = lowpass(hat_x, 16500, 2)

    # пианино: срез низа, немного воздуха, ревер
    piano_x = highpass(b_piano.x, 150, 2)
    piano_x = shelf_high(piano_x, 3000, 2.0)
    piano_x = reverb(piano_x, decay=1.3, mix=0.26)

    # пэд: середина, широкий ревер
    pad_x = highpass(b_pad.x, 180, 2)
    pad_x = lowpass(pad_x, 6500, 2)
    pad_x = reverb(pad_x, decay=1.8, mix=0.30)

    fx_x = b_fx.x

    # ---------------------------------------------------------------- сумма
    # баланс минуса: низ собран, середина (где сядет вокал) не задавлена
    master = (kick_x * 0.66 + sub_x * 0.34 + snare_x * 0.86 + hat_x * 0.66 +
              piano_x * 1.75 + pad_x * 0.62 + fx_x * 0.40)
    master = master[:n_total]

    # фейды
    fi = int(0.4 * SR)
    master[:fi] *= np.linspace(0, 1, fi)[:, None] ** 1.2
    fo = int(2.4 * SR)
    master[-fo:] *= np.linspace(1, 0, fo)[:, None] ** 1.5

    # мастер: срез низа, воздух, клей-компрессия, лимитер
    master = highpass(master, 26, 2)
    # тональная коррекция мастер-шины: убрать гул саба, вернуть тело и воздух
    master = master - 0.40 * lowpass(master, 48, 2)
    master = master + 0.55 * bandpass(master, 220, 900, 2)
    master = master + 0.35 * bandpass(master, 900, 3000, 2)
    master = shelf_high(master, 7000, 3.0)

    env_rms = env_follow(master.mean(axis=1), 0.010, 0.180)
    thr = np.percentile(env_rms, 80)
    gain = np.minimum(1.0, (thr / (env_rms + 1e-9)) ** 0.35)
    master *= gain[:, None]

    master = np.tanh(master * 1.15) / 1.15
    master *= 0.89 / (np.abs(master).max() + 1e-9)

    out_wav = os.path.join(HERE, "audio", "demo_beat.wav")
    os.makedirs(os.path.dirname(out_wav), exist_ok=True)
    pcm16 = (np.clip(master, -1, 1) * 32767).astype(np.int16)
    with wave.open(out_wav, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm16.tobytes())

    # огибающая для визуализации (60 точек/сек)
    fps_env = 60
    per = SR // fps_env
    mono = np.abs(master).mean(axis=1)[: (master.shape[0] // per) * per]
    mono = mono.reshape(-1, per).max(axis=1)
    mono = (mono / (mono.max() + 1e-9)).round(3)
    with open(os.path.join(HERE, "audio", "envelope.json"), "w") as f:
        json.dump(mono.tolist(), f)

    print(f"готово: {out_wav}  {master.shape[0] / SR:.2f} с, "
          f"пик {np.abs(master).max():.3f}, rms {np.sqrt((master ** 2).mean()):.3f}")


if __name__ == "__main__":
    main()
