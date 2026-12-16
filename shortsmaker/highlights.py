"""Поиск интересных моментов: LLM по транскрипту + сигналы YouTube, либо эвристика без LLM."""
from __future__ import annotations

import json
import math
import os
import re
import time

import numpy as np
import requests

from .utils import fmt_ts, info, ok, overlap, progress, warn

SENT_END = re.compile(r"[.!?…]+[»\"')]*$")


# ============================================================== предложения

def sentences(transcript: dict, max_words: int = 40, pause: float = 0.9) -> list[dict]:
    """Режем распознанный текст на предложения по пунктуации и паузам."""
    out, cur = [], []
    words = [w for s in transcript["segments"] for w in s["words"]]
    for i, w in enumerate(words):
        if cur and (w["s"] - cur[-1]["e"] > pause):
            out.append(cur)
            cur = []
        cur.append(w)
        if SENT_END.search(w["w"]) or len(cur) >= max_words:
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return [{"s": c[0]["s"], "e": c[-1]["e"], "text": " ".join(x["w"] for x in c), "n": len(c)} for c in out]


# ============================================================== LLM

SYSTEM = (
    "Ты — опытный монтажёр вирусных коротких видео (YouTube Shorts, TikTok, Reels). "
    "Ты находишь в длинных роликах фрагменты, которые зрители досмотрят до конца и перешлют друзьям. "
    "Отвечаешь строго валидным JSON без пояснений вокруг."
)

PROMPT = """Видео: «{title}»
{extra}
Ниже транскрипт фрагмента {span}. Формат строки: [начало-конец в секундах] текст.

{lines}

Задача: выбери до {n} лучших самостоятельных фрагментов для вертикальных роликов.

Требования к фрагменту:
- длина от {min_len} до {max_len} секунд (идеально {ideal_len}±10 с);
- первые 2–3 секунды цепляют: вопрос, сильное заявление, конфликт, неожиданный факт, начало истории;
- понятен без контекста всего видео, есть законченная мысль/панчлайн/вывод в конце;
- начинается с начала предложения и заканчивается концом предложения;
- НЕ бери: рекламные интеграции, промокоды, «подпишитесь/ставьте лайк», заставки, приветствия и прощания,
  технические паузы, «воду», повторы, места без смысла вне контекста;
- фрагменты не пересекаются.
{avoid}{heat}
Также отметь рекламные/спонсорские вставки и откровенную «воду» в этом фрагменте в поле "ads".

Ответ — JSON:
{{"clips":[{{"start":12.3,"end":55.0,"score":0-100,"hook":"короткий цепляющий заголовок 3-7 слов для плашки сверху",
"voice":"фраза-завязка для озвучки в начале ролика: ОДНО короткое предложение 5-10 слов (≈3 секунды), разговорно, на «ты», интригует и не раскрывает развязку",
"cover":"текст обложки 2-5 слов, кричащий и интригующий, ключевые слова оберни в *звёздочки*",
"title":"название ролика до 70 символов","description":"описание 1-2 предложения",
"hashtags":["#тег1","#тег2","#тег3"],"reason":"почему зайдёт"}}],
"ads":[{{"start":0,"end":0,"why":"..."}}]}}
Тексты пиши на языке видео. score — честная оценка вирусности; не завышай слабые фрагменты."""


def _provider(kind: str) -> str:
    if kind != "auto":
        return kind
    if os.environ.get("ANTHROPIC_API_KEY"):
        return "anthropic"
    if os.environ.get("LLM_API_KEY") or os.environ.get("OPENAI_API_KEY") or os.environ.get("LLM_BASE_URL"):
        return "openai"
    return "none"


def call_llm(provider: str, system: str, prompt: str) -> str:
    if provider == "anthropic":
        url = os.environ.get("ANTHROPIC_BASE_URL", "https://api.anthropic.com").rstrip("/") + "/v1/messages"
        body = {
            "model": os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-5-5"),
            "max_tokens": 8000, "system": system,
            "messages": [{"role": "user", "content": prompt}],
        }
        headers = {"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01",
                   "content-type": "application/json"}
        r = _post(url, headers, body)
        return "".join(b.get("text", "") for b in r["content"])

    # OpenAI-совместимые: OpenAI, OpenRouter, DeepSeek, Groq, Ollama, LM Studio…
    base = os.environ.get("LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    key = os.environ.get("LLM_API_KEY") or os.environ.get("OPENAI_API_KEY") or "none"
    model = os.environ.get("LLM_MODEL")
    if not model:
        raise RuntimeError("Не задан LLM_MODEL в .env")
    body = {"model": model, "temperature": 0.4,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            "response_format": {"type": "json_object"}}
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    try:
        r = _post(base + "/chat/completions", headers, body)
    except requests.HTTPError as e:
        if e.response is not None and e.response.status_code == 400:
            body.pop("response_format")  # не все модели это умеют
            r = _post(base + "/chat/completions", headers, body)
        else:
            raise
    return r["choices"][0]["message"]["content"]


def _post(url, headers, body, tries=3):
    for i in range(tries):
        try:
            r = requests.post(url, headers=headers, json=body, timeout=300)
            if r.status_code in (429, 500, 502, 503, 529) and i < tries - 1:
                time.sleep(5 * (i + 1))
                continue
            if r.status_code >= 400:
                err = requests.HTTPError(f"{r.status_code}: {r.text[:400]}")
                err.response = r
                raise err
            return r.json()
        except (requests.ConnectionError, requests.Timeout):
            if i == tries - 1:
                raise
            time.sleep(5)


def _parse_json(text: str) -> dict:
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M)
    a, b = text.find("{"), text.rfind("}")
    if a < 0 or b < 0:
        raise ValueError("в ответе нет JSON")
    return json.loads(text[a:b + 1])


def _heat_peaks(heatmap, top: int = 8) -> list:
    if not heatmap:
        return []
    hm = sorted(heatmap, key=lambda x: x["value"], reverse=True)
    peaks = []
    for h in hm:
        c = (h["start_time"] + h["end_time"]) / 2
        if all(abs(c - p) > 30 for p in peaks):
            peaks.append(c)
        if len(peaks) >= top:
            break
    return sorted(peaks)


def llm_candidates(provider: str, meta: dict, sents: list, excluded: list, n: int,
                   min_len: float, max_len: float, total: float) -> tuple[list, list]:
    ideal = int(round((min_len + max_len) / 2))
    chunk_chars = 40000
    chunks, cur, size = [], [], 0
    for s in sents:
        line = f"[{s['s']:.1f}-{s['e']:.1f}] {s['text']}"
        if cur and size + len(line) > chunk_chars:
            chunks.append(cur)
            # небольшое перекрытие, чтобы не резать истории на стыке
            tail = [x for x in cur if x[0]["e"] > cur[-1][0]["e"] - 60]
            cur, size = list(tail), sum(len(x[1]) for x in tail)
        cur.append((s, line))
        size += len(line) + 1
    if cur:
        chunks.append(cur)

    peaks = _heat_peaks(meta.get("heatmap"))
    extra = ""
    if meta.get("description"):
        extra = "Описание: " + meta["description"][:500].replace("\n", " ") + "\n"

    clips, ads = [], []
    for ci, ch in enumerate(chunks):
        c0, c1 = ch[0][0]["s"], ch[-1][0]["e"]
        k = max(3, math.ceil(n * 2 * (c1 - c0) / max(total, 1)))
        avoid = ""
        ex_here = [x for x in excluded if overlap(x["s"], x["e"], c0, c1) > 0]
        if ex_here:
            avoid = "- уже известная реклама/мусор (не брать): " + ", ".join(
                f"{x['s']:.0f}-{x['e']:.0f}" for x in ex_here) + "\n"
        pk = [p for p in peaks if c0 <= p <= c1]
        heat = ""
        if pk:
            heat = ("Зрители чаще всего пересматривают моменты около секунд: " + ", ".join(f"{p:.0f}" for p in pk)
                    + " — это сильный сигнал, но проверь по смыслу.\n")
        prompt = PROMPT.format(
            title=meta.get("title", ""), extra=extra, span=f"{fmt_ts(c0)}–{fmt_ts(c1)}",
            lines="\n".join(x[1] for x in ch), n=k, min_len=int(min_len), max_len=int(max_len),
            ideal_len=ideal, avoid=avoid, heat=heat,
        )
        info(f"LLM анализирует часть {ci + 1}/{len(chunks)} ({fmt_ts(c0)}–{fmt_ts(c1)})…")
        progress(100 * ci / len(chunks), f"Нейросеть читает часть {ci + 1}/{len(chunks)}")
        try:
            data = _parse_json(call_llm(provider, SYSTEM, prompt))
        except Exception as e:
            warn(f"LLM не ответил на часть {ci + 1}: {str(e)[:200]}")
            continue
        for c in data.get("clips", []) or []:
            try:
                clips.append({
                    "s": float(c["start"]), "e": float(c["end"]),
                    "score": float(c.get("score", 50)),
                    "hook": str(c.get("hook", "")).strip(), "title": str(c.get("title", "")).strip(),
                    "voice": str(c.get("voice", "")).strip(),
                    "cover": str(c.get("cover", "")).strip(),
                    "description": str(c.get("description", "")).strip(),
                    "hashtags": [str(h) for h in (c.get("hashtags") or [])][:8],
                    "reason": str(c.get("reason", "")).strip(), "by": "llm",
                })
            except (KeyError, ValueError, TypeError):
                pass
        for a in data.get("ads", []) or []:
            try:
                s, e = float(a["start"]), float(a["end"])
                if e - s >= 3:
                    ads.append({"s": s, "e": e})
            except (KeyError, ValueError, TypeError):
                pass
    return clips, ads


VOICE_PROMPT = """Видео: «{title}».
Для каждого фрагмента ниже придумай фразу-завязку, которую диктор произнесёт в самом начале вертикального ролика.
Требования: ОДНО короткое предложение 5–10 слов (произносится за ~3 секунды), разговорно, обращение на «ты», вызывает любопытство («Смотри, что будет, если…»,
«Ты точно не замечал…», «Вот почему…»), НЕ раскрывает развязку, без эмодзи и хэштегов, на языке видео.

{items}

Ответ — JSON: {{"lines": [{{"n": 1, "voice": "..."}}]}}"""


def voice_lines(clips: list, sents: list, meta: dict, llm: str = "auto") -> dict:
    """Догенерирует фразы-завязки для роликов, у которых их нет. Возвращает {номер: фраза}."""
    need = [(i, c) for i, c in enumerate(clips, 1) if not (c.get("voice") or "").strip()]
    if not need:
        return {}
    provider = _provider(llm)
    if provider == "none":
        # без нейросети — превращаем плашку/название в простую завязку
        out = {}
        for i, c in need:
            base = (c.get("hook") or c.get("title") or "").strip().rstrip(".!?…")
            if base:
                out[i] = f"Смотри: {base[0].lower() + base[1:]}"
        return out
    items = []
    for i, c in need:
        text = " ".join(s["text"] for s in sents if s["s"] >= c["s"] - 0.5 and s["e"] <= c["e"] + 0.5)
        items.append(f"#{i}. Заголовок: {c.get('title') or ''}\nТекст фрагмента: {text[:1200]}")
    try:
        data = _parse_json(call_llm(provider, SYSTEM, VOICE_PROMPT.format(title=meta.get("title", ""),
                                                                          items="\n\n".join(items))))
        return {int(x["n"]): str(x["voice"]).strip() for x in data.get("lines", []) if x.get("voice")}
    except Exception as e:
        warn(f"не удалось придумать фразы для озвучки: {str(e)[:150]}")
        return {}


# ============================================================== эвристика

HOOK_WORDS = re.compile(
    r"\b(почему|зачем|как|никто|никогда|самый|самое|секрет|правда|ошибк|представь|знаете|смотри|"
    r"внимание|важно|главное|шок|невероятн|честно|проблем|why|how|never|secret|truth|mistake|imagine)", re.I)


def heuristic_candidates(sents: list, transcript: dict, meta: dict, min_len: float, max_len: float) -> list:
    if not sents:
        return []
    total = transcript.get("duration") or sents[-1]["e"]
    hop = transcript.get("loudness_hop", 0.5)
    loud = np.array(transcript.get("loudness") or [0.0])
    med_loud = float(np.median(loud)) if len(loud) else 0.0

    heat = None
    if meta.get("heatmap"):
        heat = np.zeros(int(total) + 2)
        for h in meta["heatmap"]:
            heat[int(h["start_time"]):int(h["end_time"]) + 1] = h["value"]
        if heat.max() > 0:
            heat = heat / heat.max()

    rates = [s["n"] / max(0.5, s["e"] - s["s"]) for s in sents]
    med_rate = float(np.median(rates)) or 2.5
    target = (min_len + max_len) / 2
    cands = []
    for i in range(len(sents)):
        j, s0 = i, sents[i]["s"]
        while j + 1 < len(sents) and sents[j]["e"] - s0 < target and sents[j + 1]["e"] - s0 <= max_len:
            j += 1
        e0 = sents[j]["e"]
        dur = e0 - s0
        if dur < min_len:
            continue
        win = sents[i:j + 1]
        words = sum(x["n"] for x in win)
        text = " ".join(x["text"] for x in win)
        rate = words / dur
        a, b = int(s0 / hop), max(int(s0 / hop) + 1, int(e0 / hop))
        lseg = loud[a:b] if len(loud) > a else loud
        speech_gap = 1 - sum(x["e"] - x["s"] for x in win) / dur  # доля тишины
        f_rate = np.clip((rate / med_rate - 0.8) / 0.6, 0, 1)
        f_loud = np.clip((float(lseg.mean()) - med_loud + 3) / 9, 0, 1) if len(lseg) else 0.5
        f_dyn = np.clip(float(lseg.std()) / 8, 0, 1) if len(lseg) else 0.3
        f_punct = min(1.0, (text.count("?") + text.count("!")) / max(1, dur / 15))
        f_hook = 1.0 if (win[0]["text"].rstrip().endswith("?") or HOOK_WORDS.search(win[0]["text"])) else 0.0
        f_end = 1.0 if SENT_END.search(win[-1]["text"]) else 0.3
        # начинать с середины фразы — плохо
        f_start = 1.0 if i == 0 or SENT_END.search(sents[i - 1]["text"]) else 0.0
        f_heat = float(heat[int(s0):int(e0) + 1].mean()) if heat is not None else None
        parts = [(f_rate, 15), (f_loud, 10), (f_dyn, 10), (f_punct, 15), (f_hook, 15), (f_end, 5), (f_start, 20),
                 (1 - speech_gap, 10)]
        if f_heat is not None:
            parts.append((f_heat, 40))
        score = 100 * sum(v * w for v, w in parts) / sum(w for _, w in parts)
        first = ""
        for x in win:
            first = f"{first} {x['text']}".strip()
            if SENT_END.search(x["text"]) or len(first) > 60:
                break
        cands.append({"s": s0, "e": e0, "score": round(score, 1), "hook": "",
                      "title": (first[:67] + "…") if len(first) > 70 else first,
                      "description": "", "hashtags": [], "reason": "эвристика", "by": "heuristic"})
    return cands


# ============================================================== сборка

def _snap(clip: dict, sents: list, min_len: float, max_len: float) -> dict | None:
    starts = [s["s"] for s in sents]
    ends = [s["e"] for s in sents]
    i = int(np.argmin([abs(x - clip["s"]) for x in starts]))
    j = int(np.argmin([abs(x - clip["e"]) for x in ends]))
    if j < i:
        j = i
    while j > i and ends[j] - starts[i] > max_len:
        j -= 1
    while j + 1 < len(sents) and ends[j] - starts[i] < min_len and ends[j + 1] - starts[i] <= max_len:
        j += 1
    s, e = starts[i], ends[j]
    if e - s < min_len * 0.75:
        return None
    return {**clip, "s": round(max(0, s - 0.08), 3), "e": round(e + 0.25, 3)}


def select(cands: list, sents: list, excluded: list, n: int, min_len: float, max_len: float) -> list:
    snapped = []
    for c in cands:
        c = _snap(c, sents, min_len, max_len)
        if not c:
            continue
        dur = c["e"] - c["s"]
        ex = sum(overlap(c["s"], c["e"], x["s"], x["e"]) for x in excluded)
        if ex > 0.25 * dur:
            continue  # фрагмент в основном из рекламы — выкидываем
        # реклама на краях — подрезаем
        for x in excluded:
            if x["s"] <= c["s"] < x["e"]:
                c["s"] = x["e"]
            if x["s"] < c["e"] <= x["e"]:
                c["e"] = x["s"]
        if c["e"] - c["s"] < min_len * 0.75:
            continue
        snapped.append(c)

    snapped.sort(key=lambda c: c["score"], reverse=True)
    chosen = []
    for c in snapped:
        if all(overlap(c["s"], c["e"], d["s"], d["e"]) < 1.0 for d in chosen):  # ролики не повторяют друг друга
            chosen.append(c)
        if len(chosen) >= n:
            break
    return chosen


def find_highlights(transcript: dict, meta: dict, excluded: list, n: int = 5, min_len: float = 20,
                    max_len: float = 60, llm: str = "auto") -> tuple[list, list]:
    sents = sentences(transcript)
    if not sents:
        raise SystemExit("В видео не распознано речи — резать нечего")
    total = transcript.get("duration") or sents[-1]["e"]
    provider = _provider(llm)
    cands, ads = [], []
    if provider != "none":
        try:
            cands, ads = llm_candidates(provider, meta, sents, excluded, n, min_len, max_len, total)
            ok(f"LLM предложил {len(cands)} фрагментов")
        except Exception as e:
            warn(f"LLM недоступен: {str(e)[:200]}")
    else:
        info("LLM не настроен (.env) — использую эвристику: темп речи, эмоции, «самые пересматриваемые»")

    excluded = excluded + ads
    if not cands:
        cands = heuristic_candidates(sents, transcript, meta, min_len, max_len)
    chosen = select(cands, sents, excluded, n, min_len, max_len)
    if len(chosen) < n and cands and cands[0]["by"] == "llm":
        extra = heuristic_candidates(sents, transcript, meta, min_len, max_len)
        for c in extra:
            c["score"] *= 0.6  # эвристика — только добивка
        chosen = select(chosen + extra, sents, excluded, n, min_len, max_len)
    chosen.sort(key=lambda c: c["s"])
    return chosen, excluded
