"""Поиск рекламных вставок и мусора: SponsorBlock + анализ текста."""
from __future__ import annotations

import re

import requests

from .utils import fmt_ts, info, merge_ranges, ok, warn

SB_CATEGORIES = ["sponsor", "selfpromo", "interaction", "intro", "outro", "preview",
                 "music_offtopic", "filler"]
SB_NAMES = {
    "sponsor": "реклама", "selfpromo": "самопиар", "interaction": "«подпишись/лайк»",
    "intro": "заставка", "outro": "концовка", "preview": "превью", "music_offtopic": "музыка",
    "filler": "вода/оффтоп",
}


def sponsorblock(video_id: str | None) -> list[dict]:
    if not video_id or video_id.startswith("local_"):
        return []
    try:
        r = requests.get(
            "https://sponsor.ajay.app/api/skipSegments",
            params={"videoID": video_id, "categories": str(SB_CATEGORIES).replace("'", '"')},
            timeout=10,
        )
        if r.status_code == 404:
            info("SponsorBlock: разметки для видео нет")
            return []
        r.raise_for_status()
        out = [{"s": float(x["segment"][0]), "e": float(x["segment"][1]), "kind": x["category"], "src": "sponsorblock"}
               for x in r.json()]
        if out:
            ok("SponsorBlock: " + ", ".join(f"{SB_NAMES.get(x['kind'], x['kind'])} {fmt_ts(x['s'])}–{fmt_ts(x['e'])}" for x in out))
        return out
    except Exception as e:
        warn(f"SponsorBlock недоступен ({type(e).__name__}) — ищу рекламу по тексту")
        return []


# Сильные маркеры — одного достаточно; слабые — нужно несколько рядом
STRONG = [
    r"промокод", r"по промо", r"спонсор", r"партн[её]р(?:ом)? (?:этого|сегодняшнего) (?:видео|выпуска)",
    r"рекламн\w+ (?:интеграц|пауз|блок)", r"реклама", r"ссылк\w* в описании", r"ссылк\w* под видео",
    r"переходи(?:те)? по ссылке", r"скидк\w* по", r"первый месяц бесплатно",
    r"promo ?code", r"use (?:my )?code", r"sponsor(?:ed)?", r"link in (?:the )?description",
    r"this video is (?:brought|sponsored)", r"check out .{0,30} (?:link|below)",
]
WEAK = [
    r"скидк", r"бесплатн", r"подписк", r"оформи", r"регистрир", r"приложени", r"по ссылке",
    r"подпис\w+ на канал", r"став\w+ лайк", r"колокольч", r"телеграм", r"бонус", r"кэшбэк", r"vpn",
    r"discount", r"free trial", r"subscribe", r"download", r"sign up", r"bonus",
]
STRONG_RE = re.compile("|".join(STRONG), re.I)
WEAK_RE = re.compile("|".join(WEAK), re.I)


def text_ads(transcript: dict) -> list[dict]:
    """Грубый детектор рекламных интеграций по словам-маркерам."""
    hits = []
    for s in transcript["segments"]:
        t = s["text"]
        score = 2 * len(STRONG_RE.findall(t)) + len(WEAK_RE.findall(t))
        if score:
            hits.append((s["s"], s["e"], score))
    if not hits:
        return []
    # кластеризуем попадания, расположенные ближе 25 с друг к другу
    clusters, cur = [], [hits[0]]
    for h in hits[1:]:
        if h[0] - cur[-1][1] <= 25:
            cur.append(h)
        else:
            clusters.append(cur)
            cur = [h]
    clusters.append(cur)
    out = []
    for c in clusters:
        total = sum(x[2] for x in c)
        if total >= 3:
            out.append({"s": max(0.0, c[0][0] - 4), "e": c[-1][1] + 4, "kind": "sponsor", "src": "text"})
    if out:
        ok("По тексту похоже на рекламу: " + ", ".join(f"{fmt_ts(x['s'])}–{fmt_ts(x['e'])}" for x in out))
    return out


def find_excluded(video_id: str | None, transcript: dict) -> list[dict]:
    segs = sponsorblock(video_id) + text_ads(transcript)
    merged = merge_ranges([(x["s"], x["e"]) for x in segs], gap=2)
    return [{"s": s, "e": e} for s, e in merged]
