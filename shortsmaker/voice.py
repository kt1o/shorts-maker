"""Озвучка фраз-завязок: Microsoft Edge TTS (бесплатно, нейроголоса) с таймингом каждого слова."""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
import threading
import urllib.request
from pathlib import Path

from .utils import MODELS_DIR, run, warn

EDGE_TIMEOUT = 25  # сек на одну попытку: если сервис Microsoft не отвечает — не висим, а идём дальше
PIPER_VOICES = {"dmitry": "dmitri", "svetlana": "irina", "andrew": "denis", "ava": "irina"}
PIPER_URL = ("https://huggingface.co/rhasspy/piper-voices/resolve/main/ru/ru_RU/{name}/medium/"
             "ru_RU-{name}-medium{ext}?download=true")

VOICES = {
    "dmitry": ("ru-RU-DmitryNeural", "Дмитрий — мужской"),
    "svetlana": ("ru-RU-SvetlanaNeural", "Светлана — женский"),
    "andrew": ("en-US-AndrewMultilingualNeural", "Andrew — мульти-язык, муж."),
    "ava": ("en-US-AvaMultilingualNeural", "Ava — мульти-язык, жен."),
}
DEFAULT_VOICE = "dmitry"


def _voice_id(name: str) -> str:
    return VOICES.get(name, (name, ""))[0] if name else VOICES[DEFAULT_VOICE][0]


def _rate(rate: int) -> str:
    return f"{'+' if rate >= 0 else ''}{int(rate)}%"


async def _edge(text: str, voice: str, rate: int, out: Path, proxy: str | None):
    import edge_tts
    com = edge_tts.Communicate(text, voice, rate=_rate(rate), boundary="WordBoundary", proxy=proxy)
    words = []
    with open(out, "wb") as f:
        async for ch in com.stream():
            if ch["type"] == "audio":
                f.write(ch["data"])
            elif ch["type"] == "WordBoundary":
                s = ch["offset"] / 1e7
                words.append({"w": ch["text"], "s": round(s, 3), "e": round(s + ch["duration"] / 1e7, 3)})
    return words


def _estimate_words(text: str, dur: float) -> list[dict]:
    """Если сервис не вернул тайминги — распределяем слова пропорционально длине."""
    toks = text.split()
    if not toks:
        return []
    weights = [len(re.sub(r"\W", "", t)) + 2 for t in toks]
    total, t, out = sum(weights), 0.05, []
    span = max(0.3, dur - 0.1)
    for tok, wt in zip(toks, weights):
        d = span * wt / total
        out.append({"w": tok, "s": round(t, 3), "e": round(t + d * 0.92, 3)})
        t += d
    return out


def _attach_punct(words: list[dict], text: str) -> list[dict]:
    """Edge отдаёт слова без знаков препинания — возвращаем их из исходной фразы (для разбивки субтитров)."""
    toks = text.split()
    if len(toks) != len(words):
        return words
    return [{**w, "w": tok} for w, tok in zip(words, toks)]


def _edge_synth(text: str, voice: str, rate: int, mp3: Path) -> list[dict]:
    try:
        import edge_tts  # noqa: F401
    except ImportError:
        raise RuntimeError("не установлен edge-tts")
    proxies = [None]
    p = os.environ.get("HTTPS_PROXY") or urllib.request.getproxies().get("https")
    if p:
        proxies.append(p if "://" in p else "http://" + p)
    err = None
    for px in proxies:
        box: dict = {}

        def work():
            try:
                box["words"] = asyncio.run(asyncio.wait_for(_edge(text, _voice_id(voice), rate, mp3, px), EDGE_TIMEOUT))
            except BaseException as e:  # noqa: BLE001
                box["err"] = e

        # отдельный поток со жёстким лимитом: даже если сеть «залипла» намертво, монтаж не встанет
        th = threading.Thread(target=work, daemon=True)
        th.start()
        th.join(EDGE_TIMEOUT + 5)
        if th.is_alive():
            err = RuntimeError(f"сервис Microsoft не ответил за {EDGE_TIMEOUT} с")
            continue
        if "err" in box:
            e = box["err"]
            err = RuntimeError(f"сервис Microsoft не ответил за {EDGE_TIMEOUT} с") if isinstance(e, asyncio.TimeoutError) else e
            continue
        if mp3.exists() and mp3.stat().st_size > 1000:
            return box.get("words", [])
        err = RuntimeError("сервис вернул пустой звук")
    try:
        if mp3.exists() and mp3.stat().st_size <= 1000:
            mp3.unlink()
    except OSError:
        pass
    raise RuntimeError(f"Edge TTS: {err}")


def _piper_model(name: str) -> Path:
    """Скачивает русский голос Piper (~60 МБ) один раз."""
    d = MODELS_DIR / "piper"
    d.mkdir(parents=True, exist_ok=True)
    onnx = d / f"ru_RU-{name}-medium.onnx"
    cfg = d / f"ru_RU-{name}-medium.onnx.json"
    import requests
    for path, ext in ((cfg, ".onnx.json"), (onnx, ".onnx")):
        if path.exists() and path.stat().st_size > 1000:
            continue
        tmp = path.with_suffix(path.suffix + ".part")
        with requests.get(PIPER_URL.format(name=name, ext=ext), stream=True, timeout=30) as r:
            r.raise_for_status()
            with open(tmp, "wb") as f:
                for chunk in r.iter_content(1 << 20):
                    f.write(chunk)
        tmp.replace(path)
    return onnx


_PIPER_CACHE: dict = {}


def _piper_synth(text: str, voice: str, rate: int, mp3: Path):
    try:
        from piper import PiperVoice
    except ImportError:
        raise RuntimeError("не установлен piper-tts")
    import wave
    name = PIPER_VOICES.get(voice, "dmitri")
    if name not in _PIPER_CACHE:
        _PIPER_CACHE[name] = PiperVoice.load(_piper_model(name))
    pv = _PIPER_CACHE[name]
    wav = mp3.with_suffix(".wav")
    cfg = None
    try:
        from piper import SynthesisConfig
        cfg = SynthesisConfig(length_scale=max(0.6, 1 - rate / 100))
    except Exception:
        pass
    with wave.open(str(wav), "wb") as wf:
        if hasattr(pv, "synthesize_wav"):
            pv.synthesize_wav(text, wf, syn_config=cfg)
        else:
            pv.synthesize(text, wf)
    run(["ffmpeg", "-y", "-v", "error", "-i", wav, "-b:a", "96k", mp3])
    wav.unlink(missing_ok=True)


# ================================================================ облачные реалистичные голоса

ELEVEN_MODELS = ["eleven_multilingual_v2", "eleven_v3", "eleven_turbo_v2_5", "eleven_flash_v2_5"]
YANDEX_VOICES = {
    "filipp": "Филипп — муж., ровный", "ermil": "Ермил — муж., мягкий", "zahar": "Захар — муж.",
    "alexander": "Александр — муж., деловой", "kirill": "Кирилл — муж.", "anton": "Антон — муж.",
    "alena": "Алёна — жен., живая", "jane": "Джейн — жен., эмоциональная", "omazh": "Омаж — жен.",
    "dasha": "Даша — жен., дружелюбная", "julia": "Юлия — жен.", "lera": "Лера — жен.",
    "masha": "Маша — жен.", "marina": "Марина — жен.",
}


def eleven_voices(key: str) -> list[dict]:
    import requests
    r = requests.get("https://api.elevenlabs.io/v1/voices", headers={"xi-api-key": key}, timeout=20)
    if r.status_code >= 400:
        raise RuntimeError(f"ElevenLabs {r.status_code}: {r.text[:200]}")
    out = []
    for v in r.json().get("voices", []):
        lab = v.get("labels") or {}
        desc = ", ".join(x for x in (lab.get("gender"), lab.get("age"), lab.get("accent"), lab.get("description")) if x)
        out.append({"id": v["voice_id"], "name": v.get("name", "?"), "desc": desc, "category": v.get("category", "")})
    return out


def _words_from_chars(chars: list, starts: list, ends: list) -> list[dict]:
    words, cur, s0, e0 = [], "", None, None
    for ch, a, b in zip(chars, starts, ends):
        if ch.isspace():
            if cur:
                words.append({"w": cur, "s": round(s0, 3), "e": round(e0, 3)})
            cur, s0 = "", None
            continue
        if s0 is None:
            s0 = a
        cur += ch
        e0 = b
    if cur:
        words.append({"w": cur, "s": round(s0, 3), "e": round(e0, 3)})
    return words


def _eleven_synth(text: str, voice: str, rate: int, mp3: Path) -> list[dict]:
    import base64
    import requests
    key = os.environ.get("ELEVENLABS_API_KEY")
    if not key:
        raise RuntimeError("не задан ключ ElevenLabs (Настройки → Озвучка)")
    if not voice or voice in VOICES:
        raise RuntimeError("не выбран голос ElevenLabs (Настройки → Озвучка)")
    body = {"text": text, "model_id": os.environ.get("ELEVENLABS_MODEL") or ELEVEN_MODELS[0],
            "voice_settings": {"stability": 0.45, "similarity_boost": 0.8, "style": 0.25, "use_speaker_boost": True,
                               "speed": max(0.7, min(1.2, 1 + rate / 100))}}
    r = requests.post(f"https://api.elevenlabs.io/v1/text-to-speech/{voice}/with-timestamps",
                      headers={"xi-api-key": key, "Content-Type": "application/json"}, json=body, timeout=60)
    if r.status_code >= 400:
        raise RuntimeError(f"ElevenLabs {r.status_code}: {r.text[:250]}")
    js = r.json()
    mp3.write_bytes(base64.b64decode(js["audio_base64"]))
    al = js.get("alignment") or js.get("normalized_alignment") or {}
    try:
        return _words_from_chars(al["characters"], al["character_start_times_seconds"], al["character_end_times_seconds"])
    except (KeyError, TypeError):
        return []


def _yandex_synth(text: str, voice: str, rate: int, mp3: Path):
    import base64
    import requests
    key = os.environ.get("YANDEX_TTS_API_KEY")
    if not key:
        raise RuntimeError("не задан API-ключ Яндекс SpeechKit (Настройки → Озвучка)")
    hints = [{"voice": voice if voice in YANDEX_VOICES else "filipp"}, {"speed": f"{max(0.5, min(2.0, 1 + rate / 100)):.2f}"}]
    role = os.environ.get("YANDEX_TTS_ROLE")
    if role:
        hints.append({"role": role})
    body = {"text": text, "hints": hints, "loudnessNormalizationType": "LUFS",
            "outputAudioSpec": {"containerAudio": {"containerAudioType": "MP3"}}}
    headers = {"Authorization": f"Api-Key {key}"}
    if os.environ.get("YANDEX_FOLDER_ID"):
        headers["x-folder-id"] = os.environ["YANDEX_FOLDER_ID"]
    r = requests.post("https://tts.api.cloud.yandex.net/tts/v3/utteranceSynthesis", headers=headers, json=body, timeout=60)
    if r.status_code >= 400:
        raise RuntimeError(f"SpeechKit {r.status_code}: {r.text[:250]}")
    # ответ — поток JSON-объектов подряд, в каждом кусочек звука
    dec, txt, i, audio = json.JSONDecoder(), r.text.strip(), 0, b""
    while i < len(txt):
        while i < len(txt) and txt[i] in " \r\n\t,[]":
            i += 1
        if i >= len(txt):
            break
        obj, i = dec.raw_decode(txt, i)
        res = obj.get("result", obj)
        chunk = (res.get("audioChunk") or {}).get("data")
        if chunk:
            audio += base64.b64decode(chunk)
    if len(audio) < 1000:
        raise RuntimeError("SpeechKit вернул пустой звук")
    mp3.write_bytes(audio)


def synth(text: str, cache_dir: Path, voice: str = DEFAULT_VOICE, rate: int = 8, engine: str = "auto") -> dict:
    """Озвучивает фразу. engine: auto (Edge, при сбое — офлайн Piper), edge, piper.
    Возвращает {"file", "duration", "words", "engine"}; результат кэшируется."""
    text = re.sub(r"\s+", " ", text).strip()
    cache_dir.mkdir(parents=True, exist_ok=True)
    key = hashlib.md5(f"{voice}|{rate}|{engine}|{text}".encode("utf-8")).hexdigest()[:16]
    mp3, meta = cache_dir / f"vo_{key}.mp3", cache_dir / f"vo_{key}.json"
    if mp3.exists() and meta.exists() and mp3.stat().st_size > 1000:
        return {**json.loads(meta.read_text(encoding="utf-8")), "file": str(mp3)}

    fake = os.environ.get("SHORTS_FAKE_TTS")  # для тестов без интернета
    words: list[dict] = []
    if fake:
        dur = 0.32 * len(text.split()) + 0.3
        run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"sine=f=440:d={dur:.2f}", "-ar", "24000",
             "-ac", "1", "-b:a", "48k", mp3])
    else:
        errors, used = [], None
        order = {"edge": ["edge"], "piper": ["piper"], "elevenlabs": ["elevenlabs"],
                 "yandex": ["yandex"]}.get(engine, ["edge", "piper"])
        for eng in order:
            try:
                if eng == "edge":
                    words = _edge_synth(text, voice, rate, mp3)
                elif eng == "elevenlabs":
                    words = _eleven_synth(text, voice, rate, mp3)
                elif eng == "yandex":
                    _yandex_synth(text, voice, rate, mp3)
                else:
                    _piper_synth(text, voice, rate, mp3)
                used = eng
                break
            except Exception as e:
                errors.append(str(e)[:200])
                if eng == "edge" and len(order) > 1:
                    warn(f"{str(e)[:150]} — пробую офлайн-голос Piper")
        if not used:
            raise RuntimeError("; ".join(errors))
    dur = ffprobe_audio_duration(mp3)
    words = _attach_punct(words, text) if words else _estimate_words(text, dur)
    res = {"file": str(mp3), "duration": round(dur, 3), "words": words, "text": text,
           "engine": "fake" if fake else used}
    meta.write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    return res


def ffprobe_audio_duration(path: Path) -> float:
    out = run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path]).stdout
    try:
        return float(out.strip())
    except ValueError:
        return 2.0
