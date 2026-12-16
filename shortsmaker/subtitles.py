"""Современные субтитры: короткие фразы, крупный жирный шрифт, подсветка текущего слова с «поп»-анимацией."""
from __future__ import annotations

import re
from pathlib import Path

# Цвета в ASS: &HAABBGGRR (AA=00 — непрозрачный)
def _ass_color(hex_rgb: str, alpha: int = 0) -> str:
    h = hex_rgb.lstrip("#")
    r, g, b = h[0:2], h[2:4], h[4:6]
    return f"&H{alpha:02X}{b}{g}{r}".upper()


PRESETS = {
    # Крупно, капсом, 2–3 слова, текущее слово жёлтое и «подпрыгивает» — классика вирусных шортсов
    "bold": dict(font="Montserrat Black", size=92, upper=True, max_words=3, max_chars=16,
                 base="#FFFFFF", active="#FFE600", dim_upcoming=False, pop=112, outline=7, shadow=4,
                 keep_punct=False),
    # Ещё крупнее, по 1–2 слова, кислотно-зелёный акцент — максимум динамики
    "neon": dict(font="Montserrat Black", size=104, upper=True, max_words=2, max_chars=13,
                 base="#FFFFFF", active="#39FF6A", dim_upcoming=False, pop=118, outline=8, shadow=5,
                 keep_punct=False),
    # Спокойнее: фраза целиком, сказанное — белым, ещё не сказанное — полупрозрачным, текущее — жёлтым
    "karaoke": dict(font="Montserrat ExtraBold", size=80, upper=False, max_words=6, max_chars=30,
                    base="#FFFFFF", active="#FFD400", dim_upcoming=True, pop=100, outline=6, shadow=3,
                    keep_punct=True),
    # По одному слову по центру, очень крупно — для быстрого монолога
    "single": dict(font="Montserrat Black", size=124, upper=True, max_words=1, max_chars=12,
                   base="#FFFFFF", active="#FFFFFF", dim_upcoming=False, pop=115, outline=9, shadow=5,
                   keep_punct=False),
}

STRIP_PUNCT = re.compile(r"^[\s\"'«»„“”(\[{—–\-…,.;:]+|[\s\"'«»„“”)\]}—–\-…,.;:]+$")
SENT_END = re.compile(r"[.!?…]$")


def _clean(word: str, preset: dict) -> str:
    w = word.strip().replace("{", "(").replace("}", ")").replace("\\", "/")
    if not preset["keep_punct"]:
        tail = "?" if w.endswith("?") else ("!" if w.endswith("!") else "")
        w = STRIP_PUNCT.sub("", w)
        w = w + tail if w else ""
    if preset["upper"]:
        w = w.upper()
    return w


def chunk_words(words: list[dict], preset: dict) -> list[list[dict]]:
    chunks, cur, chars = [], [], 0
    for w in words:
        text = _clean(w["w"], preset)
        if not text:
            continue
        item = {**w, "t": text}
        if cur:
            gap = w["s"] - cur[-1]["e"]
            prev_raw = cur[-1]["w"].strip()
            if (len(cur) >= preset["max_words"] or chars + 1 + len(text) > preset["max_chars"]
                    or gap > 0.45 or SENT_END.search(prev_raw)
                    or (prev_raw.endswith(",") and len(cur) >= 2)):
                chunks.append(cur)
                cur, chars = [], 0
        cur.append(item)
        chars += len(text) + (1 if chars else 0)
    if cur:
        chunks.append(cur)
    return chunks


def _ts(t: float) -> str:
    t = max(0.0, t)
    cs = int(round(t * 100))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _wrap_hook(text: str, width: int = 20) -> str:
    words, lines, cur = text.split(), [], ""
    for w in words:
        if cur and len(cur) + 1 + len(w) > width:
            lines.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    if cur:
        lines.append(cur)
    return r"\N".join(lines[:3])


def build_ass(words: list[dict], out_path: Path, style: str = "bold", layout: str = "crop",
              hook: str = "", duration: float = 60.0, hook_seconds: float = 3.2):
    p = PRESETS.get(style, PRESETS["bold"])
    W, H = 1080, 1920
    sub_y = 1190 if layout == "crop" else 1330
    hook_y = 260 if layout == "crop" else 330

    base_c = _ass_color(p["base"])
    act_c = _ass_color(p["active"])
    # ещё не произнесённые слова: полупрозрачные (karaoke) или обычные
    up_c = _ass_color("#9C9C9C") if p["dim_upcoming"] else base_c

    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0
ScaledBorderAndShadow: yes
YCbCr Matrix: TV.709

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Sub,{p['font']},{p['size']},{base_c},{base_c},&H00000000,&H64000000,0,0,0,0,100,100,1,0,1,{p['outline']},{p['shadow']},5,70,70,0,1
Style: Hook,Montserrat ExtraBold,64,&H00111111,&H00111111,&H00FFFFFF,&H00000000,0,0,0,0,100,100,0,0,3,16,0,8,80,80,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events = []
    if hook:
        he = min(hook_seconds, duration)
        events.append(
            f"Dialogue: 2,{_ts(0)},{_ts(he)},Hook,,0,0,0,,"
            f"{{\\an8\\pos({W // 2},{hook_y})\\fad(120,220)\\fscx85\\fscy85\\t(0,140,\\fscx100\\fscy100)}}"
            f"{_wrap_hook(hook.upper() if p['upper'] else hook)}"
        )

    chunks = chunk_words(words, p)
    for ci, ch in enumerate(chunks):
        nxt = chunks[ci + 1][0]["s"] if ci + 1 < len(chunks) else duration
        ch_end = min(ch[-1]["e"] + 0.4, nxt, duration)
        for i, w in enumerate(ch):
            ev_s = ch[0]["s"] if i == 0 else w["s"]
            ev_e = ch[i + 1]["s"] if i + 1 < len(ch) else ch_end
            if ev_e - ev_s < 0.03:
                continue
            parts = []
            for k, x in enumerate(ch):
                if k == i:
                    pop = p["pop"]
                    tag = f"{{\\1c{act_c}"
                    if pop != 100:
                        tag += f"\\fscx100\\fscy100\\t(0,80,\\fscx{pop}\\fscy{pop})"
                    parts.append(tag + "}" + x["t"])
                elif k < i:
                    parts.append(f"{{\\1c{base_c}\\fscx100\\fscy100}}" + x["t"])
                else:
                    parts.append(f"{{\\1c{up_c}\\fscx100\\fscy100}}" + x["t"])
            prefix = f"{{\\an5\\pos({W // 2},{sub_y})" + (r"\fad(70,0)" if i == 0 else "") + "}"
            events.append(f"Dialogue: 1,{_ts(ev_s)},{_ts(ev_e)},Sub,,0,0,0,,{prefix}" + " ".join(parts))

    out_path.write_text(header + "\n".join(events) + "\n", encoding="utf-8")
    return out_path
