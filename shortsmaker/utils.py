"""Общие утилиты: логи, запуск ffmpeg, работа со временем."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FONTS_DIR = ROOT / "fonts"
MODELS_DIR = ROOT / "models"

# ---------------------------------------------------------------- логирование

_HAS_CONSOLE = sys.stdout is not None and hasattr(sys.stdout, "isatty")
_USE_COLOR = _HAS_CONSOLE and sys.stdout.isatty() and os.environ.get("NO_COLOR") is None
if os.name == "nt" and _USE_COLOR:
    os.system("")  # включает ANSI-цвета в консоли Windows 10+


def _c(code: str, s: str) -> str:
    return f"\033[{code}m{s}\033[0m" if _USE_COLOR else s


_EVENTS = os.environ.get("SHORTS_EVENTS") == "1"


def event(**kw):
    """Машиночитаемые события для графического интерфейса (строки, начинающиеся с @@)."""
    if _EVENTS:
        print("@@" + json.dumps(kw, ensure_ascii=False), flush=True)


def step(msg: str):
    print(_c("1;36", f"\n▶ {msg}"), flush=True)
    m = re.match(r"(\d)/(\d)", msg)
    if m:
        event(type="stage", n=int(m.group(1)), total=int(m.group(2)), text=msg[4:].strip())


def progress(pct: float, text: str = ""):
    event(type="progress", pct=round(float(pct), 1), text=text)


def info(msg: str):
    print(f"  {msg}", flush=True)


def ok(msg: str):
    print(_c("32", f"  ✓ {msg}"), flush=True)


def warn(msg: str):
    print(_c("33", f"  ! {msg}"), flush=True)


def fail(msg: str):
    print(_c("1;31", f"\n✗ {msg}"), flush=True)
    event(type="error", text=msg)


# ---------------------------------------------------------------- env

def load_dotenv(path: Path | None = None):
    """Мини-загрузчик .env без зависимостей."""
    path = path or ROOT / ".env"
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip().strip('"').strip("'")
        if k and v and k not in os.environ:
            os.environ[k] = v


# ---------------------------------------------------------------- ffmpeg

def require_binary(name: str):
    if shutil.which(name) is None:
        hint = {
            "ffmpeg": "Установи ffmpeg: Windows — `winget install -e --id Gyan.FFmpeg`, "
                      "macOS — `brew install ffmpeg`, Linux — `sudo apt install ffmpeg`.",
            "ffprobe": "ffprobe ставится вместе с ffmpeg.",
        }.get(name, "")
        raise SystemExit(f"Не найден `{name}` в PATH. {hint}")


def run(cmd: list, cwd: Path | None = None, quiet: bool = True) -> subprocess.CompletedProcess:
    cmd = [str(c) for c in cmd]
    proc = subprocess.run(
        cmd, cwd=str(cwd) if cwd else None,
        stdout=subprocess.PIPE if quiet else None,
        stderr=subprocess.PIPE if quiet else None,
        text=True, encoding="utf-8", errors="replace",
    )
    if proc.returncode != 0:
        tail = (proc.stderr or "")[-2500:]
        raise RuntimeError(f"Команда упала ({proc.returncode}): {' '.join(cmd[:6])} ...\n{tail}")
    return proc


_FFMPEG_MAJOR: int | None = None


def ffmpeg_major() -> int:
    global _FFMPEG_MAJOR
    if _FFMPEG_MAJOR is None:
        out = run(["ffmpeg", "-hide_banner", "-version"]).stdout
        m = re.search(r"ffmpeg version n?(\d+)", out)
        _FFMPEG_MAJOR = int(m.group(1)) if m else 7  # git-сборки без номера — считаем свежими
    return _FFMPEG_MAJOR


def ffprobe(path: Path) -> dict:
    out = run([
        "ffprobe", "-v", "error", "-print_format", "json",
        "-show_streams", "-show_format", str(path),
    ]).stdout
    data = json.loads(out)
    v = next((s for s in data["streams"] if s.get("codec_type") == "video"), None)
    if v is None:
        raise RuntimeError(f"В файле нет видеодорожки: {path}")
    num, den = (v.get("avg_frame_rate") or v.get("r_frame_rate") or "30/1").split("/")
    fps = float(num) / float(den) if float(den) else 30.0
    w, h = int(v["width"]), int(v["height"])
    rot = 0
    for sd in v.get("side_data_list", []) or []:
        if "rotation" in sd:
            rot = abs(int(sd["rotation"]))
    if rot in (90, 270):
        w, h = h, w
    return {
        "width": w, "height": h, "fps": fps if 1 < fps < 121 else 30.0,
        "duration": float(data["format"].get("duration", 0) or 0),
        "has_audio": any(s.get("codec_type") == "audio" for s in data["streams"]),
    }


# ---------------------------------------------------------------- разное

def fmt_ts(sec: float) -> str:
    sec = max(0, int(sec))
    h, m, s = sec // 3600, sec % 3600 // 60, sec % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def slugify(s: str, maxlen: int = 60) -> str:
    s = re.sub(r"[\\/:*?\"<>|\n\r\t]+", " ", s)
    s = re.sub(r"\s+", " ", s).strip(" .")
    return s[:maxlen].strip() or "video"


def save_json(path: Path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def load_json(path: Path, default=None):
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return default


def overlap(a0: float, a1: float, b0: float, b1: float) -> float:
    return max(0.0, min(a1, b1) - max(a0, b0))


def merge_ranges(ranges: list, gap: float = 0.0) -> list:
    rs = sorted([list(r[:2]) for r in ranges if r[1] > r[0]])
    out: list = []
    for s, e in rs:
        if out and s <= out[-1][1] + gap:
            out[-1][1] = max(out[-1][1], e)
        else:
            out.append([s, e])
    return out


class Timer:
    def __enter__(self):
        self.t = time.time()
        return self

    def __exit__(self, *a):
        self.dt = time.time() - self.t
