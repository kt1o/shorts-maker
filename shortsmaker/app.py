"""Графическое приложение Shorts Maker: локальный сервер + окно (pywebview) или браузер."""
from __future__ import annotations

import json
import mimetypes
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

from .utils import FONTS_DIR, ROOT, load_json, save_json, slugify

DEFAULT_WORK = ROOT / "work"
DEFAULT_OUT = ROOT / "output"
UI = Path(__file__).resolve().parent / "ui"
SETTINGS = ROOT / "settings.json"
ENV = ROOT / ".env"
IS_WIN = os.name == "nt"
NO_WINDOW = 0x08000000 if IS_WIN else 0

DEFAULTS = {
    "clips": 5, "min": 20, "max": 60, "style": "bold", "layout": "auto", "hook": True,
    "jumpcuts": True, "ads": True, "whisper": "auto", "encoder": "x264", "lang": "", "llm": True,
    "height": 1080, "voice": False, "voice_name": "dmitry", "voice_rate": 8, "voice_engine": "auto",
    "eleven_voice": "", "eleven_voice_name": "", "eleven_model": "eleven_multilingual_v2", "yandex_voice": "filipp",
    "yandex_role": "",
    "platforms": ["yt", "tt", "ig"], "work_dir": "", "output_dir": "",
}
PUB = ROOT / "publish.json"
PLATFORMS = {"yt": "YouTube Shorts", "tt": "TikTok", "ig": "Instagram Reels"}

PROVIDERS = {
    "deepseek": {"base": "https://api.deepseek.com", "model": "deepseek-chat"},
    "openrouter": {"base": "https://openrouter.ai/api/v1", "model": ""},
    "ollama": {"base": "http://localhost:11434/v1", "model": "qwen2.5:14b"},
    "openai": {"base": "https://api.openai.com/v1", "model": ""},
    "anthropic": {"base": "", "model": "claude-sonnet-5-5"},
    "custom": {"base": "", "model": ""},
}

for _ext, _type in ((".mp4", "video/mp4"), (".webm", "video/webm"), (".mkv", "video/webm"), (".mov", "video/mp4"),
                    (".m4v", "video/mp4"), (".jpg", "image/jpeg"), (".png", "image/png"), (".ttf", "font/ttf"),
                    (".js", "text/javascript"), (".css", "text/css"), (".svg", "image/svg+xml"),
                    (".html", "text/html; charset=utf-8")):
    mimetypes.add_type(_type, _ext)  # реестр Windows иногда отдаёт неправильные типы

ANSI = re.compile(r"\x1b\[[0-9;]*m")
STAGE_RANGES = {1: (0, 10), 2: (10, 60), 3: (60, 70), 4: (70, 98), 5: (98, 100)}


# ================================================================ настройки и .env

def read_env() -> dict:
    out = {}
    if ENV.exists():
        for line in ENV.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def env_update(updates: dict):
    """Меняет/удаляет ключи в .env, не трогая остальные строки. Значение None — удалить."""
    lines = ENV.read_text(encoding="utf-8", errors="replace").splitlines() if ENV.exists() else []
    out, seen = [], set()
    for line in lines:
        k = line.split("=", 1)[0].strip() if "=" in line and not line.strip().startswith("#") else None
        if k in updates:
            seen.add(k)
            if updates[k] is not None:
                out.append(f"{k}={updates[k]}")
            continue
        out.append(line)
    for k, v in updates.items():
        if k not in seen and v is not None:
            out.append(f"{k}={v}")
    ENV.write_text("\n".join(out).strip() + "\n", encoding="utf-8")


def write_env(provider: str, base: str, key: str, model: str):
    upd = {k: None for k in ("ANTHROPIC_API_KEY", "ANTHROPIC_MODEL", "LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL",
                             "OPENAI_API_KEY")}
    if provider == "anthropic":
        upd.update({"ANTHROPIC_API_KEY": key, "ANTHROPIC_MODEL": model or "claude-sonnet-5-5"})
    elif provider != "none":
        upd.update({"LLM_BASE_URL": base, "LLM_API_KEY": key, "LLM_MODEL": model})
    env_update(upd)


def mask(key: str) -> str:
    return f"{key[:5]}…{key[-4:]}" if key and len(key) > 12 else ("•" * len(key) if key else "")


def get_settings() -> dict:
    st = load_json(SETTINGS, {}) or {}
    defaults = {**DEFAULTS, **st.get("defaults", {})}
    env = read_env()
    if env.get("ANTHROPIC_API_KEY"):
        provider, base, key, model = "anthropic", "", env["ANTHROPIC_API_KEY"], env.get("ANTHROPIC_MODEL", "")
    else:
        base, key, model = env.get("LLM_BASE_URL", ""), env.get("LLM_API_KEY", env.get("OPENAI_API_KEY", "")), env.get("LLM_MODEL", "")
        provider = next((p for p, v in PROVIDERS.items() if v["base"] and v["base"] == base.rstrip("/")), "custom" if base else "none")
    from .voice import VOICES, YANDEX_VOICES, ELEVEN_MODELS
    defaults["work_dir_eff"], defaults["output_dir_eff"] = str(work_root().resolve()), str(out_root().resolve())
    tts = {"eleven_key": mask(env.get("ELEVENLABS_API_KEY", "")), "has_eleven": bool(env.get("ELEVENLABS_API_KEY")),
           "yandex_key": mask(env.get("YANDEX_TTS_API_KEY", "")), "has_yandex": bool(env.get("YANDEX_TTS_API_KEY")),
           "yandex_voices": YANDEX_VOICES, "eleven_models": ELEVEN_MODELS}
    return {"tts": tts, "defaults": defaults, "llm": {"provider": provider, "base": base, "key": mask(key), "has_key": bool(key),
                                          "model": model}, "providers": PROVIDERS,
            "voices": {k: v[1] for k, v in VOICES.items()}}


def _check_dir(p: str) -> str:
    if not p:
        return ""
    path = Path(p).expanduser()
    if not path.is_absolute():
        raise ValueError(f"Нужен полный путь к папке: {p}")
    path.mkdir(parents=True, exist_ok=True)
    test = path / ".shorts_write_test"
    try:
        test.write_text("ok", encoding="utf-8")
        test.unlink()
    except Exception:
        raise ValueError(f"В папку нельзя записывать: {path}")
    return str(path)


def _move_tree(src: Path, dst: Path) -> int:
    """Переносит содержимое src в dst (то, чего там ещё нет). Возвращает число перенесённых элементов."""
    if not src.exists() or src.resolve() == dst.resolve():
        return 0
    if dst.resolve().is_relative_to(src.resolve()):
        raise ValueError("Новая папка не может быть внутри старой")
    dst.mkdir(parents=True, exist_ok=True)
    n = 0
    for item in list(src.iterdir()):
        target = dst / item.name
        if not target.exists():
            shutil.move(str(item), str(target))
            n += 1
    return n


def _fix_paths(old: Path, new: Path, keys: tuple):
    """После переноса правим абсолютные пути внутри info.json/result.json проектов."""
    o, nw = str(old.resolve()), str(new.resolve())
    for d in work_root().iterdir() if work_root().exists() else []:
        for name in ("info.json", "result.json"):
            f = d / name
            js = load_json(f) if f.exists() else None
            if not js:
                continue
            changed = False
            for k in keys:
                v = js.get(k)
                if isinstance(v, str) and v.startswith(o):
                    js[k] = nw + v[len(o):]
                    changed = True
            if changed:
                save_json(f, js)


def save_settings(data: dict):
    st = load_json(SETTINGS, {}) or {}
    if "defaults" in data and ("work_dir" in data["defaults"] or "output_dir" in data["defaults"]):
        dd = data["defaults"]
        new_work = _check_dir(dd.get("work_dir", st.get("defaults", {}).get("work_dir", "")))
        new_out = _check_dir(dd.get("output_dir", st.get("defaults", {}).get("output_dir", "")))
        if data.get("move"):
            if any(t.status in ("queued", "running") for t in RUNNER.tasks):
                raise ValueError("Сейчас идёт обработка — перенесу папки, когда очередь закончится")
            old_work, old_out = work_root(), out_root()
            nw = Path(new_work) if new_work else DEFAULT_WORK
            no = Path(new_out) if new_out else DEFAULT_OUT
            _move_tree(old_work, nw)
            _move_tree(old_out, no)
            st.setdefault("defaults", {}).update({"work_dir": new_work, "output_dir": new_out})
            save_json(SETTINGS, st)
            _fix_paths(old_work, nw, ("_file",))
            _fix_paths(old_out, no, ("out_dir",))
        data["defaults"]["work_dir"], data["defaults"]["output_dir"] = new_work, new_out
    if "defaults" in data:
        st["defaults"] = {**DEFAULTS, **st.get("defaults", {}),
                          **{k: v for k, v in data["defaults"].items() if k in DEFAULTS}}
    save_json(SETTINGS, st)
    if "tts" in data:
        t = data["tts"]
        upd = {}
        for field, envk in (("eleven_key", "ELEVENLABS_API_KEY"), ("yandex_key", "YANDEX_TTS_API_KEY")):
            v = (t.get(field) or "").strip()
            if v and "…" not in v and set(v) != {"•"}:
                upd[envk] = v
            elif t.get(field) == "":
                pass
        d = {**DEFAULTS, **(load_json(SETTINGS, {}) or {}).get("defaults", {})}
        upd["ELEVENLABS_MODEL"] = t.get("eleven_model") or d.get("eleven_model") or None
        upd["YANDEX_TTS_ROLE"] = (t.get("yandex_role") if "yandex_role" in t else d.get("yandex_role")) or None
        env_update(upd)
    if "llm" in data:
        l = data["llm"]
        env = read_env()
        old_key = env.get("ANTHROPIC_API_KEY") or env.get("LLM_API_KEY") or env.get("OPENAI_API_KEY") or ""
        key = (l.get("key") or "").strip()
        if not key or "…" in key or set(key) == {"•"}:
            key = old_key
        prov = l.get("provider", "none")
        base = (l.get("base") or PROVIDERS.get(prov, {}).get("base", "")).strip()
        model = (l.get("model") or PROVIDERS.get(prov, {}).get("model", "")).strip()
        write_env(prov, base, key, model)


def test_llm() -> dict:
    from . import highlights
    env = read_env()
    for k in ("ANTHROPIC_API_KEY", "ANTHROPIC_MODEL", "LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL", "OPENAI_API_KEY"):
        os.environ.pop(k, None)
    os.environ.update(env)
    prov = highlights._provider("auto")
    if prov == "none":
        return {"ok": False, "text": "Нейросеть не настроена"}
    t = time.time()
    try:
        ans = highlights.call_llm(prov, "Отвечай кратко.", 'Ответь JSON: {"ok": true, "hello": "привет"}')
        res = {"ok": True, "text": f"Работает ({time.time() - t:.1f} с): {ans.strip()[:80]}"}
    except Exception as e:
        return {"ok": False, "text": str(e)[:300]}
    base = env.get("LLM_BASE_URL", "")
    if "deepseek" in base:
        try:
            import requests
            r = requests.get(base.rstrip("/") + "/user/balance",
                             headers={"Authorization": f"Bearer {env.get('LLM_API_KEY', '')}"}, timeout=15).json()
            bi = (r.get("balance_infos") or [{}])[0]
            res["balance"] = f"{bi.get('total_balance', '?')} {bi.get('currency', '')}"
        except Exception:
            pass
    return res


# ================================================================ задачи

def voice_for(o: dict) -> str:
    eng = o.get("voice_engine") or "auto"
    if eng == "elevenlabs":
        return o.get("eleven_voice") or ""
    if eng == "yandex":
        return o.get("yandex_voice") or "filipp"
    return o.get("voice_name") or "dmitry"


class Task:
    def __init__(self, kind: str, source: str, opts: dict, only: str | None = None, title: str = ""):
        self.id = uuid.uuid4().hex[:10]
        self.kind, self.source, self.opts, self.only = kind, source, opts, only
        self.job: str | None = None
        self.title = title or source
        self.status = "queued"
        self.stage, self.stage_text, self.stage_pct, self.pct = 0, "В очереди", 0.0, 0.0
        self.detail = ""
        self.log: list[str] = []
        self.created, self.started, self.finished = time.time(), None, None
        self.error, self.out_dir, self.clips_done = "", "", []
        self.proc: subprocess.Popen | None = None

    def public(self, with_log: bool = False) -> dict:
        d = {k: getattr(self, k) for k in ("id", "kind", "source", "job", "title", "status", "stage", "stage_text",
                                           "pct", "detail", "created", "started", "finished", "error", "out_dir",
                                           "clips_done", "only")}
        d["log"] = self.log[-400:] if with_log else self.log[-6:]
        return d

    def cmd(self) -> list[str]:
        o = {**DEFAULTS, **self.opts}
        exe = Path(sys.executable)
        if exe.name.lower() == "pythonw.exe" and (exe.parent / "python.exe").exists():
            exe = exe.parent / "python.exe"
        c = [str(exe), "-m", "shortsmaker", self.source, "-n", str(int(o["clips"])), "--min", str(o["min"]),
             "--max", str(o["max"]), "--style", o["style"], "--layout", o["layout"], "--whisper", o["whisper"],
             "--encoder", o["encoder"], "--height", str(o.get("height", 1080)),
             "--work", str(work_root()), "-o", str(out_root())]
        if o.get("lang"):
            c += ["--lang", o["lang"]]
        if not o.get("hook", True):
            c.append("--no-hook")
        if not o.get("jumpcuts", True):
            c.append("--no-jumpcuts")
        if not o.get("ads", True):
            c.append("--keep-ads")
        if not o.get("llm", True):
            c += ["--llm", "none"]
        if o.get("voice"):
            c += ["--voice", "--voice-name", voice_for(o),
                  "--voice-rate", str(int(o.get("voice_rate") or 0)), "--voice-engine", o.get("voice_engine") or "auto"]
        if o.get("replan"):
            c.append("--replan")
        if self.only:
            c += ["--only", self.only]
        return c


class Runner:
    def __init__(self):
        self.tasks: list[Task] = []
        self.lock = threading.Lock()
        self.wake = threading.Event()
        threading.Thread(target=self._loop, daemon=True).start()

    def add(self, task: Task) -> Task:
        with self.lock:
            self.tasks.append(task)
        self.wake.set()
        return task

    def get(self, tid: str) -> Task | None:
        return next((t for t in self.tasks if t.id == tid), None)

    def busy_jobs(self) -> set:
        return {t.job for t in self.tasks if t.status in ("queued", "running") and t.job}

    def cancel(self, tid: str):
        t = self.get(tid)
        if not t:
            return
        if t.status == "queued":
            t.status, t.stage_text = "cancelled", "Отменено"
        elif t.status == "running" and t.proc:
            t.status = "cancelled"
            kill_tree(t.proc)

    def clear(self):
        with self.lock:
            self.tasks = [t for t in self.tasks if t.status in ("queued", "running")]

    def _loop(self):
        while True:
            nxt = next((t for t in self.tasks if t.status == "queued"), None)
            if not nxt:
                self.wake.wait(1.0)
                self.wake.clear()
                continue
            self._run(nxt)

    def _run(self, t: Task):
        t.status, t.started, t.stage_text = "running", time.time(), "Запуск"
        env = {**os.environ, **read_env(), "SHORTS_EVENTS": "1", "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1",
               "NO_COLOR": "1"}
        try:
            t.proc = subprocess.Popen(
                t.cmd(), cwd=str(ROOT), env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace", bufsize=1,
                creationflags=NO_WINDOW, start_new_session=not IS_WIN,
            )
        except Exception as e:
            t.status, t.error, t.finished = "error", f"Не удалось запустить: {e}", time.time()
            return
        for raw in t.proc.stdout:
            line = ANSI.sub("", raw.rstrip("\n"))
            if line.startswith("@@"):
                try:
                    self._event(t, json.loads(line[2:]))
                except Exception:
                    pass
                continue
            if line.strip():
                t.log.append(line)
                if len(t.log) > 3000:
                    del t.log[:1000]
        code = t.proc.wait()
        t.finished = time.time()
        if t.status == "cancelled":
            t.stage_text = "Отменено"
        elif code == 0:
            t.status, t.pct, t.stage_text = "done", 100, "Готово"
        else:
            t.status = "error"
            tail = [l for l in t.log[-30:] if l.strip()]
            err = next((l for l in reversed(tail) if "Error" in l or "✗" in l or "Ошибка" in l), tail[-1] if tail else "")
            t.error = t.error or err.strip(" ✗") or f"Код ошибки {code}"
            t.stage_text = "Ошибка"

    def _event(self, t: Task, ev: dict):
        typ = ev.get("type")
        if typ == "job":
            t.job = ev["job"]
        elif typ == "meta":
            t.title = ev.get("title") or t.title
        elif typ == "stage":
            t.stage, t.stage_text, t.detail = ev["n"], ev.get("text", ""), ""
            lo, _ = STAGE_RANGES.get(t.stage, (0, 100))
            t.pct = max(t.pct, lo)
        elif typ == "progress":
            lo, hi = STAGE_RANGES.get(t.stage, (0, 100))
            t.pct = max(t.pct, lo + (hi - lo) * float(ev.get("pct", 0)) / 100)
            t.detail = ev.get("text", "")
        elif typ == "clip":
            t.clips_done.append(ev.get("n"))
        elif typ == "done":
            t.out_dir = ev.get("out_dir", "")
        elif typ == "error":
            t.error = ev.get("text", "")


def kill_tree(proc: subprocess.Popen):
    try:
        if IS_WIN:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True,
                           creationflags=NO_WINDOW)
        else:
            os.killpg(proc.pid, signal.SIGTERM)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass


RUNNER = Runner()


# ================================================================ история и проекты

def _dirs() -> dict:
    return (load_json(SETTINGS, {}) or {}).get("defaults", {})


def work_root() -> Path:
    p = _dirs().get("work_dir")
    return Path(p).expanduser() if p else DEFAULT_WORK


def out_root() -> Path:
    p = _dirs().get("output_dir")
    return Path(p).expanduser() if p else DEFAULT_OUT


def job_dir(job: str) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9_\-]{3,40}", job or ""):
        raise ValueError("bad job id")
    return work_root() / job


def job_out_dir(job: str) -> Path | None:
    res = load_json(job_dir(job) / "result.json")
    if res and res.get("out_dir"):
        p = Path(res["out_dir"])
        return p if p.exists() else None
    info = load_json(job_dir(job) / "info.json") or {}  # проекты из старой версии без result.json
    p = out_root() / slugify(info.get("title") or job, 50)
    return p if (p / "clips.json").exists() else None


def history() -> list[dict]:
    items = []
    root = work_root()
    if not root.exists():
        return items
    busy = RUNNER.busy_jobs()
    for d in root.iterdir():
        info = load_json(d / "info.json") if d.is_dir() else None
        if not info:
            continue
        res = load_json(d / "result.json") or {}
        if not res:
            out = job_out_dir(d.name)
            if out:
                res = {"count": len(load_json(out / "clips.json") or []), "finished": (out / "clips.json").stat().st_mtime}
        plan = load_json(d / "plan.json") or {}
        thumbs = [f"thumbs/{p.name}" for p in sorted((d / "thumbs").glob("*.jpg"))][:3] if (d / "thumbs").exists() else []
        items.append({
            "job": d.name, "title": info.get("title") or d.name,
            "source": info.get("url") or info.get("source"), "uploader": info.get("uploader"),
            "duration": info.get("duration"), "created": (d / "info.json").stat().st_mtime,
            "finished": res.get("finished"), "count": res.get("count", 0),
            "planned": len(plan.get("clips", [])), "thumbs": thumbs, "busy": d.name in busy,
            "has_transcript": (d / "transcript.json").exists(),
        })
    items.sort(key=lambda x: x.get("finished") or x["created"], reverse=True)
    return items


def job_detail(job: str) -> dict:
    d = job_dir(job)
    info = load_json(d / "info.json") or {}
    plan = load_json(d / "plan.json") or {}
    out = job_out_dir(job)
    results = {r.get("n") or i: r for i, r in enumerate(load_json(out / "clips.json") or [], 1)} if out else {}
    clips = []
    for i, c in enumerate(plan.get("clips", []), 1):
        r = results.get(i, {})
        clips.append({**c, "n": i, "file": r.get("file") if out and r.get("file") and (out / r["file"]).exists() else None,
                      "duration": r.get("duration"), "layout": r.get("layout"), "rendered_style": r.get("style"),
                      "thumb": r.get("thumb"), "cuts": r.get("cuts"), "voiced": r.get("voiced"),
                      "cover_file": r.get("cover_file") if out and r.get("cover_file") and (out / r["cover_file"]).exists() else None,
                      "rendered_at":
                      (out / r["file"]).stat().st_mtime if out and r.get("file") and (out / r["file"]).exists() else None})
    return {"job": job, "title": info.get("title") or job, "source": info.get("url") or info.get("source"),
            "uploader": info.get("uploader"), "duration": info.get("duration"), "out_dir": str(out) if out else None,
            "params": plan.get("params"), "style": plan.get("style"), "layout": plan.get("layout"), "clips": clips,
            "excluded": plan.get("excluded", []), "busy": job in RUNNER.busy_jobs(),
            "voice_on": plan.get("voice_on", False)}


def update_clip(job: str, n: int, data: dict):
    d = job_dir(job)
    plan = load_json(d / "plan.json")
    if not plan or not (1 <= n <= len(plan["clips"])):
        raise ValueError("нет такого ролика")
    c = plan["clips"][n - 1]
    for k in ("s", "e"):
        if k in data and data[k] is not None:
            c[k] = round(float(data[k]), 2)
    if c["e"] - c["s"] < 3:
        raise ValueError("ролик слишком короткий")
    for k in ("hook", "title", "description", "voice"):
        if k in data:
            c[k] = str(data[k]).strip()
    if "hashtags" in data:
        tags = data["hashtags"] if isinstance(data["hashtags"], list) else str(data["hashtags"]).split()
        c["hashtags"] = [t if t.startswith("#") else "#" + t for t in tags if t.strip()]
    for k in ("style", "layout_override"):
        if k in data:
            c[k] = data[k] or None
    for k in ("no_hook", "no_jumpcuts", "no_voice"):
        if k in data:
            c[k] = bool(data[k])
    save_json(d / "plan.json", plan)
    return c


def remake_cover(job: str, n: int, data: dict) -> dict:
    """Пересобирает обложку ролика: другой текст, кадр (t — секунда исходника) или стиль оформления."""
    from . import cover as cv
    from PIL import Image
    d = job_dir(job)
    plan = load_json(d / "plan.json") or {}
    info = load_json(d / "info.json") or {}
    if not (1 <= n <= len(plan.get("clips", []))):
        raise ValueError("нет такого ролика")
    c = plan["clips"][n - 1]
    out = job_out_dir(job)
    results = load_json(out / "clips.json") if out else None
    if not out or not results:
        raise ValueError("сначала смонтируй ролик")
    r = next((x for i, x in enumerate(results, 1) if (x.get("n") or i) == n), None)
    if not r or not r.get("file"):
        raise ValueError("сначала смонтируй ролик")
    if "text" in data:
        c["cover"] = str(data["text"]).strip()
    if data.get("t") is not None:
        c["cover_t"] = round(float(data["t"]), 2)
    if data.get("auto_frame"):
        c.pop("cover_t", None)
    if data.get("next_variant"):
        c["cover_variant"] = int(c.get("cover_variant", n - 1)) + 1
    name = r.get("cover_file") or Path(r["file"]).stem + "_cover.jpg"
    src = info.get("_file") or info.get("source")
    res = cv.make_cover(Path(src), out / name, cv.cover_text_fallback(c), [[c["s"], c["e"]]],
                        r.get("layout") or "blur", at=c.get("cover_t"), variant=c.get("cover_variant", n - 1))
    c["cover_t"] = res["t"]
    save_json(d / "plan.json", plan)
    r["cover_file"] = name
    save_json(out / "clips.json", results)
    (d / "thumbs").mkdir(exist_ok=True)
    im = Image.open(out / name)
    im.thumbnail((360, 640))
    im.save(d / "thumbs" / f"clip{n:02d}.jpg", quality=85)
    return {"cover_file": name, "t": res["t"], "text": c.get("cover") or cv.cover_text_fallback(c)}


# ================================================================ публикация

def pub_state() -> dict:
    st = load_json(PUB, {}) or {}
    st.setdefault("order", [])
    st.setdefault("pub", {})
    return st


def publish_items() -> dict:
    st = pub_state()
    platforms = get_settings()["defaults"].get("platforms") or list(PLATFORMS)
    items = []
    for h in history():
        out = job_out_dir(h["job"])
        if not out:
            continue
        plan = load_json(job_dir(h["job"]) / "plan.json") or {}
        pclips = plan.get("clips", [])
        for i, r in enumerate(load_json(out / "clips.json") or [], 1):
            n = r.get("n") or i
            if not r.get("file") or not (out / r["file"]).exists():
                continue
            c = {**r, **(pclips[n - 1] if n - 1 < len(pclips) else {})}
            key = f"{h['job']}:{n}"
            pub = st["pub"].get(key, {})
            items.append({
                "key": key, "job": h["job"], "n": n, "video": h["title"], "title": c.get("title") or f"Ролик {n}",
                "description": c.get("description") or "", "hashtags": c.get("hashtags") or [],
                "file": r["file"], "cover_file": r.get("cover_file") if r.get("cover_file") and (out / r["cover_file"]).exists() else None,
                "thumb": r.get("thumb"), "duration": r.get("duration"), "score": c.get("score", 0),
                "rendered_at": (out / r["file"]).stat().st_mtime, "pub": pub,
                "done": all(p in pub for p in platforms),
            })
    pos = {k: i for i, k in enumerate(st["order"])}
    items.sort(key=lambda x: (pos.get(x["key"], 10 ** 6), x["rendered_at"], x["n"]))
    return {"items": items, "platforms": platforms, "names": PLATFORMS}


def shuffle_queue():
    """Перемешивает неопубликованные: ролики одного видео не идут подряд, сильные — раньше."""
    import random
    data = publish_items()
    todo = [x for x in data["items"] if not x["done"]]
    done = [x for x in data["items"] if x["done"]]
    groups: dict[str, list] = {}
    for x in todo:
        groups.setdefault(x["job"], []).append(x)
    for g in groups.values():
        g.sort(key=lambda x: -x["score"])
    order, last = [], None
    while any(groups.values()):
        cands = [j for j, g in groups.items() if g and j != last] or [j for j, g in groups.items() if g]
        weights = [len(groups[j]) + groups[j][0]["score"] / 50 for j in cands]
        j = random.choices(cands, weights=weights)[0]
        order.append(groups[j].pop(0)["key"])
        last = j
    st = pub_state()
    st["order"] = order + [x["key"] for x in done]
    save_json(PUB, st)


def mark_published(key: str, platform: str, on: bool):
    st = pub_state()
    p = st["pub"].setdefault(key, {})
    if on:
        p[platform] = time.time()
    else:
        p.pop(platform, None)
    if not p:
        st["pub"].pop(key, None)
    save_json(PUB, st)


def opts_for_job(job: str, extra: dict | None = None) -> dict:
    plan = load_json(job_dir(job) / "plan.json") or {}
    p = plan.get("params") or {}
    st = get_settings()["defaults"]
    o = {**st, "clips": p.get("n", st["clips"]), "min": p.get("min", st["min"]), "max": p.get("max", st["max"]),
         "ads": p.get("ads", True), "style": plan.get("style") or st["style"], "layout": plan.get("layout") or st["layout"],
         "voice": plan.get("voice_on", st.get("voice", False))}
    o.update(extra or {})
    return o


def source_for_job(job: str) -> str:
    info = load_json(job_dir(job) / "info.json") or {}
    return info.get("url") or info.get("source") or job


def delete_job(job: str, files: bool):
    if job in RUNNER.busy_jobs():
        raise ValueError("видео сейчас обрабатывается")
    out = job_out_dir(job)
    shutil.rmtree(job_dir(job), ignore_errors=True)
    if files and out and out_root().resolve() in out.resolve().parents:
        shutil.rmtree(out, ignore_errors=True)


def open_path(p: Path, select: bool = False):
    if IS_WIN:
        if select:
            subprocess.Popen(["explorer", "/select,", str(p)], creationflags=NO_WINDOW)
        else:
            os.startfile(str(p))  # noqa
    elif sys.platform == "darwin":
        subprocess.Popen(["open", "-R" if select else "", str(p)])
    else:
        subprocess.Popen(["xdg-open", str(p.parent if select else p)])


# ================================================================ HTTP

class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    # ---------- утилиты
    def _json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _body(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n).decode("utf-8")) if n else {}

    def _file(self, path: Path, cache=False):
        if not path.exists() or not path.is_file():
            return self.send_error(404)
        size = path.stat().st_size
        ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        rng = self.headers.get("Range")
        start, end = 0, size - 1
        if rng and rng.startswith("bytes="):
            a, _, b = rng[6:].split(",")[0].partition("-")
            if a:
                start = int(a)
                end = int(b) if b else size - 1
            else:
                start = max(0, size - int(b))
            end = min(end, size - 1)
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        else:
            self.send_response(200)
        length = end - start + 1
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", "max-age=3600" if cache else "no-cache")
        self.end_headers()
        if self.command == "HEAD":
            return
        with open(path, "rb") as f:
            f.seek(start)
            left = length
            try:
                while left > 0:
                    chunk = f.read(min(1 << 16, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass

    @staticmethod
    def _safe(base: Path, rel: str) -> Path:
        p = (base / rel).resolve()
        if base.resolve() not in p.parents and p != base.resolve():
            raise PermissionError
        return p

    # ---------- маршруты
    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        url = urlparse(self.path)
        path = unquote(url.path)
        try:
            if path in ("/", "/index.html"):
                return self._file(UI / "index.html")
            if path.startswith("/fonts/"):
                return self._file(self._safe(FONTS_DIR, path[7:]), cache=True)
            m = re.fullmatch(r"/media/src/([\w\-]+)", path)
            if m:  # исходное видео — для точной подгонки начала и конца ролика
                info = load_json(job_dir(m.group(1)) / "info.json") or {}
                f = info.get("_file") or info.get("source")
                return self._file(Path(f)) if f else self.send_error(404)
            if path.startswith("/ui/"):
                return self._file(self._safe(UI, path[4:]), cache=True)
            if path == "/api/state":
                return self._json({"tasks": [t.public() for t in RUNNER.tasks[-50:]]})
            m = re.fullmatch(r"/api/task/(\w+)", path)
            if m:
                t = RUNNER.get(m.group(1))
                return self._json(t.public(with_log=True) if t else {"error": "нет задачи"}, 200 if t else 404)
            if path == "/api/history":
                return self._json(history())
            m = re.fullmatch(r"/api/job/([\w\-]+)", path)
            if m:
                return self._json(job_detail(m.group(1)))
            if path == "/api/settings":
                return self._json(get_settings())
            if path == "/api/publish":
                return self._json(publish_items())
            m = re.fullmatch(r"/media/work/([\w\-]+)/(.+)", path)
            if m:
                return self._file(self._safe(job_dir(m.group(1)), m.group(2)), cache=True)
            m = re.fullmatch(r"/media/clip/([\w\-]+)/(.+)", path)
            if m:
                out = job_out_dir(m.group(1))
                return self._file(self._safe(out, m.group(2))) if out else self.send_error(404)
            self.send_error(404)
        except PermissionError:
            self.send_error(403)
        except Exception as e:
            self._json({"error": str(e)}, 500)

    def do_POST(self):
        path = unquote(urlparse(self.path).path)
        try:
            data = self._body()
            if path == "/api/run":
                src = (data.get("source") or "").strip().strip('"')
                if not src:
                    return self._json({"error": "Вставь ссылку или выбери файл"}, 400)
                opts = {k: data[k] for k in DEFAULTS if k in data}
                if data.get("replan"):
                    opts["replan"] = True
                t = RUNNER.add(Task("full", src, opts))
                return self._json(t.public())
            if path == "/api/cancel":
                RUNNER.cancel(data.get("id", ""))
                return self._json({"ok": True})
            if path == "/api/clear":
                RUNNER.clear()
                return self._json({"ok": True})
            m = re.fullmatch(r"/api/job/([\w\-]+)/clip/(\d+)", path)
            if m:
                job, n = m.group(1), int(m.group(2))
                before = ((load_json(job_dir(job) / "plan.json") or {}).get("clips") or [{}] * n)[n - 1].get("voice", "")
                c = update_clip(job, n, data)
                t = None
                if data.get("render"):
                    # фразу озвучки поменяли руками — значит, озвучка в этом ролике нужна
                    extra = {"voice": True} if c.get("voice") and c.get("voice") != before and not c.get("no_voice") else None
                    t = RUNNER.add(Task("clip", source_for_job(job), opts_for_job(job, extra), only=str(n),
                                        title=f"Ролик {n}: {c.get('title') or ''}"))
                return self._json({"ok": True, "task": t.public() if t else None})
            m = re.fullmatch(r"/api/job/([\w\-]+)/clip/(\d+)/cover", path)
            if m:
                return self._json(remake_cover(m.group(1), int(m.group(2)), data))
            if path == "/api/publish/mark":
                mark_published(data["key"], data["platform"], bool(data.get("on", True)))
                return self._json(publish_items())
            if path == "/api/publish/order":
                st = pub_state()
                st["order"] = [k for k in data.get("keys", []) if isinstance(k, str)]
                save_json(PUB, st)
                return self._json(publish_items())
            if path == "/api/publish/shuffle":
                shuffle_queue()
                return self._json(publish_items())
            m = re.fullmatch(r"/api/job/([\w\-]+)/rerender", path)
            if m:
                job = m.group(1)
                extra = {k: data[k] for k in DEFAULTS if k in data}
                if data.get("style"):  # новый стиль — для всех роликов, сбрасываем индивидуальные
                    plan = load_json(job_dir(job) / "plan.json") or {}
                    for c in plan.get("clips", []):
                        c.pop("style", None)
                    plan["style"] = data["style"]
                    save_json(job_dir(job) / "plan.json", plan)
                if data.get("replan"):
                    extra["replan"] = True
                t = RUNNER.add(Task("full", source_for_job(job), opts_for_job(job, extra),
                                    title=(load_json(job_dir(job) / "info.json") or {}).get("title", job)))
                return self._json(t.public())
            m = re.fullmatch(r"/api/job/([\w\-]+)/delete", path)
            if m:
                delete_job(m.group(1), bool(data.get("files")))
                return self._json({"ok": True})
            if path == "/api/open":
                job = data.get("job")
                if job:
                    out = job_out_dir(job)
                    if not out:
                        return self._json({"error": "Папка ещё не создана"}, 404)
                    if data.get("file"):
                        open_path(self._safe(out, data["file"]), select=True)
                    else:
                        open_path(out)
                else:
                    which = out_root() if data.get("which") != "work" else work_root()
                    which.mkdir(parents=True, exist_ok=True)
                    open_path(which)
                return self._json({"ok": True})
            if path == "/api/open_url":
                u = data.get("url", "")
                if u.startswith("https://") or u.startswith("http://"):
                    webbrowser.open(u)
                return self._json({"ok": True})
            if path == "/api/settings":
                save_settings(data)
                return self._json(get_settings())
            if path == "/api/voice_test":
                from . import voice as vmod
                try:
                    for k, v in read_env().items():  # ключи из .env — свежие, даже если их только что сохранили
                        os.environ[k] = v
                    o = {**get_settings()["defaults"], **{k: v for k, v in data.items() if v not in (None, "")}}
                    r = vmod.synth(data.get("text") or "Смотри, что будет, если врезаться в грузовик на полной скорости",
                                   work_root() / "_voice", voice_for(o), int(o.get("voice_rate") or 0),
                                   o.get("voice_engine") or "auto")
                except Exception as e:
                    return self._json({"error": str(e)[:300]}, 500)
                return self._json({"url": "/media/work/_voice/" + Path(r["file"]).name, "duration": r["duration"],
                                   "engine": r.get("engine")})
            if path == "/api/eleven_voices":
                from . import voice as vmod
                key = (data.get("key") or "").strip()
                if not key or "…" in key:
                    key = read_env().get("ELEVENLABS_API_KEY", "")
                if not key:
                    return self._json({"error": "Сначала вставь ключ ElevenLabs"}, 400)
                try:
                    return self._json({"voices": vmod.eleven_voices(key)})
                except Exception as e:
                    return self._json({"error": str(e)[:300]}, 502)
            if path == "/api/pick_folder":
                return self._json({"path": pick_folder_dialog(data.get("start", ""))})
            if path == "/api/pick_file":
                return self._json({"files": pick_files_dialog()})
            if path == "/api/llm_test":
                return self._json(test_llm())
            self.send_error(404)
        except PermissionError:
            self.send_error(403)
        except ValueError as e:
            self._json({"error": str(e)}, 400)
        except Exception as e:
            self._json({"error": f"{type(e).__name__}: {e}"}, 500)


# ================================================================ запуск

PICK_SCRIPT = r"""
import sys, tkinter as tk
from tkinter import filedialog
r = tk.Tk(); r.withdraw(); r.attributes("-topmost", True)
fs = filedialog.askopenfilenames(title="Выбери видео", filetypes=[("Видео", "*.mp4 *.mkv *.mov *.webm *.avi *.m4v"), ("Все файлы", "*.*")])
sys.stdout.reconfigure(encoding="utf-8"); print("\n".join(fs))
"""


PICK_DIR_SCRIPT = r"""
import sys, tkinter as tk
from tkinter import filedialog
r = tk.Tk(); r.withdraw(); r.attributes("-topmost", True)
d = filedialog.askdirectory(title="Выбери папку", initialdir=sys.argv[1] if len(sys.argv) > 1 else None)
sys.stdout.reconfigure(encoding="utf-8"); print(d or "")
"""


def pick_folder_dialog(start: str = "") -> str:
    exe = Path(sys.executable)
    if exe.name.lower() == "pythonw.exe" and (exe.parent / "python.exe").exists():
        exe = exe.parent / "python.exe"
    try:
        r = subprocess.run([str(exe), "-c", PICK_DIR_SCRIPT] + ([start] if start else []), capture_output=True,
                           text=True, encoding="utf-8", timeout=600, creationflags=NO_WINDOW)
        return r.stdout.strip()
    except Exception:
        raise ValueError("Не удалось открыть окно выбора папки — вставь путь вручную")


def pick_files_dialog() -> list[str]:
    exe = Path(sys.executable)
    if exe.name.lower() == "pythonw.exe" and (exe.parent / "python.exe").exists():
        exe = exe.parent / "python.exe"
    try:
        r = subprocess.run([str(exe), "-c", PICK_SCRIPT], capture_output=True, text=True, encoding="utf-8",
                           timeout=600, creationflags=NO_WINDOW)
        return [l for l in r.stdout.splitlines() if l.strip()]
    except Exception:
        raise ValueError("Не удалось открыть окно выбора файла — вставь путь к файлу вручную")


def find_app_browser() -> str | None:
    """Edge/Chrome в режиме приложения — окно без адресной строки и вкладок."""
    cands = []
    if IS_WIN:
        for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"), os.environ.get("LOCALAPPDATA")):
            if base:
                cands += [Path(base) / "Microsoft/Edge/Application/msedge.exe",
                          Path(base) / "Google/Chrome/Application/chrome.exe"]
    for name in ("msedge", "google-chrome", "chromium", "chrome"):
        w = shutil.which(name)
        if w:
            cands.append(Path(w))
    return next((str(c) for c in cands if c.exists()), None)

class JsApi:
    """Функции, доступные из интерфейса в режиме окна (pywebview)."""

    # ВАЖНО: окно храним в атрибуте с подчёркиванием. Иначе pywebview пытается обойти весь
    # .NET-объект окна, чтобы передать его в JS, — уходит в бесконечную рекурсию и окно зависает.
    def __init__(self):
        self._window = None

    def pick_file(self):
        import webview
        types = ("Видео (*.mp4;*.mkv;*.mov;*.webm;*.avi;*.m4v)", "Все файлы (*.*)")
        kind = webview.FileDialog.OPEN if hasattr(webview, "FileDialog") else webview.OPEN_DIALOG
        res = self._window.create_file_dialog(kind, allow_multiple=True, file_types=types)
        return list(res) if res else []

    def pick_folder(self, start=""):
        import webview
        kind = webview.FileDialog.FOLDER if hasattr(webview, "FileDialog") else webview.FOLDER_DIALOG
        res = self._window.create_file_dialog(kind, directory=start or "")
        return (res[0] if isinstance(res, (list, tuple)) else res) if res else ""


def serve(port: int = 0) -> tuple[ThreadingHTTPServer, str]:
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}/"


def main():
    if sys.stdout is None or sys.stderr is None:  # запуск через pythonw — пишем ошибки в файл
        f = open(ROOT / "app.log", "a", encoding="utf-8", buffering=1)
        sys.stdout = sys.stderr = f
    else:
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    mode = "browser" if "--browser" in sys.argv else "auto"
    srv, url = serve(8765 if mode == "browser" else 0)
    print(time.strftime("%Y-%m-%d %H:%M:%S"), "Shorts Maker:", url, flush=True)

    def shutdown():
        for t in RUNNER.tasks:
            if t.status == "running" and t.proc:
                kill_tree(t.proc)

    if mode == "auto":
        # 1) нативное окно pywebview
        try:
            import webview
            api = JsApi()
            win = webview.create_window("Shorts Maker", url, width=1320, height=880, min_size=(980, 640),
                                        background_color="#09090d", js_api=api)
            api._window = win
            kw = {"gui": "edgechromium"} if IS_WIN else {}
            webview.start(private_mode=False, storage_path=str(ROOT / ".webview"), **kw)
            shutdown()
            return
        except Exception as e:
            print("pywebview недоступен:", e, flush=True)
        # 2) Edge/Chrome в режиме приложения
        br = find_app_browser()
        if br:
            try:
                p = subprocess.Popen([br, f"--app={url}", f"--user-data-dir={ROOT / '.appwindow'}",
                                      "--window-size=1320,880", "--no-first-run", "--no-default-browser-check"])
                p.wait()
                shutdown()
                return
            except Exception as e:
                print("Окно браузера не открылось:", e, flush=True)
    # 3) обычная вкладка браузера
    webbrowser.open(url)
    print("Открыто в браузере. Закрой это окно или нажми Ctrl+C, чтобы выйти.", flush=True)
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        shutdown()
        srv.shutdown()


if __name__ == "__main__":
    main()
