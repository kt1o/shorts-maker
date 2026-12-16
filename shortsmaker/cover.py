"""Яркие обложки 1080×1920: лучший кадр + сочные цвета + крупный текст с акцентным словом."""
from __future__ import annotations

import os
import re
from pathlib import Path

os.environ.setdefault("OPENCV_LOG_LEVEL", "ERROR")
import cv2  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont  # noqa: E402

from .utils import FONTS_DIR  # noqa: E402

W, H = 1080, 1920
YELLOW, PINK, WHITE, BLACK = (255, 230, 0), (255, 46, 99), (255, 255, 255), (0, 0, 0)
# варианты оформления — чередуются между роликами, чтобы лента канала не выглядела однообразно
VARIANTS = [
    {"accent": "color", "color": YELLOW},
    {"accent": "box", "color": PINK, "box_text": WHITE},
    {"accent": "box", "color": YELLOW, "box_text": BLACK},
    {"accent": "color", "color": (57, 255, 106)},
]


# ================================================================ кадр

def _grab(cap, t: float):
    cap.set(cv2.CAP_PROP_POS_MSEC, max(0.0, t) * 1000)
    ok, fr = cap.read()
    return fr if ok else None


def _score(frame, faces) -> float:
    g = cv2.cvtColor(cv2.resize(frame, (480, 270)), cv2.COLOR_BGR2GRAY)
    sharp = min(1.0, cv2.Laplacian(g, cv2.CV_64F).var() / 600)
    bright = g.mean() / 255
    b, gch, r = [c.astype(float) for c in cv2.split(cv2.resize(frame, (240, 135)))]
    rg, yb = np.abs(r - gch), np.abs(0.5 * (r + gch) - b)
    colorful = min(1.0, (np.sqrt(rg.std() ** 2 + yb.std() ** 2) + 0.3 * np.sqrt(rg.mean() ** 2 + yb.mean() ** 2)) / 70)
    face = 0.0
    if faces:
        f = max(faces, key=lambda x: x[2] * x[3])
        face = min(1.0, f[2] * 6) * f[4]  # крупное уверенное лицо — лучшая обложка
    exposure = 1 - min(1.0, abs(bright - 0.5) * 2.2)
    return 0.35 * sharp + 0.30 * face + 0.20 * colorful + 0.15 * exposure


def best_frame(video: Path, times: list[float]) -> tuple[np.ndarray, list, float]:
    from .reframe import FaceDetector
    det = FaceDetector()
    cap = cv2.VideoCapture(str(video))
    best = (None, [], -1.0, 0.0)
    for t in times:
        fr = _grab(cap, t)
        if fr is None:
            continue
        faces = det.detect(fr)
        sc = _score(fr, faces)
        if sc > best[2]:
            best = (fr, faces, sc, t)
    cap.release()
    if best[0] is None:
        raise RuntimeError("не удалось прочитать кадры")
    return best[0], best[1], best[3]


def candidate_times(spans: list[list[float]], n: int = 14) -> list[float]:
    total = sum(b - a for a, b in spans)
    out = []
    for k in range(n):
        x = total * (0.08 + 0.84 * k / max(1, n - 1))
        for a, b in spans:
            if x <= b - a:
                out.append(a + x)
                break
            x -= b - a
    return out


# ================================================================ фон

def _to_pil(frame) -> Image.Image:
    return Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))


def _pop(img: Image.Image) -> Image.Image:
    """Сочнее и контрастнее — как у топовых обложек."""
    img = ImageEnhance.Color(img).enhance(1.38)
    img = ImageEnhance.Contrast(img).enhance(1.14)
    img = ImageEnhance.Sharpness(img).enhance(1.4)
    return img


def compose_base(frame, faces, layout: str) -> tuple[Image.Image, float | None]:
    """Возвращает вертикальную картинку и вертикальную позицию лица (0..1) на ней."""
    fh, fw = frame.shape[:2]
    face = max(faces, key=lambda f: f[2] * f[3]) if faces else None
    if layout == "crop" and fh * 9 / 16 <= fw:
        cw = int(fh * 9 / 16)
        cx = face[0] * fw if face else fw / 2
        x0 = int(np.clip(cx - cw / 2, 0, fw - cw))
        img = _to_pil(frame[:, x0:x0 + cw]).resize((W, H), Image.LANCZOS)
        return _pop(img), (face[1] if face else None)
    # размытый фон + кадр крупно по центру (чуть увеличен, чтобы занимал больше места)
    src = _to_pil(frame)
    scale = max(W / fw, H / fh)
    bg = src.resize((int(fw * scale) + 1, int(fh * scale) + 1), Image.LANCZOS)
    bg = bg.crop(((bg.width - W) // 2, (bg.height - H) // 2, (bg.width - W) // 2 + W, (bg.height - H) // 2 + H))
    bg = ImageEnhance.Brightness(bg.filter(ImageFilter.GaussianBlur(38))).enhance(0.62)
    fgw = int(W * 1.32)
    fg = src.resize((fgw, int(fh * fgw / fw)), Image.LANCZOS)
    cx = int((face[0] if face else 0.5) * fgw)
    left = int(np.clip(cx - W / 2, 0, fgw - W))
    fg = fg.crop((left, 0, left + W, fg.height))
    y = (H - fg.height) // 2 + 40
    bg.paste(fg, (0, y))
    fy = (y + (face[1] if face else 0.5) * fg.height) / H if face else None
    return _pop(bg), fy


# ================================================================ текст

def _font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS_DIR / "Montserrat-Black.ttf"), size)


def parse_text(text: str) -> tuple[list[str], set]:
    """«ОН *НЕ ЗНАЛ* ЭТОГО» → слова и индексы акцента. Без звёздочек — акцент на самом длинном слове."""
    text = re.sub(r"[#\"«»]", "", text or "").strip().upper()
    words, acc, inside = [], set(), False
    for tok in re.findall(r"\*|[^\s*]+", text):
        if tok == "*":
            inside = not inside
            continue
        if inside:
            acc.add(len(words))
        words.append(tok)
    if not words:
        return [], set()
    if not acc:
        acc = {max(range(len(words)), key=lambda i: len(re.sub(r"\W", "", words[i])))}
    return words, acc


def _layout_lines(words: list[str], font, max_w: int) -> list[list[int]]:
    lines, cur = [], []
    for i, w in enumerate(words):
        test = " ".join(words[j] for j in cur + [i])
        if cur and font.getlength(test) > max_w:
            lines.append(cur)
            cur = [i]
        else:
            cur.append(i)
    if cur:
        lines.append(cur)
    return lines


def draw_text(img: Image.Image, text: str, face_y: float | None, variant: dict) -> Image.Image:
    words, acc = parse_text(text)
    if not words:
        return img
    max_w = W - 120
    # подбираем самый крупный шрифт, при котором текст влезает в 3 строки
    size = 190
    while size > 80:
        font = _font(size)
        lines = _layout_lines(words, font, max_w)
        if len(lines) <= 3 and all(font.getlength(" ".join(words[j] for j in ln)) <= max_w for ln in lines):
            break
        size -= 8
    font = _font(size)
    lines = _layout_lines(words, font, max_w)
    lh = int(size * 1.08)
    block_h = lh * len(lines)

    # текст туда, где нет лица: лицо сверху → текст снизу, иначе сверху
    top_zone = face_y is None or face_y > 0.5
    y0 = 210 if top_zone else min(H - 330 - block_h, int(H * 0.60))

    # затемнение-градиент под текстом для читаемости
    grad = Image.new("L", (1, H), 0)
    for y in range(H):
        if top_zone:
            a = max(0.0, 1 - y / (y0 + block_h + 260))
        else:
            a = max(0.0, (y - (y0 - 260)) / (H - (y0 - 260)))
        grad.putpixel((0, y), int(185 * a ** 1.3))
    shade = Image.new("RGB", (W, H), (0, 0, 0))
    img = Image.composite(shade, img, grad.resize((W, H)))

    d = ImageDraw.Draw(img)
    stroke = max(8, size // 14)
    for li, ln in enumerate(lines):
        line_text = " ".join(words[j] for j in ln)
        lw = font.getlength(line_text)
        x = (W - lw) / 2
        y = y0 + li * lh
        for j in ln:
            w = words[j]
            ww = font.getlength(w)
            if j in acc and variant["accent"] == "box":
                pad = size * 0.16
                box = [x - pad, y + size * 0.02, x + ww + pad, y + size * 1.02]
                shadow = [box[0] + 10, box[1] + 12, box[2] + 10, box[3] + 12]
                d.rounded_rectangle(shadow, radius=int(size * 0.14), fill=(0, 0, 0))
                d.rounded_rectangle(box, radius=int(size * 0.14), fill=variant["color"])
                d.text((x, y), w, font=font, fill=variant.get("box_text", WHITE))
            else:
                fill = variant["color"] if j in acc else WHITE
                d.text((x + 6, y + 10), w, font=font, fill=(0, 0, 0))  # тень
                d.text((x, y), w, font=font, fill=fill, stroke_width=stroke, stroke_fill=BLACK)
            x += ww + font.getlength(" ")
    return img


def make_cover(video: Path, out_path: Path, text: str, spans: list[list[float]] | None = None,
               layout: str = "crop", at: float | None = None, variant: int = 0) -> dict:
    """Собирает обложку. at — конкретный момент исходника; иначе выбирается лучший кадр из spans."""
    times = [at] if at is not None else candidate_times(spans or [[0, 10]])
    frame, faces, t = best_frame(video, times)
    base, face_y = compose_base(frame, faces, layout)
    img = draw_text(base, text, face_y, VARIANTS[variant % len(VARIANTS)])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, "JPEG", quality=92, optimize=True)
    return {"file": str(out_path), "t": round(t, 2), "text": text}


def cover_text_fallback(c: dict) -> str:
    t = (c.get("cover") or c.get("hook") or "").strip()
    if not t:
        words = re.sub(r"[^\w\s-]", "", c.get("title") or "").split()
        t = " ".join(words[:4])
    return t
