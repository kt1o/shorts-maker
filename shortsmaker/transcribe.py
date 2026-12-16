"""Распознавание речи с таймкодами каждого слова (faster-whisper) + анализ громкости."""
from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

from .utils import fmt_ts, info, load_json, ok, progress, run, save_json, warn


def extract_audio(video: Path, out_wav: Path) -> Path:
    if out_wav.exists() and out_wav.stat().st_size > 1000:
        return out_wav
    run(["ffmpeg", "-y", "-v", "error", "-i", video, "-vn", "-ac", "1", "-ar", "16000",
         "-c:a", "pcm_s16le", out_wav])
    return out_wav


def read_wav(wav_path: Path) -> tuple[np.ndarray, int]:
    with wave.open(str(wav_path), "rb") as w:
        sr = w.getframerate()
        data = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
    return data, sr


def loudness_curve(wav_path: Path, hop: float = 0.5) -> list[float]:
    """RMS-громкость в дБ с шагом hop секунд — для эвристики интересных моментов."""
    data, sr = read_wav(wav_path)
    step = int(sr * hop)
    if step <= 0 or len(data) < step:
        return []
    k = len(data) // step
    frames = data[: k * step].reshape(k, step)
    rms = np.sqrt((frames ** 2).mean(axis=1) + 1e-10)
    return (20 * np.log10(rms)).round(2).tolist()


def _pick_device(device: str) -> tuple[str, str]:
    if device == "cpu":
        return "cpu", "int8"
    try:
        import ctranslate2
        if ctranslate2.get_cuda_device_count() > 0:
            return "cuda", "float16"
    except Exception:
        pass
    if device == "cuda":
        warn("CUDA не найдена — распознаю на процессоре")
    return "cpu", "int8"


def transcribe(video: Path, workdir: Path, model_name: str = "auto", language: str | None = None,
               device: str = "auto") -> dict:
    cache = workdir / "transcript.json"
    data = load_json(cache)
    if data and data.get("segments"):
        ok(f"Транскрипт из кэша ({len(data['segments'])} фраз)")
        return data

    wav = extract_audio(video, workdir / "audio16k.wav")

    try:
        from faster_whisper import WhisperModel
    except ImportError:
        raise SystemExit("Не установлен faster-whisper: pip install faster-whisper")

    dev, ctype = _pick_device(device)
    if model_name == "auto":
        model_name = "large-v3-turbo" if dev == "cuda" else "small"
    info(f"Модель Whisper: {model_name} на {dev.upper()} (первый запуск скачает модель)")

    try:
        model = WhisperModel(model_name, device=dev, compute_type=ctype)
    except Exception as e:
        if dev == "cuda":
            warn(f"GPU не завёлся ({str(e)[:120]}), переключаюсь на CPU")
            dev, ctype = "cpu", "int8"
            model = WhisperModel(model_name, device=dev, compute_type=ctype)
        else:
            raise

    # отдаём Whisper уже готовый звук (16 кГц моно, декодирован ffmpeg) —
    # так не зависим от версии PyAV внутри faster-whisper
    audio, _ = read_wav(wav)
    segments_iter, tinfo = model.transcribe(
        audio,
        language=language,
        word_timestamps=True,
        vad_filter=True,
        vad_parameters={"min_silence_duration_ms": 400},
        beam_size=5,
        condition_on_previous_text=False,  # меньше «зацикливаний» на длинных видео
    )
    total = tinfo.duration or 1
    info(f"Язык: {tinfo.language} ({tinfo.language_probability:.0%}), длительность {fmt_ts(total)}")

    segs = []
    last_report = -1
    for s in segments_iter:
        words = [
            {"w": w.word.strip(), "s": round(w.start, 3), "e": round(w.end, 3), "p": round(w.probability, 3)}
            for w in (s.words or []) if w.word.strip()
        ]
        if not words:
            continue
        segs.append({"s": round(s.start, 3), "e": round(s.end, 3), "text": s.text.strip(), "words": words})
        pct = int(s.end * 100 / total)
        progress(min(99, pct), "Распознавание речи")
        if pct // 10 > last_report:
            last_report = pct // 10
            info(f"распознано {pct}% ({fmt_ts(s.end)})")

    data = {"language": tinfo.language, "duration": total, "segments": segs,
            "loudness": loudness_curve(wav), "loudness_hop": 0.5}
    save_json(cache, data)
    ok(f"Готово: {len(segs)} фраз, {sum(len(s['words']) for s in segs)} слов")
    return data


def all_words(transcript: dict) -> list[dict]:
    return [w for s in transcript["segments"] for w in s["words"]]
