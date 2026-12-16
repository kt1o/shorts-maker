"""shorts-maker: YouTube → вертикальные нарезки с субтитрами."""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from . import cover, download, highlights, reframe, render, sponsors, subtitles, transcribe, voice
from .utils import (ROOT, Timer, event, fail, ffprobe, fmt_ts, info, load_dotenv, load_json, ok,
                    progress, require_binary, run, save_json, slugify, step, warn)


def parse_args(argv=None):
    p = argparse.ArgumentParser(
        prog="shorts-maker",
        description="Делает из длинного видео вертикальные ролики 9:16 с субтитрами для Shorts/TikTok/Reels.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    p.add_argument("source", help="ссылка на YouTube или путь к видеофайлу")
    p.add_argument("-n", "--clips", type=int, default=5, help="сколько роликов сделать")
    p.add_argument("--min", dest="min_len", type=float, default=20, help="мин. длина ролика, с")
    p.add_argument("--max", dest="max_len", type=float, default=60, help="макс. длина ролика, с")
    p.add_argument("--style", choices=list(subtitles.PRESETS), default="bold", help="стиль субтитров")
    p.add_argument("--layout", choices=["auto", "crop", "blur"], default="auto",
                   help="crop — кадрирование по лицу, blur — видео целиком на размытом фоне")
    p.add_argument("--lang", default=None, help="язык речи (ru, en…); по умолчанию определяется сам")
    p.add_argument("--whisper", default="auto",
                   help="модель Whisper: tiny/base/small/medium/large-v3/large-v3-turbo (auto: turbo на GPU, small на CPU)")
    p.add_argument("--device", choices=["auto", "cpu", "cuda"], default="auto")
    p.add_argument("--llm", choices=["auto", "anthropic", "openai", "none"], default="auto",
                   help="чем искать моменты; none — только эвристика")
    p.add_argument("--no-hook", action="store_true", help="не ставить плашку-заголовок в начале")
    p.add_argument("--no-jumpcuts", action="store_true", help="не вырезать паузы внутри роликов")
    p.add_argument("--pause", type=float, default=0.6, help="паузы длиннее этого (с) вырезаются")
    p.add_argument("--voice", action="store_true", help="озвучить фразу-завязку в начале каждого ролика")
    p.add_argument("--voice-name", default=voice.DEFAULT_VOICE, help="голос: " + ", ".join(voice.VOICES))
    p.add_argument("--voice-rate", type=int, default=8, help="скорость речи в %% (-30…+40)")
    p.add_argument("--voice-engine", choices=["auto", "edge", "piper", "elevenlabs", "yandex"], default="auto",
                   help="elevenlabs/yandex — реалистичные голоса; auto — Microsoft, при сбое офлайн Piper; piper — только офлайн")
    p.add_argument("--no-cover", action="store_true", help="не делать обложки")
    p.add_argument("--keep-ads", action="store_true", help="не искать и не вырезать рекламу")
    p.add_argument("--encoder", choices=list(render.ENCODERS), default="x264",
                   help="nvenc/qsv/amf — кодирование на видеокарте NVIDIA/Intel/AMD")
    p.add_argument("--plan-only", action="store_true",
                   help="только найти моменты и сохранить план (work/<id>/plan.json) — можно поправить руками")
    p.add_argument("--replan", action="store_true", help="заново искать моменты, игнорируя сохранённый план")
    p.add_argument("--only", default=None, help="отрендерить только эти номера из плана, напр. 1,3")
    p.add_argument("--height", type=int, default=1080,
                   help="макс. качество скачивания; 1440/2160 дают более чёткий кроп, но качаются дольше")
    p.add_argument("--cookies-from", default=None,
                   help="брать cookies из браузера (chrome/firefox/edge) — если YouTube просит войти")
    p.add_argument("-o", "--out", default=str(ROOT / "output"), help="папка для готовых роликов")
    p.add_argument("--work", default=str(ROOT / "work"), help="папка для рабочих файлов (скачанные видео, текст, озвучка)")
    return p.parse_args(argv)


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = parse_args(argv)
    load_dotenv()
    require_binary("ffmpeg")
    require_binary("ffprobe")
    if args.min_len >= args.max_len:
        raise SystemExit("--min должен быть меньше --max")

    job = download.job_id_for(args.source)
    work = Path(args.work).expanduser() / job
    work.mkdir(parents=True, exist_ok=True)
    event(type="job", job=job)

    step("1/5 Получаю видео")
    video, meta = download.fetch(args.source, work, args.height, args.cookies_from)
    src = ffprobe(video)
    event(type="meta", job=job, title=meta.get("title"))
    info(f"{src['width']}×{src['height']}, {src['fps']:.2f} fps, {fmt_ts(src['duration'])}")

    step("2/5 Распознаю речь")
    with Timer() as t:
        tr = transcribe.transcribe(video, work, args.whisper, args.lang, args.device)
    if t.dt > 5:
        info(f"заняло {t.dt / 60:.1f} мин")
    words = transcribe.all_words(tr)

    step("3/5 Ищу рекламу и интересные моменты")
    plan_path = work / "plan.json"
    plan = None if args.replan else load_json(plan_path)
    params = {"n": args.clips, "min": args.min_len, "max": args.max_len, "ads": not args.keep_ads}
    if plan and plan.get("params") != params and not args.only:
        info("Параметры изменились — ищу моменты заново")
        plan = None
    if plan:
        ok(f"План из {plan_path.name} ({len(plan['clips'])} роликов). --replan чтобы пересчитать")
        clips, excluded = plan["clips"], plan["excluded"]
    else:
        excluded = [] if args.keep_ads else sponsors.find_excluded(meta.get("id"), tr)
        clips, excluded = highlights.find_highlights(tr, meta, excluded, args.clips, args.min_len,
                                                     args.max_len, args.llm)
        save_json(plan_path, {"params": params, "video": meta.get("title"), "clips": clips, "excluded": excluded,
                              "style": args.style, "layout": args.layout})

    if not clips:
        fail("Не нашёл подходящих фрагментов. Попробуй уменьшить --min или увеличить --max.")
        return 1
    for i, c in enumerate(clips, 1):
        print(f"  {i:>2}. [{fmt_ts(c['s'])}–{fmt_ts(c['e'])}] {c['e'] - c['s']:.0f}с  "
              f"★{c['score']:.0f}  {c.get('title') or ''}")
    if args.plan_only:
        ok(f"План сохранён: {plan_path}\n    Поправь start/end (s/e) или тексты и запусти без --plan-only.")
        return 0

    only = {int(x) for x in args.only.split(",")} if args.only else None
    out_dir = Path(args.out).expanduser() / slugify(meta.get("title") or job, 50)
    out_dir.mkdir(parents=True, exist_ok=True)
    thumbs = work / "thumbs"
    thumbs.mkdir(exist_ok=True)
    # при перерендере отдельных роликов сохраняем остальные результаты
    prev = {r.get("n"): r for r in (load_json(out_dir / "clips.json") or []) if only}

    todo = [i for i in range(1, len(clips) + 1) if not only or i in only]
    pl0 = load_json(plan_path) or {}
    if pl0 and pl0.get("voice_on") != args.voice and not only:
        pl0["voice_on"] = args.voice
        save_json(plan_path, pl0)
    if args.voice:
        lines = highlights.voice_lines([c if i in todo else {**c, "voice": "-"} for i, c in enumerate(clips, 1)],
                                       highlights.sentences(tr), meta, args.llm)
        if lines:
            for n, line in lines.items():
                clips[n - 1]["voice"] = line
            pl = load_json(plan_path) or {}
            if pl.get("clips") and len(pl["clips"]) == len(clips):
                for n, line in lines.items():
                    pl["clips"][n - 1]["voice"] = line
                save_json(plan_path, pl)
            ok(f"Придумал фразы для озвучки: {len(lines)}")

    step("4/5 Монтирую ролики")
    results = dict(prev)
    for k, i in enumerate(todo):
        c = clips[i - 1]
        name = f"clip{i:02d}"
        info(f"[{i}/{len(clips)}] {c.get('title') or fmt_ts(c['s'])}")
        progress(100 * k / len(todo), f"Ролик {k + 1} из {len(todo)}")
        spans = render.keep_intervals(c["s"], c["e"], words, excluded,
                                      not (c.get("no_jumpcuts", args.no_jumpcuts)), args.pause)
        if not spans:
            warn("пусто после вырезки — пропускаю")
            continue
        style = c.get("style") or args.style
        want = c.get("layout_override") or args.layout

        # ---- озвучка фразы-завязки
        vo, volumes, vo_words, hook_sec = None, None, [], 3.2
        line = (c.get("voice") or "").strip()
        if args.voice and line and not c.get("no_voice"):
            try:
                info("озвучиваю фразу…")
                vo = voice.synth(line, work / "voice", args.voice_name, args.voice_rate, args.voice_engine)
            except Exception as e:
                warn(f"озвучка не получилась, монтирую без неё: {str(e)[:200]}")
        if vo:
            delay = 0.15
            need = vo["duration"] + delay + 0.25
            pre_s = c["s"] - need
            clean = pre_s >= 0 and all(x["e"] <= pre_s or x["s"] >= c["s"] for x in excluded)
            if clean:  # фраза звучит на кадрах прямо перед моментом, оригинал приглушён
                spans = [[round(pre_s, 3), spans[0][0]]] + spans
                volumes = [0.14] + [1.0] * (len(spans) - 1)
                vo["duck_until"] = 0
            else:  # перед моментом нет подходящих кадров — приглушаем начало самого ролика
                vo["duck_until"] = need
            vo["delay"] = delay
            vo_words = [{**w, "s": w["s"] + delay, "e": w["e"] + delay} for w in vo["words"]]
            hook_sec = max(3.2, need + 0.3)
        out_dur = sum(b - a for a, b in spans)

        samples = [] if want == "blur" else reframe.analyze(video, spans[0][0], spans[-1][1])
        layout = reframe.choose_layout(samples, src["width"], src["height"], want)
        crop_w, cam = 0, None
        if layout == "crop":
            crop_w, path = reframe.camera_path(samples, src["width"], src["height"])
            cam = render.remap_path(path, spans)

        clip_words = render.remap_words(
            [w for w in words if (c["s"] if vo else c["s"] - 0.1) <= w["s"] < c["e"]], spans)
        if vo and vo.get("duck_until"):
            clip_words = [w for w in clip_words if w["s"] >= vo["duck_until"]]
        hook = "" if args.no_hook or c.get("no_hook") else (c.get("hook") or "")
        ass = subtitles.build_ass(vo_words + clip_words, work / f"{name}.ass", style, layout, hook, out_dur,
                                  hook_seconds=hook_sec)

        fname = f"{i:02d}_{slugify(c.get('title') or name, 50)}.mp4"
        old = results.get(i)
        if old and old.get("file") != fname and (out_dir / old["file"]).exists():
            (out_dir / old["file"]).unlink()
        with Timer() as t:
            render.render_clip(video, out_dir / fname, work, name, spans, layout, src, ass, crop_w, cam,
                               args.encoder, volumes=volumes, voice=vo)
        # ---- обложка
        cover_name = None
        if not args.no_cover:
            cover_name = Path(fname).stem + "_cover.jpg"
            if old and old.get("cover_file") and old["cover_file"] != cover_name and (out_dir / old["cover_file"]).exists():
                (out_dir / old["cover_file"]).unlink()
            try:
                body = [s for s in spans if not volumes or s is not spans[0]] or spans
                cover.make_cover(video, out_dir / cover_name, cover.cover_text_fallback(c), body, layout,
                                 at=c.get("cover_t"), variant=c.get("cover_variant", i - 1))
            except Exception as e:
                warn(f"обложка не получилась: {str(e)[:150]}")
                cover_name = None
        try:  # превью для интерфейса: обложка, а если её нет — кадр из ролика
            src_thumb = out_dir / cover_name if cover_name else out_dir / fname
            run(["ffmpeg", "-y", "-v", "error"] + ([] if cover_name else ["-ss", "1.2"]) + ["-i", src_thumb,
                 "-frames:v", "1", "-vf", "scale=360:-2", "-q:v", "4", thumbs / f"{name}.jpg"])
        except Exception:
            pass
        cuts = len(spans) - 1 - (1 if volumes else 0)
        ok(f"{fname}  ({out_dur:.0f}с, {'кадр по лицу' if layout == 'crop' else 'размытый фон'}"
           f"{f', вырезано пауз: {cuts}' if cuts else ''}, {t.dt:.0f}с)")
        results[i] = {**c, "n": i, "file": fname, "duration": round(out_dur, 1), "layout": layout,
                      "style": style, "thumb": f"thumbs/{name}.jpg", "cuts": cuts,
                      "voiced": bool(vo), "cover_file": cover_name}
        event(type="clip", n=i, file=fname)

    results = [results[k] for k in sorted(results)]
    step("5/5 Тексты для публикации")
    lines = []
    for r in results:
        tags = list(dict.fromkeys((r.get("hashtags") or []) + ["#shorts"]))
        lines += [f"=== {r['file']} ({r['duration']:.0f} с) ===",
                  f"Название: {r.get('title') or ''}",
                  f"Описание: {(r.get('description') or '').strip()}",
                  f"Хэштеги: {' '.join(tags)}",
                  f"Источник: {meta.get('url') or meta.get('source')} @ {fmt_ts(r['s'])}", ""]
    (out_dir / "publish.txt").write_text("\n".join(lines), encoding="utf-8")
    save_json(out_dir / "clips.json", results)
    save_json(work / "result.json", {"out_dir": str(out_dir.resolve()), "count": len(results),
                                     "finished": time.time(), "source": args.source})
    ok(f"Готово! {len(results)} роликов в папке: {out_dir}")
    event(type="done", out_dir=str(out_dir.resolve()), job=job)
    return 0


if __name__ == "__main__":
    sys.exit(main())
