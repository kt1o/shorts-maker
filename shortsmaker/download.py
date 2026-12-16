"""Скачивание видео с YouTube (yt-dlp) или приём локального файла."""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

from .utils import info, load_json, ok, progress, save_json, warn

YT_ID_RE = re.compile(r"(?:v=|youtu\.be/|shorts/|live/|embed/)([A-Za-z0-9_-]{11})")


def is_url(s: str) -> bool:
    return s.startswith("http://") or s.startswith("https://") or s.startswith("www.")


def youtube_id(url: str) -> str | None:
    m = YT_ID_RE.search(url)
    return m.group(1) if m else None


def job_id_for(src: str) -> str:
    if is_url(src):
        return youtube_id(src) or hashlib.md5(src.encode()).hexdigest()[:11]
    p = Path(src).resolve()
    return "local_" + hashlib.md5(str(p).encode()).hexdigest()[:8]


def fetch(src: str, workdir: Path, max_height: int = 1080, cookies_from: str | None = None) -> tuple[Path, dict]:
    """Возвращает (путь к видео, метаданные). Всё кэшируется в workdir."""
    workdir.mkdir(parents=True, exist_ok=True)
    meta_path = workdir / "info.json"

    if not is_url(src):
        p = Path(src).expanduser().resolve()
        if not p.exists():
            raise SystemExit(f"Файл не найден: {p}")
        meta = {"id": job_id_for(src), "title": p.stem, "source": str(p), "heatmap": None, "chapters": None}
        save_json(meta_path, meta)
        ok(f"Локальный файл: {p.name}")
        return p, meta

    cached = load_json(meta_path)
    if cached and cached.get("_file") and Path(cached["_file"]).exists():
        ok(f"Уже скачано: {cached.get('title')}")
        return Path(cached["_file"]), cached

    try:
        import yt_dlp
    except ImportError:
        raise SystemExit("Не установлен yt-dlp: pip install -U \"yt-dlp[default]\"")

    last_pct = [-10]

    def hook(d):
        if d.get("status") == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            if total:
                pct = int(d.get("downloaded_bytes", 0) * 100 / total)
                progress(pct, "Загрузка видео")
                if pct >= last_pct[0] + 10:
                    last_pct[0] = pct - pct % 10
                    info(f"загрузка {pct}%")
        elif d.get("status") == "finished":
            last_pct[0] = -10

    opts = {
        # лучшее видео до max_height + лучший звук, предпочтительно в mp4/h264
        "format": (
            f"bv*[height<={max_height}][vcodec^=avc1]+ba[ext=m4a]/"
            f"bv*[height<={max_height}]+ba/b[height<={max_height}]/b"
        ),
        "merge_output_format": "mp4",
        "outtmpl": str(workdir / "source.%(ext)s"),
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "progress_hooks": [hook],
        "retries": 5,
        "fragment_retries": 5,
        "concurrent_fragment_downloads": 4,
    }
    if cookies_from:
        opts["cookiesfrombrowser"] = (cookies_from,)

    info("Скачиваю через yt-dlp…")
    with yt_dlp.YoutubeDL(opts) as ydl:
        data = ydl.extract_info(src, download=True)
        fn = Path(ydl.prepare_filename(data))
    if fn.suffix != ".mp4" and fn.with_suffix(".mp4").exists():
        fn = fn.with_suffix(".mp4")
    if not fn.exists():
        cands = sorted(workdir.glob("source.*"), key=lambda p: p.stat().st_size, reverse=True)
        cands = [c for c in cands if c.suffix not in (".part", ".json", ".ytdl")]
        if not cands:
            raise RuntimeError("yt-dlp не создал файл")
        fn = cands[0]

    meta = {
        "id": data.get("id"),
        "title": data.get("title") or "video",
        "uploader": data.get("uploader"),
        "duration": data.get("duration"),
        "url": data.get("webpage_url") or src,
        "description": (data.get("description") or "")[:3000],
        "tags": data.get("tags") or [],
        # «Самые пересматриваемые» фрагменты — отличный сигнал интересных моментов
        "heatmap": data.get("heatmap"),
        "chapters": data.get("chapters"),
        "language": data.get("language"),
        "_file": str(fn),
    }
    save_json(meta_path, meta)
    ok(f"Скачано: {meta['title']}")
    if not meta["heatmap"]:
        warn("У видео нет графика «самые пересматриваемые» — моменты ищу только по содержанию")
    return fn, meta
