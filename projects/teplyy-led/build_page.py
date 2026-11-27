# -*- coding: utf-8 -*-
"""Сборка мобильной страницы проекта (docs/index.html).

Внутри: плееры с готовыми файлами, кнопки «скопировать» для промпта Suno
и текста с метатэгами, инструкция под CapCut на телефоне.
Запуск:  python3 build_page.py
"""
import html
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import content

OUT_DIR = os.path.join(HERE, "docs")
BRANCH = "arena/4380beb5-wan2-1"
RAW = ("https://raw.githubusercontent.com/kuzyaleha228-oss/Wan2.1/"
       + BRANCH.replace("/", "%2F") + "/projects/teplyy-led")

# файлы, которые копируются в docs/ рядом со страницей
ASSETS = ["teplyy_led_mobile.mp4", "teaser_16s.mp4", "cover.png",
          "card_4x5.png", "card_1x1.png", "teplyy-led-code.zip",
          os.path.join("audio", "demo_beat.mp3")]


def esc(s):
    return html.escape(s)


def main():
    import timeline as tl_mod
    tpath = os.path.join(HERE, "timeline.json")
    if not os.path.exists(tpath):
        with open(tpath, "w", encoding="utf-8") as f:   # считаем сразу
            json.dump(tl_mod.build(), f, ensure_ascii=False, indent=2)
        print("  timeline.json собран заново")
    tl = json.load(open(tpath, encoding="utf-8"))
    lyrics = content.suno_lyrics()
    os.makedirs(OUT_DIR, exist_ok=True)

    total = tl["total"]
    mins, secs = divmod(int(round(total)), 60)

    has = lambda rel: os.path.exists(os.path.join(HERE, rel))
    need = ('<div class="hint">Файла пока нет — собери его командой '
            '<code>{}</code></div>')

    mobile_block = (f'''
  <video controls playsinline preload="metadata" poster="cover.png">
    <source src="teplyy_led_mobile.mp4" type="video/mp4">
  </video>
  <div class="meta"><span><b>{mins}:{secs:02d}</b> · 720×1280 · 9:16</span><span>18 МБ</span></div>
  <a class="btn amber" href="teplyy_led_mobile.mp4" download>Скачать клип (18 МБ)</a>
  <a class="btn" href="{RAW}/teplyy_led_lyric.mp4" rel="noopener">Полное качество 1080×1920 (81 МБ)</a>'''
                   if has("teplyy_led_mobile.mp4") else
                   need.format("python3 render.py --scale 1.0"))

    teaser_block = (f'''
  <video controls playsinline preload="metadata" poster="cover.png">
    <source src="teaser_16s.mp4" type="video/mp4">
  </video>
  <div class="meta"><span><b>0:16</b> · припев + бридж</span><span>1.6 МБ</span></div>
  <a class="btn amber" href="teaser_16s.mp4" download>Скачать тизер</a>
  <a class="btn" href="demo_beat.mp3" download>Скачать минус (mp3)</a>'''
                   if has("teaser_16s.mp4") else
                   need.format("python3 render.py --from 46 --to 62"))

    cards_block = ('''
  <div class="hint">Обложка под пост и квадрат — с уже готовым титулом.</div>
  <a class="btn" href="card_4x5.png" download>Карточка 1080×1350</a>
  <a class="btn" href="card_1x1.png" download>Квадрат 1080×1080</a>'''
                  if has("card_4x5.png") else
                  need.format("python3 render.py --stills 1.6"))

    sections = "\n".join(
        f'<div class="row"><span>{esc(s["label"])}</span>'
        f'<span class="t">{int(s["start"]) // 60}:{int(s["start"]) % 60:02d}</span>'
        f'<span class="n">{len(s["lines"])} строк</span></div>'
        for s in tl["sections"]
    )

    page = f"""<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="#0b0e13">
<title>Тёплый лёд — клип и промпт для Suno</title>
<style>
  :root {{
    --bg: #0b0e13; --card: #141922; --ink: #f2f4f8; --dim: #9aa4b5;
    --amber: #ffb268; --line: #232a36;
  }}
  * {{ box-sizing: border-box; -webkit-tap-highlight-color: transparent; }}
  body {{
    margin: 0; background: var(--bg); color: var(--ink);
    font: 16px/1.5 -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    padding: 20px 16px 60px; max-width: 560px; margin-inline: auto;
    padding-bottom: max(60px, env(safe-area-inset-bottom));
  }}
  h1 {{ font-size: 30px; line-height: 1.1; margin: 6px 0 4px; letter-spacing: .5px; }}
  h1 span {{ color: var(--amber); }}
  .sub {{ color: var(--dim); font-size: 14px; margin: 0 0 20px; letter-spacing: 1px; text-transform: uppercase; }}
  h2 {{ font-size: 15px; text-transform: uppercase; letter-spacing: 1.4px;
        color: var(--amber); margin: 30px 0 10px; }}
  .card {{ background: var(--card); border: 1px solid var(--line); border-radius: 18px;
           padding: 14px; margin-bottom: 14px; }}
  video {{ width: 100%; border-radius: 12px; display: block; background: #000; }}
  .meta {{ display: flex; gap: 10px; flex-wrap: wrap; color: var(--dim);
           font-size: 13px; margin-top: 10px; }}
  .meta b {{ color: var(--ink); font-weight: 600; }}
  a.btn, button.btn {{
    display: inline-flex; align-items: center; justify-content: center; gap: 8px;
    padding: 13px 16px; border-radius: 14px; border: 1px solid var(--line);
    background: #1b2230; color: var(--ink); font-size: 15px; font-weight: 600;
    text-decoration: none; width: 100%; margin-top: 10px; cursor: pointer;
    font-family: inherit;
  }}
  a.btn.amber, button.btn.amber {{ background: var(--amber); color: #23160a; border-color: var(--amber); }}
  a.btn:active, button.btn:active {{ transform: scale(.985); opacity: .9; }}
  pre {{ background: #0f141c; border: 1px solid var(--line); border-radius: 14px;
         padding: 14px; overflow-x: auto; font-size: 13px; line-height: 1.55;
         white-space: pre-wrap; word-break: break-word; color: #dfe6f2; margin: 0; }}
  .row {{ display: flex; justify-content: space-between; padding: 9px 2px;
          border-bottom: 1px solid var(--line); font-size: 14px; }}
  .row:last-child {{ border-bottom: 0; }}
  .row .t {{ color: var(--amber); font-variant-numeric: tabular-nums; }}
  .row .n {{ color: var(--dim); font-size: 12px; }}
  ol {{ padding-left: 20px; margin: 0; }}
  ol li {{ margin-bottom: 9px; }}
  .hint {{ color: var(--dim); font-size: 13px; margin-top: 8px; }}
  .tag {{ display: inline-block; background: #1b2230; border-radius: 8px;
          padding: 2px 7px; font-size: 12px; color: var(--amber); margin: 2px 4px 2px 0; }}
  .toast {{ position: fixed; left: 50%; bottom: 24px; transform: translate(-50%, 20px);
            background: var(--amber); color: #23160a; padding: 11px 18px; border-radius: 12px;
            font-weight: 700; opacity: 0; transition: .25s; pointer-events: none; }}
  .toast.on {{ opacity: 1; transform: translate(-50%, 0); }}
</style>
</head>
<body>

<h1>Тёплый <span>лёд</span></h1>
<p class="sub">melodic trap · autotune · 140 BPM · Gm</p>

<div class="card">
  <video controls playsinline preload="metadata" poster="cover.png">
    <source src="teplyy_led_mobile.mp4" type="video/mp4">
  </video>
  <div class="meta"><span><b>{mins}:{secs:02d}</b> · 720×1280 · 9:16</span><span>18 МБ</span></div>
  <a class="btn amber" href="teplyy_led_mobile.mp4" download>Скачать клип (18 МБ)</a>
  <a class="btn" href="teplyy_led_lyric.mp4" download>Полное качество 1080×1920 (81 МБ)</a>
</div>

<h2>Тизер для Reels</h2>
<div class="card">{teaser_block}
</div>

<h2>1 · Промпт для Suno</h2>
<div class="card">
  <div class="hint">Style</div>
  <pre id="style">{esc(content.SUNO_STYLE)}</pre>
  <button class="btn" onclick="cp('style')">Скопировать Style</button>
  <div class="hint" style="margin-top:14px">Exclude styles</div>
  <pre id="excl">{esc(content.SUNO_EXCLUDE)}</pre>
  <button class="btn" onclick="cp('excl')">Скопировать Exclude</button>
</div>

<h2>2 · Текст с метатэгами</h2>
<div class="card">
  <div class="hint">
    <span class="tag">[Rap]</span><span class="tag">[Autotune]</span>
    <span class="tag">[Whispered]</span><span class="tag">[Build-up]</span>
    <span class="tag">[Spoken]</span><span class="tag">[Fade Out]</span>
  </div>
  <pre id="lyrics">{esc(lyrics)}</pre>
  <button class="btn amber" onclick="cp('lyrics')">Скопировать текст для Suno</button>
  <a class="btn" href="lyrics.txt" download>Скачать lyrics.txt</a>
</div>

<h2>3 · Наложить трек в CapCut</h2>
<div class="card">
  <ol>
    <li>Сгенерируй трек в Suno (Custom mode), скачай <b>аудио</b> в MP3.</li>
    <li>В CapCut: <b>Новый проект</b> → выбери скачанный клип
        (<code>teplyy_led_mobile.mp4</code>).</li>
    <li>В таймлайне нажми <b>+</b> → <b>Аудио</b> → <b>Из файлов</b> → выбери MP3 из Suno.</li>
    <li>Долгим нажатием на дорожку видео → <b>Громкость</b> → поставь <b>0</b>
        (демо-бит замолчит, останется только трек).</li>
    <li>Если трек длиннее клипа — подвинь видео или обрежь аудио;
        если короче — <b>Обрезать</b> видео по концу музыки.</li>
    <li><b>Экспорт</b> → 1080p, 30 fps. Готово.</li>
  </ol>
  <div class="hint">Тайминги текста рассчитаны на 140 BPM и 3:55.
    Если Suno споёт в другом темпе — сдвинь текст на глаз или напиши мне,
    пересоберу сетку.</div>
</div>

<h2>Карточки к посту</h2>
<div class="card">{cards_block}
</div>

<h2>Код для Python (Termux)</h2>
<div class="card">
  <div class="hint">Скрипты, кадры и шрифты одним архивом — 3.9 МБ.
    Распаковать в папку, затем <code>pip install numpy pillow scipy</code>.</div>
  <a class="btn amber" href="teplyy-led-code.zip" download>Скачать архив с кодом</a>
  <div class="hint" style="margin-top:10px">
    <b>Termux:</b> <code>pkg install python ffmpeg</code> →
    <code>pip install numpy pillow scipy</code> → распаковать архив в
    <code>~/teplyy-led</code> → <code>python3 timeline.py &amp;&amp;
    python3 audio_render.py &amp;&amp; python3 render.py</code>
  </div>
</div>

<h2>Структура трека</h2>
<div class="card">{sections}</div>

<div class="hint" style="margin-top:26px">
  Файлы проекта: <code>projects/teplyy-led/</code> ·
  кадры, минус и рендер собираются скриптами (<code>render.py</code>).
</div>

<div class="toast" id="toast">Скопировано</div>
<script>
function cp(id) {{
  const el = document.getElementById(id);
  const text = el.innerText;
  const done = () => {{
    const t = document.getElementById('toast');
    t.classList.add('on');
    setTimeout(() => t.classList.remove('on'), 1400);
  }};
  if (navigator.clipboard && window.isSecureContext) {{
    navigator.clipboard.writeText(text).then(done).catch(fallback);
  }} else {{ fallback(); }}
  function fallback() {{
    const ta = document.createElement('textarea');
    ta.value = text; ta.style.position = 'fixed'; ta.style.opacity = '0';
    document.body.appendChild(ta); ta.select();
    try {{ document.execCommand('copy'); done(); }} catch (e) {{ alert('Выдели текст вручную'); }}
    document.body.removeChild(ta);
  }}
}}
</script>
</body>
</html>
"""

    with open(os.path.join(OUT_DIR, "index.html"), "w", encoding="utf-8") as f:
        f.write(page)
    with open(os.path.join(OUT_DIR, "lyrics.txt"), "w", encoding="utf-8") as f:
        f.write(lyrics + "\n")

    import shutil
    for rel in ASSETS:
        src = os.path.join(HERE, rel)
        dst = os.path.join(OUT_DIR, os.path.basename(rel))
        if os.path.exists(src):
            shutil.copyfile(src, dst)
            print(f"  копия: {os.path.basename(rel)} "
                  f"({os.path.getsize(dst) // 1024} КБ)")
    print("готово:", os.path.join(OUT_DIR, "index.html"))


if __name__ == "__main__":
    main()
