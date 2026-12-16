"""Сборка ролика: вырезка пауз (jump-cuts), кроп/фон, субтитры, нормализация звука, кодирование."""
from __future__ import annotations

import shutil
from pathlib import Path

import numpy as np

from .utils import FONTS_DIR, ffmpeg_major, merge_ranges, run

ENCODERS = {
    "x264": ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-profile:v", "high"],
    "x264-hq": ["-c:v", "libx264", "-preset", "slow", "-crf", "18", "-profile:v", "high"],
    "nvenc": ["-c:v", "h264_nvenc", "-preset", "p5", "-rc", "vbr", "-cq", "21", "-b:v", "0"],
    "qsv": ["-c:v", "h264_qsv", "-global_quality", "21"],
    "amf": ["-c:v", "h264_amf", "-quality", "quality", "-rc", "cqp", "-qp_i", "20", "-qp_p", "22"],
}


def keep_intervals(s: float, e: float, words: list[dict], excluded: list[dict],
                   jumpcuts: bool = True, max_pause: float = 0.6, pad: float = 0.15) -> list[list[float]]:
    """Какие куски [s, e] оставить: без длинных пауз и без рекламных вставок."""
    if jumpcuts:
        ws = [w for w in words if w["e"] > s and w["s"] < e]
        spans = merge_ranges([(max(s, w["s"] - pad), min(e, w["e"] + pad)) for w in ws], gap=max_pause - 2 * pad)
        if spans:
            spans[0][0] = s
            spans[-1][1] = e
        else:
            spans = [[s, e]]
    else:
        spans = [[s, e]]
    # вычитаем рекламу
    for x in excluded:
        nxt = []
        for a, b in spans:
            if x["e"] <= a or x["s"] >= b:
                nxt.append([a, b])
                continue
            if x["s"] > a:
                nxt.append([a, x["s"]])
            if x["e"] < b:
                nxt.append([x["e"], b])
        spans = nxt
    return [[round(a, 3), round(b, 3)] for a, b in spans if b - a >= 0.25]


def remap_words(words: list[dict], spans: list[list[float]]) -> list[dict]:
    """Переводим таймкоды слов из исходника во время готового ролика."""
    out, offset = [], 0.0
    for a, b in spans:
        for w in words:
            if a - 0.05 <= w["s"] < b:
                out.append({**w, "s": round(offset + max(0.0, w["s"] - a), 3),
                            "e": round(offset + min(b, w["e"]) - a, 3)})
        offset += b - a
    return out


def remap_path(path: list[tuple], spans: list[list[float]], step: float = 1 / 30) -> list[tuple]:
    if not path:
        return []
    ts = np.array([p[0] for p in path])
    xs = np.array([p[1] for p in path])
    out, offset = [], 0.0
    for a, b in spans:
        t = a
        while t < b:
            out.append((offset + t - a, float(np.interp(t, ts, xs))))
            t += step
        offset += b - a
    # убираем повторы
    dedup = [out[0]]
    for t, x in out[1:]:
        if abs(x - dedup[-1][1]) >= 0.5:
            dedup.append((t, x))
    return dedup


def _cut_graph(spans_rel: list[list[float]], fps_s: str, has_audio: bool,
               volumes: list[float] | None = None) -> tuple[str, str, str, str]:
    """Вырезает куски trim/atrim и склеивает concat — точно до кадра и до сэмпла.
    Видео и звук собираются отдельными цепочками (звук нужен ещё и для замера громкости).
    На стыках звука — микро-фейды 10 мс, чтобы не было щелчков."""
    n = len(spans_rel)
    v = [f"[0:v]fps={fps_s}" + (f",split={n}" + "".join(f"[vs{i}]" for i in range(n)) if n > 1 else "[vs0]")]
    vcat = ""
    for i, (a, b) in enumerate(spans_rel):
        v.append(f"[vs{i}]trim=start={a:.4f}:end={b:.4f},setpts=PTS-STARTPTS[vt{i}]")
        vcat += f"[vt{i}]"
    v.append(vcat + f"concat=n={n}:v=1:a=0[vc]")
    if not has_audio:
        return ";".join(v), "[vc]", "", ""
    a_ = ["[0:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo"
          + (f",asplit={n}" + "".join(f"[as{i}]" for i in range(n)) if n > 1 else "[as0]")]
    acat = ""
    for i, (a, b) in enumerate(spans_rel):
        fo = max(0.0, b - a - 0.012)
        vol = f",volume={volumes[i]:.3f}" if volumes and volumes[i] != 1 else ""
        a_.append(f"[as{i}]atrim=start={a:.4f}:end={b:.4f},asetpts=PTS-STARTPTS{vol},"
                  f"afade=t=in:d=0.01,afade=t=out:st={fo:.4f}:d=0.01[at{i}]")
        acat += f"[at{i}]"
    a_.append(acat + f"concat=n={n}:v=0:a=1[ac]")
    return ";".join(v), "[vc]", ";".join(a_), "[ac]"


LOUD = "I=-14:TP=-1.5:LRA=11"


def _measure_loudness(inputs: list, agraph: str, alabel: str, workdir: Path) -> dict | None:
    """Первый проход loudnorm: меряем громкость, чтобы во втором применить ровное усиление без «качелей» в начале."""
    import json as _json
    import re as _re
    try:
        proc = run(["ffmpeg", "-hide_banner", "-nostats", "-v", "info"] + inputs
                   + ["-filter_complex", f"{agraph};{alabel}loudnorm={LOUD}:print_format=json[m]",
                      "-map", "[m]", "-f", "null", "-"], cwd=workdir)
        js = _re.findall(r"\{[^{}]*\"input_i\"[^{}]*\}", proc.stderr or "")
        if not js:
            return None
        d = _json.loads(js[-1])
        if any(d.get(k) in (None, "-inf", "inf") for k in ("input_i", "input_tp", "input_lra", "input_thresh")):
            return None
        return d
    except Exception:
        return None


def render_clip(src: Path, out: Path, workdir: Path, name: str, spans: list[list[float]],
                layout: str, src_info: dict, ass_file: Path, crop_w: int = 0,
                cam_path: list[tuple] | None = None, encoder: str = "x264", volumes: list[float] | None = None,
                voice: dict | None = None):
    """spans — интервалы в секундах исходника; cam_path — [(t_выход, x)] для режима crop.
    volumes — громкость оригинала по кускам; voice — {"file", "delay", "duck_until"} озвучка поверх начала."""
    fonts = workdir / "fonts"
    if not fonts.exists():
        shutil.copytree(FONTS_DIR, fonts)

    fps = min(60.0, src_info["fps"])
    fps_s = "30000/1001" if abs(fps - 29.97) < 0.02 else ("60000/1001" if abs(fps - 59.94) < 0.02 else f"{fps:.3f}")
    fr = 30000 / 1001 if fps_s == "30000/1001" else (60000 / 1001 if fps_s == "60000/1001" else fps)
    t0 = spans[0][0]
    # границы кусков выравниваем по кадрам — тогда звук и видео не разъезжаются
    rel, vols = [], []
    for k, (a, b) in enumerate(spans):
        a2, b2 = round((a - t0) * fr) / fr, round((b - t0) * fr) / fr
        if b2 - a2 >= 2 / fr:
            rel.append([a2, b2])
            vols.append(volumes[k] if volumes else 1.0)
    dur = rel[-1][1]
    has_audio = src_info.get("has_audio", True)
    cut, vlabel, agraph, alabel = _cut_graph(rel, fps_s, has_audio, vols)
    ass = f"ass={ass_file.name}:fontsdir=fonts"

    if layout == "crop":
        cmd_file = workdir / f"{name}_cam.txt"
        lines = [f"{t:.3f} crop@cam x {int(round(x))};" for t, x in (cam_path or [])]
        cmd_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
        x0 = int(round(cam_path[0][1])) if cam_path else (src_info["width"] - crop_w) // 2
        vchain = (f"{vlabel}sendcmd=f={cmd_file.name},crop@cam=w={crop_w}:h={src_info['height'] // 2 * 2}"
                  f":x={x0}:y=0,scale=1080:1920:flags=lanczos,setsar=1,{ass}[v]")
    else:
        # исходник по центру, сзади — его же размытая и затемнённая копия
        fg_y = 840
        vchain = (f"{vlabel}split=2[bgsrc][fgsrc];"
                  f"[bgsrc]scale=270:480:force_original_aspect_ratio=increase,crop=270:480,"
                  f"boxblur=12:2,scale=1080:1920,eq=brightness=-0.18:saturation=1.15[bg];"
                  f"[fgsrc]scale=1080:-2:flags=lanczos[fg];"
                  f"[bg][fg]overlay=x=0:y='max(0,{fg_y}-h/2)',setsar=1,{ass}[v]")

    graph = cut + ";" + vchain
    maps = ["-map", "[v]"]
    inputs = ["-ss", f"{t0:.3f}", "-t", f"{dur + 0.1:.3f}", "-i", str(src)]
    if has_audio:
        if voice:
            inputs += ["-i", str(voice["file"])]
            ms = int(round(voice.get("delay", 0.15) * 1000))
            duck = ""
            if voice.get("duck_until"):
                duck = f",volume=0.14:enable='between(t,0,{voice['duck_until']:.2f})'"
            agraph += (f";{alabel}anull{duck}[orig]"
                       f";[1:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,"
                       f"adelay=delays={ms}:all=1,volume=1.15[vo]"
                       f";[orig][vo]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[mix]")
            alabel = "[mix]"
        # громкость под площадки (-14 LUFS) в два прохода: ровно с первой секунды, без «подкачки»
        m = _measure_loudness(inputs, agraph, alabel, workdir)
        if m:
            # постоянное усиление до -14 LUFS + лимитер пиков: громкость не «гуляет» от начала к концу
            gain = max(-12.0, min(20.0, -14.0 - float(m["input_i"])))
            ln = f"volume={gain:.2f}dB,alimiter=limit=0.84:attack=5:release=60:level=disabled:latency=1"
        else:
            ln = f"loudnorm={LOUD}"
        # звук ровно той же длины, что и видео, и строго с нулевой отметки — так площадки не «рвут» начало
        # Метки времени звука пересчитываем заново по числу сэмплов (N/SR/TB): некоторые сборки ffmpeg
        # выдают из фильтров громкости «рваные» метки в первые 3 секунды. Обычный плеер этого не замечает,
        # а YouTube при перекодировании превращает их в кашу и тишину в начале ролика.
        graph += (f";{agraph};{alabel}{ln},aresample=48000,asetpts=N/SR/TB,"
                  f"apad,atrim=end={sum(b - a for a, b in rel):.4f},asetpts=N/SR/TB,afade=t=in:d=0.02[a]")
        maps += ["-map", "[a]"]

    graph_file = workdir / f"{name}_graph.txt"
    graph_file.write_text(graph, encoding="utf-8")
    graph_arg = ["-/filter_complex", graph_file.name] if ffmpeg_major() >= 7 else ["-filter_complex_script", graph_file.name]

    cmd = (["ffmpeg", "-y", "-v", "error"] + inputs + graph_arg + maps + ENCODERS.get(encoder, ENCODERS["x264"])
           # ключевой кадр каждую секунду — плееры и площадки стартуют и перематывают без подвисаний
           + ["-g", str(int(round(fr))), "-keyint_min", str(int(round(fr / 2)))]
           + (["-level:v", "4.2"] if encoder.startswith("x264") else [])
           + ["-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
              "-metadata", "comment=made with shorts-maker", str(out)])
    run(cmd, cwd=workdir)
    if has_audio:
        jumps = audio_gaps(out)
        if jumps:
            from .utils import warn
            warn(f"в звуке найдены разрывы меток времени ({jumps}) — площадка может «порвать» звук")
    return out


def audio_gaps(path: Path) -> int:
    """Проверка готового файла: метки времени звука должны идти подряд без скачков."""
    try:
        out = run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_packets", "-of", "csv=p=0",
                   "-show_entries", "packet=pts_time,duration_time", path]).stdout
        rows = []
        for line in out.splitlines():
            parts = line.strip().split(",")
            if len(parts) >= 2 and parts[0] not in ("", "N/A") and parts[1] not in ("", "N/A"):
                rows.append((float(parts[0]), float(parts[1])))
        return sum(1 for i in range(1, len(rows)) if abs(rows[i][0] - rows[i - 1][0] - rows[i - 1][1]) > 0.002)
    except Exception:
        return 0
