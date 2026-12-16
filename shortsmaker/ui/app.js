"use strict";
/* ============================================================ утилиты */
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const api = {
  async get(p) { const r = await fetch(p); const j = await r.json(); if (!r.ok) throw new Error(j.error || r.statusText); return j; },
  async post(p, b = {}) {
    const r = await fetch(p, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(b) });
    const j = await r.json().catch(() => ({})); if (!r.ok) throw new Error(j.error || r.statusText); return j;
  },
};
const ts = (sec) => {
  sec = Math.max(0, Number(sec) || 0);
  const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), s = Math.floor(sec % 60);
  return (h ? h + ":" + String(m).padStart(2, "0") : m) + ":" + String(s).padStart(2, "0");
};
const tsf = (sec) => ts(sec) + "." + Math.floor(((Number(sec) || 0) % 1) * 10);
const ago = (t) => {
  if (!t) return "";
  const d = (Date.now() / 1000 - t);
  if (d < 60) return "только что";
  if (d < 3600) return Math.floor(d / 60) + " мин назад";
  if (d < 86400) return Math.floor(d / 3600) + " ч назад";
  const dt = new Date(t * 1000);
  return dt.toLocaleDateString("ru-RU", { day: "numeric", month: "short" }) + ", " + dt.toLocaleTimeString("ru-RU", { hour: "2-digit", minute: "2-digit" });
};
const plural = (n, a, b, c) => { const m = n % 10, h = n % 100; return n + " " + (m === 1 && h !== 11 ? a : m >= 2 && m <= 4 && (h < 12 || h > 14) ? b : c); };
const IC = {
  copy: '<svg viewBox="0 0 24 24"><rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15V5a2 2 0 0 1 2-2h10"/></svg>',
  edit: '<svg viewBox="0 0 24 24"><path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z"/></svg>',
  folder: '<svg viewBox="0 0 24 24"><path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/></svg>',
  play: '<svg viewBox="0 0 24 24"><path d="M7 4v16l13-8z" fill="currentColor" stroke="none"/></svg>',
  trash: '<svg viewBox="0 0 24 24"><path d="M3 6h18M8 6V4h8v2M6 6l1 14h10l1-14"/></svg>',
  back: '<svg viewBox="0 0 24 24"><path d="M15 18l-6-6 6-6"/></svg>',
  redo: '<svg viewBox="0 0 24 24"><path d="M21 12a9 9 0 1 1-3-6.7L21 8"/><path d="M21 3v5h-5"/></svg>',
  spark: '<svg viewBox="0 0 24 24"><path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z"/><path d="M19 15l.8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8z"/></svg>',
  file: '<svg viewBox="0 0 24 24"><path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5"/></svg>',
  paste: '<svg viewBox="0 0 24 24"><rect x="8" y="3" width="8" height="4" rx="1"/><path d="M16 5h2a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2h2"/></svg>',
  x: '<svg viewBox="0 0 24 24"><path d="M18 6L6 18M6 6l12 12"/></svg>',
  check: '<svg viewBox="0 0 24 24"><path d="M20 6L9 17l-5-5"/></svg>',
  image: '<svg viewBox="0 0 24 24"><rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="8.5" cy="8.5" r="1.5"/><path d="M21 15l-5-5L5 21"/></svg>',
  grip: '<svg viewBox="0 0 24 24"><circle cx="9" cy="6" r="1"/><circle cx="15" cy="6" r="1"/><circle cx="9" cy="12" r="1"/><circle cx="15" cy="12" r="1"/><circle cx="9" cy="18" r="1"/><circle cx="15" cy="18" r="1"/></svg>',
  shuffle: '<svg viewBox="0 0 24 24"><path d="M16 3h5v5"/><path d="M4 20L21 3"/><path d="M21 16v5h-5"/><path d="M15 15l6 6"/><path d="M4 4l5 5"/></svg>',
  send: '<svg viewBox="0 0 24 24"><path d="M22 2L11 13"/><path d="M22 2l-7 20-4-9-9-4z"/></svg>',
  link: '<svg viewBox="0 0 24 24"><path d="M10 13a5 5 0 0 0 7.5.5l3-3a5 5 0 0 0-7-7l-1.7 1.7"/><path d="M14 11a5 5 0 0 0-7.5-.5l-3 3a5 5 0 0 0 7 7l1.7-1.7"/></svg>',
};

function toast(msg, kind = "", action = null) {
  const el = document.createElement("div");
  el.className = "toast " + kind;
  el.innerHTML = `<div class="x">${msg}</div>`;
  if (action) {
    const b = document.createElement("button");
    b.className = "btn sm"; b.textContent = action.label; b.onclick = () => { action.fn(); el.remove(); };
    el.appendChild(b);
  }
  $("#toasts").appendChild(el);
  setTimeout(() => el.remove(), action ? 9000 : 3800);
}
async function copy(text) {
  try { await navigator.clipboard.writeText(text); }
  catch { const t = document.createElement("textarea"); t.value = text; document.body.appendChild(t); t.select(); document.execCommand("copy"); t.remove(); }
  toast("Скопировано", "ok");
}
const openFolder = (job, file) => api.post("/api/open", { job, file }).catch((e) => toast(e.message, "err"));
const openUrl = (url) => api.post("/api/open_url", { url });
const UPLOAD = { yt: "https://studio.youtube.com", tt: "https://www.tiktok.com/upload", ig: "https://www.instagram.com/" };

/* ============================================================ состояние */
const S = { settings: null, tasks: [], prevStatus: {}, page: "", form: null };
const STYLES = [
  { id: "bold", name: "Bold", hint: "классика" },
  { id: "neon", name: "Neon", hint: "динамика" },
  { id: "karaoke", name: "Karaoke", hint: "спокойно" },
  { id: "single", name: "Single", hint: "по слову" },
];
const STAGES = ["Загрузка", "Распознавание", "Поиск моментов", "Монтаж", "Тексты"];

/* ============================================================ превью стилей субтитров */
const DEMO = ["Это", "изменит", "всё", "что", "ты", "знал", "о", "монтаже"];
const CHUNK = { bold: 3, neon: 2, karaoke: 8, single: 1 };
let demoTimer = null, demoI = 0;
function tickDemo() {
  demoI = (demoI + 1) % DEMO.length;
  $$(".cap").forEach((cap) => {
    const st = cap.dataset.st, n = CHUNK[st];
    const start = Math.floor(demoI / n) * n;
    const words = DEMO.slice(start, start + n);
    cap.innerHTML = words.map((w, k) => {
      const idx = start + k;
      const cls = idx === demoI ? "a" : idx < demoI ? "p" : "";
      return `<span class="w ${cls}">${esc(w)}</span>`;
    }).join(" ");
  });
}
function startDemo() { clearInterval(demoTimer); demoI = -1; tickDemo(); demoTimer = setInterval(tickDemo, 420); }

/* ============================================================ роутер */
function nav() {
  const h = location.hash || "#/new";
  const [, page, arg] = h.split("/");
  S.page = page;
  $$("nav a").forEach((a) => a.classList.toggle("on", a.dataset.nav === page || (page === "job" && a.dataset.nav === "history")));
  clearInterval(demoTimer);
  const main = $("#main");
  main.scrollTop = 0;
  ({ new: pageNew, queue: pageQueue, history: pageHistory, job: () => pageJob(arg), settings: pageSettings, publish: pagePublish }[page] || pageNew)(main);
}
window.addEventListener("hashchange", nav);

/* ============================================================ НОВОЕ ВИДЕО */
async function pageNew(main) {
  if (!S.settings) S.settings = await api.get("/api/settings");
  const d = S.form || { ...S.settings.defaults, source: "" };
  S.form = d;
  const pick = true;
  const llmOn = S.settings.llm.provider !== "none" && (S.settings.llm.has_key || S.settings.llm.provider === "ollama");
  main.innerHTML = `
  <div class="page">
    <section class="hero">
      <h1>Длинное видео → <em>вирусные шортсы</em></h1>
      <p>Вставь ссылку на YouTube или выбери файл. Нейросеть найдёт лучшие моменты, вырежет рекламу и паузы, сделает вертикальный кадр и субтитры.</p>
      <div class="src">
        <textarea id="src" placeholder="https://youtube.com/watch?v=…   (можно несколько ссылок — каждая с новой строки)" spellcheck="false">${esc(d.source)}</textarea>
        <button class="btn" id="paste" title="Вставить из буфера">${IC.paste}</button>
        ${pick ? `<button class="btn" id="pick">${IC.file}Файл</button>` : ""}
      </div>
    </section>

    <div class="opts">
      <div class="card opt">
        <h3>Сколько роликов</h3>
        <div class="stepper"><button data-d="-1">−</button><input id="clips" type="number" min="1" max="30" value="${d.clips}"><button data-d="1">+</button></div>
        <h3 style="margin-top:18px">Длина ролика, сек</h3>
        <div class="lenrow"><input id="min" type="number" min="5" max="170" value="${d.min}"><span class="muted">—</span><input id="max" type="number" min="10" max="180" value="${d.max}"></div>
        <div class="row" style="margin-top:10px">${[[15, 35, "15–35"], [20, 60, "20–60"], [45, 90, "45–90"]].map(([a, b, l]) => `<button class="btn sm ghost" data-len="${a},${b}">${l}</button>`).join("")}</div>
      </div>
      <div class="card opt">
        <h3>Кадр</h3>
        <div class="seg" id="layout">${[["auto", "Авто"], ["crop", "По лицу"], ["blur", "Размытый фон"]].map(([v, l]) => `<button data-v="${v}" class="${d.layout === v ? "on" : ""}">${l}</button>`).join("")}</div>
        <p class="small muted" style="margin:12px 0 0">«По лицу» — для говорящих голов и подкастов. «Размытый фон» — для игр, экрана и широких планов.</p>
      </div>
      <div class="card opt">
        <h3>Обработка</h3>
        ${tog("hook", "Плашка-заголовок", "цепляющий текст в первые 3 сек", d.hook)}
        ${tog("jumpcuts", "Вырезать паузы", "ролик динамичнее", d.jumpcuts)}
        ${tog("ads", "Убирать рекламу", "SponsorBlock + анализ текста", d.ads)}
        ${tog("voice", "Озвучка-завязка", "голос читает цепляющую фразу в начале", d.voice)}
        ${tog("llm", "Нейросеть", llmOn ? "умный поиск моментов" : "не настроена — в Настройках", d.llm && llmOn, !llmOn)}
      </div>
    </div>

    <div class="card" style="margin-top:16px">
      <div class="row" style="margin-bottom:14px"><h3 style="font-size:15px">Стиль субтитров</h3><span class="spacer"></span><span class="small muted">можно поменять потом для любого ролика</span></div>
      <div class="styles">${STYLES.map((s) => `
        <div class="style-card ${d.style === s.id ? "on" : ""}" data-style="${s.id}">
          <div class="phone"><div class="person"></div>${d.hook ? `<div class="hookchip">Смотри до конца</div>` : ""}<div class="cap ${s.id}" data-st="${s.id}"></div></div>
          <div class="nm">${s.name}<small>${s.hint}</small></div>
        </div>`).join("")}</div>
    </div>

    <div class="go">
      <div class="muted small" id="gohint"></div>
      <button class="btn primary big" id="go">${IC.spark}Сделать шортсы</button>
    </div>

    <div id="recent"></div>
  </div>`;
  startDemo();

  const src = $("#src");
  const grow = () => { src.style.height = "54px"; src.style.height = Math.min(200, src.scrollHeight + 2) + "px"; };
  grow();
  src.oninput = () => { d.source = src.value; grow(); hint(); };
  $("#paste").onclick = async () => {
    try { const t = await navigator.clipboard.readText(); src.value = (src.value.trim() ? src.value.trim() + "\n" : "") + t.trim(); src.oninput(); }
    catch { src.focus(); toast("Нажми Ctrl+V в поле ссылки"); }
  };
  if (pick) $("#pick").onclick = async () => {
    const files = window.pywebview && window.pywebview.api ? await window.pywebview.api.pick_file()
      : (await api.post("/api/pick_file").catch((e) => { toast(e.message, "err"); return { files: [] }; })).files;
    if (files && files.length) { src.value = (src.value.trim() ? src.value.trim() + "\n" : "") + files.join("\n"); src.oninput(); }
  };
  $$(".stepper button").forEach((b) => b.onclick = () => { const i = $("#clips"); i.value = Math.max(1, Math.min(30, +i.value + +b.dataset.d)); d.clips = +i.value; hint(); });
  $("#clips").oninput = (e) => { d.clips = +e.target.value; hint(); };
  $("#min").oninput = (e) => d.min = +e.target.value;
  $("#max").oninput = (e) => d.max = +e.target.value;
  $$("[data-len]").forEach((b) => b.onclick = () => { const [a, c] = b.dataset.len.split(","); $("#min").value = d.min = +a; $("#max").value = d.max = +c; });
  $$("#layout button").forEach((b) => b.onclick = () => { d.layout = b.dataset.v; $$("#layout button").forEach((x) => x.classList.toggle("on", x === b)); });
  $$(".toggle input").forEach((i) => i.onchange = () => {
    d[i.dataset.k] = i.checked;
    if (i.dataset.k === "hook") $$(".phone").forEach((p) => { const h = $(".hookchip", p); if (i.checked && !h) p.insertAdjacentHTML("beforeend", '<div class="hookchip">Смотри до конца</div>'); if (!i.checked && h) h.remove(); });
  });
  $$(".style-card").forEach((c) => c.onclick = () => { d.style = c.dataset.style; $$(".style-card").forEach((x) => x.classList.toggle("on", x === c)); });
  $("#go").onclick = submit;
  src.onkeydown = (e) => { if (e.key === "Enter" && e.ctrlKey) submit(); };

  function hint() {
    const n = sources().length;
    $("#gohint").textContent = n > 1 ? `${plural(n, "видео", "видео", "видео")} → в очередь по ${d.clips} ${d.clips === 1 ? "ролику" : "роликов"}` : "";
  }
  hint();
  function sources() { return src.value.split(/\n+/).map((s) => s.trim()).filter(Boolean); }
  async function submit() {
    const list = sources();
    if (!list.length) { src.focus(); toast("Вставь ссылку на видео", "err"); return; }
    if (d.min >= d.max) { toast("Минимальная длина должна быть меньше максимальной", "err"); return; }
    $("#go").disabled = true;
    try {
      for (const s of list) await api.post("/api/run", { ...d, source: s });
      d.source = "";
      toast(list.length > 1 ? `Добавлено в очередь: ${list.length}` : "Поехали!", "ok");
      location.hash = "#/queue";
    } catch (e) { toast(e.message, "err"); $("#go").disabled = false; }
  }

  api.get("/api/history").then((h) => {
    if (!h.length || S.page !== "new") return;
    $("#recent").innerHTML = `<div class="row" style="margin:34px 0 14px"><h2 style="font-size:18px">Недавние</h2><span class="spacer"></span><a class="btn sm ghost" href="#/history">Вся история</a></div>
      <div class="grid">${h.slice(0, 3).map(hcard).join("")}</div>`;
    bindHcards();
  });
}
function dirField(id, label, val, eff, which) {
  return `<label class="f"><span>${label}</span><div class="row" style="flex-wrap:nowrap">
    <input type="text" id="${id}" value="${esc(val || "")}" placeholder="${esc(eff || "")}" spellcheck="false">
    <button class="btn" data-pickdir="${id}">${IC.folder}Выбрать</button>
    <button class="icon-btn" data-opendir="${which}" title="Открыть папку">${IC.link}</button></div></label>`;
}
function tog(k, title, sub, on, disabled) {
  return `<label class="toggle" ${disabled ? 'style="opacity:.55"' : ""}><input type="checkbox" data-k="${k}" ${on ? "checked" : ""} ${disabled ? "disabled" : ""}><span class="sw"></span><span><b>${title}</b><small>${sub}</small></span></label>`;
}

/* ============================================================ ОЧЕРЕДЬ */
let openLogs = new Set();
const logCache = {}, logStick = {};
function pageQueue(main) {
  main.innerHTML = `<div class="page"><div class="head"><div><h1>Очередь</h1><div class="sub">Видео обрабатываются по одному. Окно можно не закрывать — всё идёт в фоне.</div></div><span class="grow"></span>
    <button class="btn sm ghost" id="clr">Убрать завершённые</button></div><div id="tasks"></div></div>`;
  $("#clr").onclick = async () => { await api.post("/api/clear"); refresh(); };
  renderTasks();
}
function renderTasks() {
  const box = $("#tasks");
  if (!box) return;
  const tasks = [...S.tasks].reverse().sort((a, b) => (b.status === "running") - (a.status === "running"));
  if (!tasks.length) {
    box.innerHTML = `<div class="empty"><div class="big">🎬</div>Очередь пуста<br><br><a class="btn primary" href="#/new">${IC.spark}Новое видео</a></div>`;
    return;
  }
  $$(".log", box).forEach((el) => { logStick[el.id] = el.scrollTop + el.clientHeight >= el.scrollHeight - 30; logStick[el.id + ":t"] = el.scrollTop; });
  box.innerHTML = tasks.map(taskCard).join("");
  $$(".log", box).forEach((el) => { el.scrollTop = logStick[el.id] === false ? logStick[el.id + ":t"] : el.scrollHeight; });
  $$("[data-cancel]", box).forEach((b) => b.onclick = () => api.post("/api/cancel", { id: b.dataset.cancel }).then(refresh));
  $$("[data-log]", box).forEach((b) => b.onclick = () => { const id = b.dataset.log; openLogs.has(id) ? openLogs.delete(id) : openLogs.add(id); renderTasks(); });
  $$("[data-openjob]", box).forEach((b) => b.onclick = () => location.hash = "#/job/" + b.dataset.openjob);
  openLogs.forEach(async (id) => {
    const el = $(`#log-${id}`);
    if (!el) return;
    const t = await api.get("/api/task/" + id).catch(() => null);
    if (!t) return;
    const stick = el.scrollTop + el.clientHeight >= el.scrollHeight - 30;
    logCache[id] = t.log.join("\n");
    el.textContent = logCache[id] || "…";
    if (stick) el.scrollTop = el.scrollHeight;
  });
}
function taskCard(t) {
  const run = t.status === "running", q = t.status === "queued";
  const pill = { running: `<span class="pill run">В работе</span>`, queued: `<span class="pill">В очереди</span>`, done: `<span class="pill ok">Готово</span>`,
    error: `<span class="pill err">Ошибка</span>`, cancelled: `<span class="pill">Отменено</span>` }[t.status];
  const el = t.started ? Math.round(((t.finished || Date.now() / 1000) - t.started)) : 0;
  const elapsed = el ? `${Math.floor(el / 60)}:${String(el % 60).padStart(2, "0")}` : "";
  const kind = t.kind === "clip" ? "Перерендер · " : "";
  return `<div class="task ${t.status}">
    <div class="top">
      <div style="flex:1;min-width:0"><div class="ttl">${esc(kind + (t.title || t.source))}</div><span class="src">${esc(t.source)}</span></div>
      ${pill}
      ${run || q ? `<button class="btn sm danger" data-cancel="${t.id}">${IC.x}Отменить</button>` : ""}
      ${t.job && (t.status === "done" || t.clips_done.length) ? `<button class="btn sm ${t.status === "done" ? "primary" : ""}" data-openjob="${t.job}">${IC.play}Смотреть ролики</button>` : ""}
    </div>
    ${run || t.status === "done" ? `
    <div class="stages">${STAGES.map((s, i) => {
      const n = i + 1, cls = t.status === "done" || n < t.stage ? "done" : n === t.stage ? "cur" : "";
      return `<div class="stg ${cls}"><i>${cls === "done" ? "✓" : n}</i>${s}</div>`;
    }).join("")}</div>
    <div class="bar ${run ? "anim" : ""}"><div style="width:${Math.max(2, t.pct)}%"></div></div>
    <div class="det"><span>${esc(t.detail || t.stage_text || "")}${t.clips_done.length && run ? ` · готово роликов: ${t.clips_done.length}` : ""}</span><span>${elapsed}${run ? " · " + Math.round(t.pct) + "%" : ""}</span></div>` : ""}
    ${t.status === "error" ? `<div class="err-box">${esc(t.error || "Что-то пошло не так")}</div>` : ""}
    ${!q ? `<div class="row" style="margin-top:10px"><button class="btn sm ghost" data-log="${t.id}">${openLogs.has(t.id) ? "Скрыть журнал" : "Показать журнал"}</button></div>` : ""}
    ${openLogs.has(t.id) ? `<div class="log" id="log-${t.id}">${esc(logCache[t.id] || "…")}</div>` : ""}
  </div>`;
}

/* ============================================================ ИСТОРИЯ */
async function pageHistory(main) {
  main.innerHTML = `<div class="page"><div class="head"><div><h1>История</h1><div class="sub">Все обработанные видео. Распознанный текст сохранён — перерендер занимает минуты.</div></div><span class="grow"></span>
    <input type="text" id="q" placeholder="Поиск…" style="width:240px"></div><div id="hist"></div></div>`;
  const h = await api.get("/api/history");
  const draw = () => {
    const q = $("#q").value.toLowerCase();
    const list = h.filter((x) => !q || (x.title || "").toLowerCase().includes(q));
    $("#hist").innerHTML = list.length ? `<div class="grid">${list.map(hcard).join("")}</div>`
      : `<div class="empty"><div class="big">📼</div>${h.length ? "Ничего не нашлось" : "Здесь появятся обработанные видео"}</div>`;
    bindHcards();
  };
  $("#q").oninput = draw;
  draw();
}
function hcard(x) {
  const thumbs = x.thumbs && x.thumbs.length ? x.thumbs.map((t) => `<img loading="lazy" src="/media/work/${x.job}/${t}">`).join("") : `<div class="ph">${IC.play}</div>`;
  const st = x.busy ? `<span class="pill run">В работе</span>` : x.count ? `<span class="pill ok">${plural(x.count, "ролик", "ролика", "роликов")}</span>` : `<span class="pill">не готово</span>`;
  return `<div class="hcard" data-job="${x.job}"><div class="thumbs">${thumbs}<div class="over">${st}</div></div>
    <div class="body"><div class="ttl">${esc(x.title)}</div>
    <div class="meta"><span>${ago(x.finished || x.created)}</span>${x.duration ? `<span>${ts(x.duration)}</span>` : ""}${x.uploader ? `<span>${esc(x.uploader)}</span>` : ""}</div></div></div>`;
}
function bindHcards() { $$(".hcard").forEach((c) => c.onclick = () => location.hash = "#/job/" + c.dataset.job); }

/* ============================================================ ПРОЕКТ */
let JOB = null;
async function pageJob(job, keepScroll) {
  const main = $("#main");
  let j;
  try { j = await api.get("/api/job/" + job); } catch (e) { main.innerHTML = `<div class="page"><div class="empty">Не найдено: ${esc(e.message)}</div></div>`; return; }
  JOB = j;
  const done = j.clips.filter((c) => c.file).length;
  const scroll = main.scrollTop;
  main.innerHTML = `<div class="page">
    <a class="back" href="#/history">${IC.back}История</a>
    <div class="jhead">
      <div style="flex:1;min-width:0">
        <h1>${esc(j.title)}</h1>
        <div class="meta">
          ${j.busy ? `<span class="pill run">В работе</span>` : `<span class="pill ${done ? "ok" : ""}">${done} из ${j.clips.length} готово</span>`}
          ${j.duration ? `<span>Длина: ${ts(j.duration)}</span>` : ""}
          ${j.excluded && j.excluded.length ? `<span>Вырезано рекламы: ${j.excluded.length}</span>` : ""}
          ${j.source && j.source.startsWith("http") ? `<a href="#" id="srcl">${IC.link} Оригинал</a>` : ""}
        </div>
      </div>
      <div class="row">
        <button class="btn" id="fold">${IC.folder}Папка</button>
        <select id="restyle" style="width:auto;height:40px">
          <option value="">Перерендерить всё…</option>
          ${STYLES.map((s) => `<option value="${s.id}">в стиле ${s.name}</option>`).join("")}
          <option value="__voice_on">с озвучкой-завязкой</option>
          <option value="__voice_off">без озвучки</option>
          <option value="__replan">найти моменты заново</option>
        </select>
        <button class="icon-btn" id="del" title="Удалить из истории">${IC.trash}</button>
      </div>
    </div>
    ${j.clips.length ? `<div class="clips">${j.clips.map(clipCard).join("")}</div>` : `<div class="empty"><div class="big">⏳</div>Моменты ещё ищутся…</div>`}
  </div>`;
  if (keepScroll) main.scrollTop = scroll;
  if ($("#srcl")) $("#srcl").onclick = (e) => { e.preventDefault(); openUrl(j.source); };
  $("#fold").onclick = () => openFolder(j.job);
  $("#restyle").onchange = async (e) => {
    const v = e.target.value; e.target.value = "";
    if (!v) return;
    const body = v === "__replan" ? { replan: true } : v === "__voice_on" ? { voice: true } : v === "__voice_off" ? { voice: false } : { style: v };
    if (v === "__replan" && !confirm("Нейросеть заново выберет моменты, текущие ролики будут заменены. Продолжить?")) return;
    await api.post(`/api/job/${j.job}/rerender`, body);
    toast("Добавлено в очередь", "ok", { label: "Очередь", fn: () => location.hash = "#/queue" });
  };
  $("#del").onclick = () => modalDelete(j);
  $$("[data-act]").forEach((b) => b.onclick = () => clipAction(b.dataset.act, +b.dataset.n));
  $$(".clip video").forEach((v) => {
    v.onplay = () => $$(".clip video").forEach((o) => o !== v && o.pause());
  });
}
function clipCard(c) {
  const v = c.file ? `<video src="/media/clip/${JOB.job}/${encodeURIComponent(c.file)}${c.rendered_at ? "?v=" + Math.round(c.rendered_at) : ""}" ${c.thumb ? `poster="/media/work/${JOB.job}/${c.thumb}?v=${Math.round(c.rendered_at || 0)}"` : ""} controls preload="none" playsinline></video>`
    : `<div class="ph">${JOB.busy ? "Монтируется…" : `Не смонтирован<br><br><button class="btn sm" data-act="render" data-n="${c.n}">Смонтировать</button>`}</div>`;
  const tags = (c.hashtags || []).join(" ");
  return `<div class="clip">
    <div class="vid">${v}<div class="tags"><span class="pill sc">★ ${Math.round(c.score)}</span><span class="pill">${c.duration ? Math.round(c.duration) + " с" : ts(c.e - c.s)}</span></div></div>
    <div class="info">
      <div class="ttl">${esc(c.title || "Ролик " + c.n)}</div>
      ${c.voice && !c.no_voice && (c.voiced || JOB.voice_on) ? `<div class="vline">🎙 ${esc(c.voice)}</div>` : ""}
      ${c.reason && c.by === "llm" ? `<div class="why">${esc(c.reason)}</div>` : ""}
      <div class="small muted">${ts(c.s)} – ${ts(c.e)} в оригинале${c.rendered_style ? " · " + c.rendered_style : ""}</div>
      ${c.file ? `<div class="upl"><button data-act="yt" data-n="${c.n}">Shorts</button><button data-act="tt" data-n="${c.n}">TikTok</button><button data-act="ig" data-n="${c.n}">Reels</button></div>` : ""}
      <div class="acts">
        <button class="btn sm ghost" data-act="edit" data-n="${c.n}">${IC.edit}Изменить</button>
        <span class="spacer"></span>
        ${c.cover_file ? `<button class="icon-btn" title="Обложка" data-act="cover" data-n="${c.n}">${IC.image}</button>` : ""}
        <button class="icon-btn" title="Копировать название, описание и хэштеги" data-act="copy" data-n="${c.n}">${IC.copy}</button>
        ${c.file ? `<button class="icon-btn" title="Показать в папке" data-act="show" data-n="${c.n}">${IC.folder}</button>` : ""}
      </div>
    </div>
  </div>`;
}
function pubText(c) {
  const tags = [...new Set([...(c.hashtags || []), "#shorts"])].join(" ");
  return [c.title, c.description, tags].filter(Boolean).join("\n\n");
}
async function clipAction(act, n) {
  const c = JOB.clips.find((x) => x.n === n);
  if (act === "copy") return copy(pubText(c));
  if (act === "show") return openFolder(JOB.job, c.file);
  if (act === "edit") return modalEdit(c);
  if (act === "cover") return modalCover(JOB.job, c.cover_file, () => modalEdit(c), () => openFolder(JOB.job, c.cover_file));
  if (act === "render") { await api.post(`/api/job/${JOB.job}/clip/${n}`, { render: true }); toast("Монтирую ролик " + n, "ok"); return pageJob(JOB.job, true); }
  if (UPLOAD[act]) {
    await copy(pubText(c));
    openFolder(JOB.job, c.file);
    openUrl(UPLOAD[act]);
    toast("Текст скопирован, файл показан в папке — перетащи его на страницу загрузки");
  }
}

/* ---------- редактор ролика */
function modalEdit(c) {
  const m = $("#modal");
  const st = { s: c.s, e: c.e };
  m.innerHTML = `<div class="dlg">
    <div class="row"><h2 style="margin:0">Ролик ${c.n}</h2><span class="spacer"></span><button class="icon-btn" id="mx">${IC.x}</button></div>
    <div class="cols" style="margin-top:16px">
      <div>
        <video class="srcvid" id="sv" src="/media/src/${JOB.job}#t=${c.s}" controls preload="metadata"></video>
        <div class="timeline" id="tl"><div class="sel" id="tlsel"></div><div class="ph" id="tlph"></div></div>
        <div class="trim">
          <div class="box"><b>Начало</b><div class="t" id="ts">${tsf(st.s)}</div>
            <div class="row"><button class="btn sm" data-k="s" data-d="-1">−1с</button><button class="btn sm" data-k="s" data-d="-0.2">−0.2</button><button class="btn sm" data-k="s" data-d="0.2">+0.2</button><button class="btn sm" data-k="s" data-d="1">+1с</button></div>
            <button class="btn sm" style="margin-top:8px;width:100%" data-here="s">Поставить сюда</button></div>
          <div class="box"><b>Конец</b><div class="t" id="te">${tsf(st.e)}</div>
            <div class="row"><button class="btn sm" data-k="e" data-d="-1">−1с</button><button class="btn sm" data-k="e" data-d="-0.2">−0.2</button><button class="btn sm" data-k="e" data-d="0.2">+0.2</button><button class="btn sm" data-k="e" data-d="1">+1с</button></div>
            <button class="btn sm" style="margin-top:8px;width:100%" data-here="e">Поставить сюда</button></div>
        </div>
        <div class="row small muted" style="margin-top:10px"><span id="tlen"></span><span class="spacer"></span><button class="btn sm ghost" id="pv">${IC.play}Проиграть фрагмент</button></div>
        <div class="coverbox">
          <img id="cimg" src="${c.cover_file ? `/media/clip/${JOB.job}/${encodeURIComponent(c.cover_file)}?v=${Date.now()}` : ""}" ${c.cover_file ? "" : "hidden"}>
          <div class="cf">
            <b>Обложка</b>
            <input type="text" id="ctext" value="${esc(c.cover || c.hook || "")}" placeholder="2–5 слов. *Слово* в звёздочках — выделить цветом">
            <div class="row">
              <button class="btn sm" id="cframe" title="Взять кадр, на котором стоит видео слева">Из текущего кадра</button>
              <button class="btn sm" id="cstyle">Другой стиль</button>
              <button class="btn sm" id="cauto">Лучший кадр</button>
            </div>
            <button class="btn sm primary" id="cgo">${IC.redo}Обновить обложку</button>
            ${c.file ? "" : `<span class="small muted">Обложка появится после монтажа</span>`}
          </div>
        </div>
      </div>
      <div class="fields">
        <label class="f"><span>Название (для публикации и файла)</span><input type="text" id="et" value="${esc(c.title || "")}"></label>
        <label class="f"><span>Плашка-заголовок в начале ролика</span><input type="text" id="eh" value="${esc(c.hook || "")}" placeholder="пусто — без плашки"></label>
        <label class="f"><span>Фраза озвучки в начале ${JOB.voice_on ? "" : "(включи озвучку при создании или «Перерендерить всё» с озвучкой)"}</span>
          <div class="row" style="flex-wrap:nowrap"><input type="text" id="ev" value="${esc(c.voice || "")}" placeholder="пусто — нейросеть придумает сама"><button class="btn sm" id="evp" title="Прослушать">${IC.play}</button></div></label>
        <label class="f"><span>Описание</span><textarea id="ed" rows="3">${esc(c.description || "")}</textarea></label>
        <label class="f"><span>Хэштеги</span><input type="text" id="eg" value="${esc((c.hashtags || []).join(" "))}" placeholder="#тег #ещётег"></label>
        <label class="f"><span>Стиль субтитров</span><div class="seg" id="es">${[["", "как у всех"], ...STYLES.map((s) => [s.id, s.name])].map(([v, l]) => `<button data-v="${v}" class="${(c.style || "") === v ? "on" : ""}">${l}</button>`).join("")}</div></label>
        <label class="f"><span>Кадр</span><div class="seg" id="el">${[["", "как у всех"], ["crop", "По лицу"], ["blur", "Размытый фон"]].map(([v, l]) => `<button data-v="${v}" class="${(c.layout_override || "") === v ? "on" : ""}">${l}</button>`).join("")}</div></label>
        ${tog("nj", "Не вырезать паузы", "оставить естественный темп", c.no_jumpcuts)}
        ${tog("nv", "Без озвучки в этом ролике", "", c.no_voice)}
      </div>
    </div>
    <div class="foot"><button class="btn ghost" id="mc">Отмена</button><button class="btn" id="msave">Сохранить</button><button class="btn primary" id="mrender">${IC.redo}Сохранить и смонтировать</button></div>
  </div>`;
  m.hidden = false;
  const sv = $("#sv");
  let style = c.style || "", layout = c.layout_override || "";
  $$("#es button").forEach((b) => b.onclick = () => { style = b.dataset.v; $$("#es button").forEach((x) => x.classList.toggle("on", x === b)); });
  $$("#el button").forEach((b) => b.onclick = () => { layout = b.dataset.v; $$("#el button").forEach((x) => x.classList.toggle("on", x === b)); });
  const win = () => { const pad = Math.max(20, (st.e - st.s) * 0.6); return [Math.max(0, st.s - pad), st.e + pad]; };
  const draw = () => {
    $("#ts").textContent = tsf(st.s); $("#te").textContent = tsf(st.e);
    $("#tlen").textContent = `Длина: ${(st.e - st.s).toFixed(1)} с (паузы ещё вырежутся)`;
    const [a, b] = win(), W = b - a;
    $("#tlsel").style.left = ((st.s - a) / W * 100) + "%"; $("#tlsel").style.width = ((st.e - st.s) / W * 100) + "%";
    $("#tlph").style.left = ((sv.currentTime - a) / W * 100) + "%";
  };
  draw();
  sv.ontimeupdate = () => { draw(); if (previewing && sv.currentTime >= st.e) { sv.pause(); previewing = false; } };
  let previewing = false;
  $("#tl").onclick = (e) => { const r = e.currentTarget.getBoundingClientRect(); const [a, b] = win(); sv.currentTime = a + (e.clientX - r.left) / r.width * (b - a); };
  $$("[data-k]", m).forEach((b) => b.onclick = () => { st[b.dataset.k] = Math.max(0, +(st[b.dataset.k] + +b.dataset.d).toFixed(2)); if (st.e - st.s < 3) st[b.dataset.k] -= +b.dataset.d; sv.currentTime = st[b.dataset.k]; draw(); });
  $$("[data-here]", m).forEach((b) => b.onclick = () => { const k = b.dataset.here, t = +sv.currentTime.toFixed(2); if (k === "s" ? t < st.e - 3 : t > st.s + 3) { st[k] = t; draw(); } else toast("Ролик получится слишком коротким", "err"); });
  $("#pv").onclick = () => { sv.currentTime = st.s; previewing = true; sv.play(); };
  const close = () => { sv.pause(); m.hidden = true; m.innerHTML = ""; };
  $("#mx").onclick = $("#mc").onclick = close;
  m.onclick = (e) => { if (e.target === m) close(); };
  const save = async (render) => {
    try {
      const r = await api.post(`/api/job/${JOB.job}/clip/${c.n}`, {
        s: st.s, e: st.e, title: $("#et").value, hook: $("#eh").value, description: $("#ed").value, hashtags: $("#eg").value,
        style, layout_override: layout, no_jumpcuts: $("[data-k=nj]").checked, render,
        voice: $("#ev").value, no_voice: $("[data-k=nv]").checked,
      });
      close();
      toast(render ? "Ролик монтируется заново" : "Сохранено", "ok", render ? { label: "Очередь", fn: () => location.hash = "#/queue" } : null);
      pageJob(JOB.job, true);
    } catch (e) { toast(e.message, "err"); }
  };
  $("#evp").onclick = () => playVoice($("#ev").value, $("#evp"));
  const recover = async (extra, btn) => {
    if (!c.file) { toast("Сначала смонтируй ролик", "err"); return; }
    btn.disabled = true;
    try {
      const r = await api.post(`/api/job/${JOB.job}/clip/${c.n}/cover`, { text: $("#ctext").value, ...extra });
      c.cover_file = r.cover_file; c.cover = $("#ctext").value;
      const img = $("#cimg"); img.hidden = false; img.src = `/media/clip/${JOB.job}/${encodeURIComponent(r.cover_file)}?v=${Date.now()}`;
    } catch (e) { toast(e.message, "err"); }
    btn.disabled = false;
  };
  $("#cgo").onclick = () => recover({}, $("#cgo"));
  $("#cframe").onclick = () => recover({ t: sv.currentTime }, $("#cframe"));
  $("#cstyle").onclick = () => recover({ next_variant: true }, $("#cstyle"));
  $("#cauto").onclick = () => recover({ auto_frame: true }, $("#cauto"));
  $("#cimg").onclick = () => $("#cimg").src && window.open($("#cimg").src);
  $("#msave").onclick = () => save(false);
  $("#mrender").onclick = () => save(true);
}
function modalDelete(j) {
  const m = $("#modal");
  m.innerHTML = `<div class="dlg sm"><h2>Удалить «${esc(j.title)}»?</h2>
    <p class="muted">Из истории удалятся скачанное видео и распознанный текст.</p>
    ${tog("files", "Удалить и готовые ролики", "файлы в папке output", false)}
    <div class="foot"><button class="btn ghost" id="mc">Отмена</button><button class="btn primary" id="mok">${IC.trash}Удалить</button></div></div>`;
  m.hidden = false;
  const close = () => { m.hidden = true; m.innerHTML = ""; };
  $("#mc").onclick = close;
  m.onclick = (e) => { if (e.target === m) close(); };
  $("#mok").onclick = async () => {
    try { await api.post(`/api/job/${j.job}/delete`, { files: $("[data-k=files]").checked }); close(); toast("Удалено", "ok"); location.hash = "#/history"; }
    catch (e) { toast(e.message, "err"); }
  };
}

/* ============================================================ НАСТРОЙКИ */
const PROV_UI = [
  ["deepseek", "DeepSeek", "дёшево, умно"], ["openrouter", "OpenRouter", "есть бесплатные"], ["ollama", "Ollama", "локально, бесплатно"],
  ["openai", "OpenAI", ""], ["anthropic", "Claude", ""], ["custom", "Свой сервер", "OpenAI-совместимый"],
];
async function pageSettings(main) {
  S.settings = await api.get("/api/settings");
  const L = { ...S.settings.llm }, D = { ...S.settings.defaults }, T = S.settings.tts;
  main.innerHTML = `<div class="page"><div class="head"><div><h1>Настройки</h1><div class="sub">Сохраняются на этом компьютере.</div></div></div>
  <div class="set-grid">
    <div class="card">
      <h2>Нейросеть</h2><div class="sub">Выбирает лучшие моменты, пишет заголовки, описания и хэштеги. Без неё работает упрощённый поиск.</div>
      <div class="fields">
        <div class="provs">${PROV_UI.map(([id, n, h]) => `<button data-p="${id}" class="${L.provider === id ? "on" : ""}">${n}${h ? `<small>${h}</small>` : ""}</button>`).join("")}</div>
        <label class="f" id="fbase"><span>Адрес API</span><input type="text" id="lbase" value="${esc(L.base)}"></label>
        <label class="f" id="fkey"><span>API-ключ</span><input type="password" id="lkey" value="${esc(L.key)}" placeholder="вставь ключ"></label>
        <label class="f"><span>Модель</span><input type="text" id="lmodel" value="${esc(L.model)}"></label>
        <div class="row"><button class="btn primary" id="lsave">Сохранить</button><button class="btn" id="ltest">Проверить</button><button class="btn ghost" id="loff">Выключить</button></div>
        <div id="lres"></div>
      </div>
    </div>
    <div class="card">
      <h2>По умолчанию</h2><div class="sub">Подставляются при создании нового видео.</div>
      <div class="fields">
        <label class="f"><span>Точность распознавания речи</span><select id="dwh">
          ${[["auto", "Авто (turbo на видеокарте, small на процессоре)"], ["small", "Small — быстро"], ["medium", "Medium — точнее, медленнее"], ["large-v3-turbo", "Large turbo — лучшее (нужна видеокарта)"]].map(([v, l]) => `<option value="${v}" ${D.whisper === v ? "selected" : ""}>${l}</option>`).join("")}</select></label>
        <label class="f"><span>Язык видео</span><select id="dlang">${[["", "Определять сам"], ["ru", "Русский"], ["en", "English"], ["uk", "Українська"]].map(([v, l]) => `<option value="${v}" ${D.lang === v ? "selected" : ""}>${l}</option>`).join("")}</select></label>
        <label class="f"><span>Кодирование видео</span><select id="denc">${[["x264", "Процессор (подходит всем)"], ["nvenc", "Видеокарта NVIDIA — быстро"], ["qsv", "Intel Quick Sync"], ["amf", "Видеокарта AMD"], ["x264-hq", "Процессор, макс. качество (медленно)"]].map(([v, l]) => `<option value="${v}" ${D.encoder === v ? "selected" : ""}>${l}</option>`).join("")}</select></label>
        <label class="f"><span>Качество скачивания</span><select id="dh">${[[1080, "1080p"], [1440, "1440p — кроп чётче"], [2160, "4K — максимум, качается дольше"]].map(([v, l]) => `<option value="${v}" ${+D.height === v ? "selected" : ""}>${l}</option>`).join("")}</select></label>
        <label class="f"><span>Куда выкладываешь (для вкладки «Публикация»)</span><div class="row" id="dplat">${[["yt", "YouTube Shorts"], ["tt", "TikTok"], ["ig", "Instagram Reels"]].map(([v, l]) => `<label class="toggle" style="padding:0 10px 0 0"><input type="checkbox" value="${v}" ${(D.platforms || []).includes(v) ? "checked" : ""}><span class="sw"></span><span><b>${l}</b></span></label>`).join("")}</div></label>
        <div class="row"><button class="btn primary" id="dsave">Сохранить</button></div>
      </div>
    </div>
    <div class="card">
      <h2>Папки</h2><div class="sub">Куда сохранять готовые шортсы и где хранить рабочие файлы.</div>
      <div class="fields">
        ${dirField("odir", "Готовые шортсы и обложки", D.output_dir, D.output_dir_eff, "output")}
        ${dirField("wdir", "Рабочие файлы: скачанные видео, распознанный текст, озвучка (занимают много места)", D.work_dir, D.work_dir_eff, "work")}
        <label class="toggle"><input type="checkbox" id="dmove" checked><span class="sw"></span><span><b>Перенести уже сделанное в новые папки</b><small>иначе старые проекты останутся на прежнем месте, но тоже будут видны</small></span></label>
        <div class="row"><button class="btn primary" id="dirsave">Сохранить</button><button class="btn ghost" id="dirreset">Вернуть по умолчанию</button></div>
      </div>
    </div>
    <div class="card">
      <h2>Озвучка</h2><div class="sub">Голос, который читает фразу-завязку в начале ролика.</div>
      <div class="fields">
        <div class="provs" id="vengs">${[["elevenlabs", "ElevenLabs", "самый живой · нужен VPN"], ["yandex", "Яндекс", "живые русские · без VPN"], ["edge", "Microsoft", "бесплатно"], ["piper", "Piper", "офлайн, роботичный"]].map(([v, n, h]) => `<button data-veng="${v}" class="${(D.voice_engine === v || (D.voice_engine === "auto" && v === "edge")) ? "on" : ""}">${n}<small>${h}</small></button>`).join("")}</div>
        <div id="veng-elevenlabs" class="vblock">
          <label class="f"><span>API-ключ ElevenLabs <a href="#" data-url="https://elevenlabs.io/app/settings/api-keys">где взять</a></span><input type="password" id="elkey" value="${esc(T.eleven_key)}" placeholder="sk_…"></label>
          <label class="f"><span>Голос <a href="#" data-url="https://elevenlabs.io/app/voice-library?language=ru">библиотека русских голосов</a> — добавь понравившийся в «My Voices», и он появится тут</span>
            <div class="row" style="flex-wrap:nowrap"><select id="elvoice"><option value="${esc(D.eleven_voice)}">${esc(D.eleven_voice_name || (D.eleven_voice ? D.eleven_voice : "— загрузи список —"))}</option></select><button class="btn" id="elload">Загрузить голоса</button></div></label>
          <label class="f"><span>Модель</span><select id="elmodel">${T.eleven_models.map((m) => `<option ${D.eleven_model === m ? "selected" : ""}>${m}</option>`).join("")}</select></label>
          <div class="small muted">Бесплатно: около 10 минут речи в месяц, хватит примерно на 150 роликов. Бесплатный тариф ElevenLabs не разрешает коммерческое использование.</div>
        </div>
        <div id="veng-yandex" class="vblock">
          <label class="f"><span>API-ключ сервисного аккаунта SpeechKit <a href="#" data-url="https://console.yandex.cloud/">консоль Yandex Cloud</a></span><input type="password" id="yakey" value="${esc(T.yandex_key)}" placeholder="AQVN…"></label>
          <div class="small muted">Консоль → сервисный аккаунт с ролью <b>ai.speechkit-tts.user</b> → «Создать API-ключ». Оплата в рублях, новым аккаунтам дают стартовый грант.</div>
          <label class="f"><span>Голос</span><select id="yavoice">${Object.entries(T.yandex_voices).map(([k, l]) => `<option value="${k}" ${D.yandex_voice === k ? "selected" : ""}>${l}</option>`).join("")}</select></label>
          <label class="f"><span>Интонация</span><select id="yarole">${[["", "обычная"], ["good", "радостная"], ["friendly", "дружелюбная"], ["neutral", "нейтральная"], ["strict", "строгая"], ["evil", "раздражённая"], ["whisper", "шёпот"]].map(([v, l]) => `<option value="${v}" ${(D.yandex_role || "") === v ? "selected" : ""}>${l}</option>`).join("")}</select></label>
          <div class="small muted">Не у всех голосов есть все интонации. Если голос ругается на интонацию, выбери «обычная».</div>
        </div>
        <div id="veng-edge" class="vblock">
          <label class="f"><span>Голос</span><select id="vname">${Object.entries(S.settings.voices).map(([k, l]) => `<option value="${k}" ${D.voice_name === k ? "selected" : ""}>${l}</option>`).join("")}</select></label>
          <div class="small muted">Сервис Microsoft бывает недоступен из России. Если не отвечает, используется офлайн-голос.</div>
        </div>
        <div id="veng-piper" class="vblock"><div class="small muted">Работает без интернета, но звучит заметно синтетически.</div></div>
        <label class="f"><span>Скорость речи: <b id="vrl">${D.voice_rate > 0 ? "+" : ""}${D.voice_rate}%</b></span><input type="range" id="vrate" min="-20" max="35" step="1" value="${D.voice_rate}" style="width:100%;accent-color:#ff2e63"></label>
        <label class="f"><span>Фраза для проверки</span><input type="text" id="vtext" value="Смотри, что будет, если врезаться в грузовик на полной скорости"></label>
        <label class="toggle"><input type="checkbox" id="von" ${D.voice ? "checked" : ""}><span class="sw"></span><span><b>Включать озвучку по умолчанию</b></span></label>
        <div class="row"><button class="btn primary" id="vsave">Сохранить</button><button class="btn" id="vplay">${IC.play}Прослушать</button></div>
      </div>
    </div>
  </div></div>`;
  $$("[data-pickdir]").forEach((b) => b.onclick = async () => {
    const inp = $("#" + b.dataset.pickdir);
    const start = inp.value || inp.placeholder;
    let p = "";
    try {
      p = window.pywebview && window.pywebview.api ? await window.pywebview.api.pick_folder(start)
        : (await api.post("/api/pick_folder", { start })).path;
    } catch (e) { toast(e.message, "err"); }
    if (p) inp.value = p;
  });
  $$("[data-opendir]").forEach((b) => b.onclick = () => api.post("/api/open", { which: b.dataset.opendir }));
  const saveDirs = async (o, w) => {
    $("#dirsave").disabled = true;
    try {
      S.settings = await api.post("/api/settings", { defaults: { output_dir: o, work_dir: w }, move: $("#dmove").checked });
      toast($("#dmove").checked ? "Папки сохранены, файлы перенесены" : "Папки сохранены", "ok");
      pageSettings(main);
    } catch (e) { toast(e.message, "err"); $("#dirsave").disabled = false; }
  };
  $("#dirsave").onclick = () => saveDirs($("#odir").value.trim(), $("#wdir").value.trim());
  $("#dirreset").onclick = () => saveDirs("", "");
  $("#vrate").oninput = (e) => $("#vrl").textContent = (e.target.value > 0 ? "+" : "") + e.target.value + "%";
  let veng = D.voice_engine === "auto" ? "edge" : D.voice_engine;
  const showV = () => { $$(".vblock").forEach((b) => b.hidden = b.id !== "veng-" + veng); $$("[data-veng]").forEach((b) => b.classList.toggle("on", b.dataset.veng === veng)); };
  showV();
  $$("[data-veng]").forEach((b) => b.onclick = () => { veng = b.dataset.veng; showV(); });
  $$("[data-url]").forEach((a) => a.onclick = (e) => { e.preventDefault(); openUrl(a.dataset.url); });
  $("#elkey").onfocus = (e) => { if (e.target.value.includes("…")) e.target.value = ""; };
  $("#yakey").onfocus = (e) => { if (e.target.value.includes("…")) e.target.value = ""; };
  $("#elload").onclick = async () => {
    $("#elload").disabled = true;
    try {
      const r = await api.post("/api/eleven_voices", { key: $("#elkey").value });
      const cur = $("#elvoice").value;
      const ru = r.voices.sort((a, b) => (b.category === "cloned" || b.category === "professional") - (a.category === "cloned" || a.category === "professional"));
      $("#elvoice").innerHTML = ru.map((v) => `<option value="${v.id}" ${v.id === cur ? "selected" : ""}>${esc(v.name)}${v.desc ? " — " + esc(v.desc) : ""}</option>`).join("");
      toast(`Загружено голосов: ${r.voices.length}`, "ok");
    } catch (e) { toast(e.message, "err"); }
    $("#elload").disabled = false;
  };
  const vopts = () => ({
    voice_engine: veng === "edge" ? "auto" : veng, voice_name: $("#vname").value, voice_rate: +$("#vrate").value,
    eleven_voice: $("#elvoice").value, eleven_voice_name: $("#elvoice").selectedOptions[0]?.textContent.split(" — ")[0] || "",
    eleven_model: $("#elmodel").value, yandex_voice: $("#yavoice").value, yandex_role: $("#yarole").value,
  });
  const saveV = async () => {
    S.settings = await api.post("/api/settings", { defaults: { ...vopts(), voice: $("#von").checked },
      tts: { eleven_key: $("#elkey").value, yandex_key: $("#yakey").value, eleven_model: $("#elmodel").value, yandex_role: $("#yarole").value } });
    S.form = null;
  };
  $("#vsave").onclick = async () => { try { await saveV(); toast("Сохранено", "ok"); } catch (e) { toast(e.message, "err"); } };
  $("#vplay").onclick = async () => { try { await saveV(); } catch (e) { toast(e.message, "err"); return; } playVoice($("#vtext").value, $("#vplay"), vopts()); };
  const P = S.settings.providers;
  const showFields = () => {
    $("#fbase").style.display = ["custom", "openai", "ollama"].includes(L.provider) ? "" : "none";
    $("#fkey").style.display = L.provider === "ollama" ? "none" : "";
  };
  showFields();
  $$(".provs button[data-p]").forEach((b) => b.onclick = () => {
    const was = L.provider; L.provider = b.dataset.p;
    $$(".provs button[data-p]").forEach((x) => x.classList.toggle("on", x === b));
    if (was !== L.provider) {
      $("#lbase").value = P[L.provider].base || ""; $("#lmodel").value = P[L.provider].model || "";
      if (L.has_key && $("#lkey").value === L.key) $("#lkey").value = "";
    }
    showFields();
  });
  // при клике по полю с замаскированным ключом — очищаем, чтобы вставка заменила ключ целиком
  $("#lkey").onfocus = (e) => { if (e.target.value.includes("…")) e.target.value = ""; };
  $("#lkey").onblur = (e) => { if (!e.target.value.trim() && L.has_key) e.target.value = L.key; };
  const res = (ok, text) => $("#lres").innerHTML = `<div class="result ${ok ? "ok" : "err"}">${esc(text)}</div>`;
  const saveL = async (provider) => {
    S.settings = await api.post("/api/settings", { llm: { provider: provider || L.provider, base: $("#lbase").value, key: $("#lkey").value, model: $("#lmodel").value } });
    S.form = null;
  };
  $("#lsave").onclick = async () => { try { await saveL(); res(true, "Сохранено"); } catch (e) { res(false, e.message); } };
  $("#loff").onclick = async () => { await saveL("none"); toast("Нейросеть выключена"); pageSettings(main); };
  $("#ltest").onclick = async () => {
    $("#ltest").disabled = true; res(true, "Проверяю…");
    try {
      await saveL(); const r = await api.post("/api/llm_test");
      let t = r.text + (r.balance ? ` · Баланс: ${r.balance}` : "");
      if (/401|invalid|Authentication/i.test(r.text)) t = "Ключ не подходит: сервис его не принял (удалён, вставлен не полностью или от другого аккаунта). Создай новый ключ и вставь его заново.\n\n" + r.text;
      if (/402|Insufficient Balance/i.test(r.text)) t = "Ключ работает, но на балансе нет денег — пополни счёт.\n\n" + r.text;
      res(r.ok, t);
    }
    catch (e) { res(false, e.message); }
    $("#ltest").disabled = false;
  };
  $("#dsave").onclick = async () => {
    S.settings = await api.post("/api/settings", { defaults: { whisper: $("#dwh").value, lang: $("#dlang").value, encoder: $("#denc").value, height: +$("#dh").value, platforms: $$("#dplat input:checked").map((i) => i.value) } });
    S.form = null; toast("Сохранено", "ok");
  };
}

function modalCover(job, file, onEdit, onShow) {
  const m = $("#modal");
  m.innerHTML = `<div class="dlg sm" style="width:min(520px,100%)"><div class="row"><h2 style="margin:0">Обложка</h2><span class="spacer"></span><button class="icon-btn" id="mx">${IC.x}</button></div>
    <img src="/media/clip/${job}/${encodeURIComponent(file)}?v=${Date.now()}" style="width:100%;border-radius:14px;margin-top:14px;display:block">
    <div class="foot"><button class="btn" id="cshow">${IC.folder}Показать в папке</button>${onEdit ? `<button class="btn primary" id="cedit">${IC.edit}Изменить</button>` : ""}</div></div>`;
  m.hidden = false;
  const close = () => { m.hidden = true; m.innerHTML = ""; };
  $("#mx").onclick = close; m.onclick = (e) => { if (e.target === m) close(); };
  $("#cshow").onclick = onShow;
  if (onEdit) $("#cedit").onclick = () => { close(); onEdit(); };
}

/* ============================================================ ПУБЛИКАЦИЯ */
const PICON = { yt: "▶", tt: "♪", ig: "◎" };
let PUBF = "todo", PUBD = null;
async function pagePublish(main) {
  PUBD = await api.get("/api/publish");
  drawPublish(main);
}
function drawPublish(main) {
  const D = PUBD, P = D.platforms;
  const todo = D.items.filter((x) => !x.done), done = D.items.filter((x) => x.done);
  const today = new Date(); today.setHours(0, 0, 0, 0);
  const todayN = D.items.filter((x) => Object.values(x.pub).some((t) => t * 1000 >= today.getTime())).length;
  const list = PUBF === "todo" ? todo : PUBF === "done" ? [...done].sort((a, b) => Math.max(0, ...Object.values(b.pub)) - Math.max(0, ...Object.values(a.pub))) : D.items;
  const next = todo[0];
  main.innerHTML = `<div class="page">
    <div class="head"><div><h1>Публикация</h1><div class="sub">Готовые шортсы из всех видео в одной очереди. Отмечай, где уже выложил.</div></div><span class="grow"></span>
      <div class="stats"><div><b>${todo.length}</b><span>в очереди</span></div><div><b>${done.length}</b><span>опубликовано</span></div><div><b>${todayN}</b><span>сегодня</span></div></div>
    </div>
    ${next && PUBF === "todo" ? nextCard(next, P, D.names) : ""}
    <div class="row" style="margin:26px 0 12px">
      <div class="seg" id="pf">${[["todo", `К публикации · ${todo.length}`], ["done", `Опубликованные · ${done.length}`], ["all", "Все"]].map(([v, l]) => `<button data-v="${v}" class="${PUBF === v ? "on" : ""}">${l}</button>`).join("")}</div>
      <span class="spacer"></span>
      ${PUBF === "todo" && todo.length > 1 ? `<span class="small muted">перетаскивай, чтобы поменять порядок</span><button class="btn sm" id="shuf">${IC.shuffle}Перемешать</button>` : ""}
    </div>
    <div class="plist" id="plist">${list.length ? list.map((x, i) => pubRow(x, i, P, D.names)).join("") :
      `<div class="empty"><div class="big">${PUBF === "done" ? "📭" : "🎉"}</div>${PUBF === "done" ? "Пока ничего не опубликовано" : D.items.length ? "Всё опубликовано! Нарежь новое видео" : "Тут появятся готовые шортсы"}</div>`}</div>
  </div>`;
  $$("#pf button").forEach((b) => b.onclick = () => { PUBF = b.dataset.v; drawPublish(main); });
  if ($("#shuf")) $("#shuf").onclick = async () => { PUBD = await api.post("/api/publish/shuffle"); drawPublish(main); toast("Перемешал: ролики одного видео больше не идут подряд", "ok"); };
  $$("[data-pp]").forEach((b) => b.onclick = () => postTo(b.dataset.key, b.dataset.pp, main));
  $$("[data-pm]").forEach((b) => b.onclick = async (e) => {
    e.stopPropagation();
    const x = D.items.find((i) => i.key === b.dataset.key), on = !(b.dataset.pm in x.pub);
    PUBD = await api.post("/api/publish/mark", { key: x.key, platform: b.dataset.pm, on });
    drawPublish(main);
  });
  $$("[data-pc]").forEach((b) => b.onclick = () => { const x = D.items.find((i) => i.key === b.dataset.key); copy(b.dataset.pc === "title" ? x.title : pubText(x)); });
  $$("[data-pf]").forEach((b) => b.onclick = () => { const x = D.items.find((i) => i.key === b.dataset.key); openFolder(x.job, b.dataset.pf === "cover" ? x.cover_file : x.file); });
  $$("[data-pcov]").forEach((b) => b.onclick = () => { const x = D.items.find((i) => i.key === b.dataset.pcov); modalCover(x.job, x.cover_file, () => { location.hash = "#/job/" + x.job; }, () => openFolder(x.job, x.cover_file)); });
  $$("[data-skip]").forEach((b) => b.onclick = async () => {
    const keys = D.items.map((i) => i.key).filter((k) => k !== b.dataset.skip);
    const lastTodo = keys.filter((k) => !D.items.find((i) => i.key === k).done).length;
    keys.splice(lastTodo, 0, b.dataset.skip);
    PUBD = await api.post("/api/publish/order", { keys }); drawPublish(main);
  });
  // перетаскивание
  let drag = null;
  $$(".prow[draggable=true]").forEach((r) => {
    r.ondragstart = (e) => { drag = r; r.classList.add("drag"); e.dataTransfer.effectAllowed = "move"; };
    r.ondragend = async () => {
      r.classList.remove("drag");
      const keys = $$(".prow").map((x) => x.dataset.key);
      const rest = D.items.map((i) => i.key).filter((k) => !keys.includes(k));
      PUBD = await api.post("/api/publish/order", { keys: [...keys, ...rest] }); drawPublish(main);
    };
    r.ondragover = (e) => {
      e.preventDefault();
      if (!drag || drag === r) return;
      const rect = r.getBoundingClientRect();
      r.parentNode.insertBefore(drag, e.clientY < rect.top + rect.height / 2 ? r : r.nextSibling);
    };
  });
}
function pubText(x) {
  const tags = [...new Set([...(x.hashtags || []), "#shorts"])].join(" ");
  return [x.title, x.description, tags].filter(Boolean).join("\n\n");
}
function coverSrc(x) { return x.cover_file ? `/media/clip/${x.job}/${encodeURIComponent(x.cover_file)}?v=${Math.round(x.rendered_at)}` : x.thumb ? `/media/work/${x.job}/${x.thumb}` : ""; }
function nextCard(x, P, names) {
  return `<div class="next">
    <video src="/media/clip/${x.job}/${encodeURIComponent(x.file)}" poster="${coverSrc(x)}" controls preload="none"></video>
    ${x.cover_file ? `<img class="ncover" src="${coverSrc(x)}" data-pcov="${x.key}" title="Обложка">` : ""}
    <div class="ninfo">
      <span class="pill y">Следующий к публикации</span>
      <h2>${esc(x.title)}</h2>
      <div class="small muted">${esc(x.video)} · ${Math.round(x.duration || 0)} с · ★ ${Math.round(x.score)}</div>
      <div class="ntext">${esc(x.description || "")}<div class="tags">${esc([...new Set([...(x.hashtags || []), "#shorts"])].join(" "))}</div></div>
      <div class="row"><button class="btn sm" data-pc="title" data-key="${x.key}">${IC.copy}Название</button><button class="btn sm" data-pc="all" data-key="${x.key}">${IC.copy}Название + описание + теги</button>
        <button class="btn sm" data-pf="video" data-key="${x.key}">${IC.folder}Видео</button>${x.cover_file ? `<button class="btn sm" data-pf="cover" data-key="${x.key}">${IC.image}Обложка</button>` : ""}</div>
      <div class="pbtns">${P.map((p) => {
        const on = p in x.pub;
        return `<div class="pb ${on ? "on" : ""}"><button class="btn ${on ? "" : "primary"}" data-pp="${p}" data-key="${x.key}">${PICON[p]} ${names[p]}</button>
          <button class="chk" data-pm="${p}" data-key="${x.key}" title="${on ? "Снять отметку" : "Уже выложил — отметить"}">${IC.check}</button></div>`;
      }).join("")}</div>
      <button class="btn sm ghost" data-skip="${x.key}">Отложить в конец очереди</button>
    </div>
  </div>`;
}
function pubRow(x, i, P, names) {
  const last = Math.max(0, ...Object.values(x.pub));
  return `<div class="prow ${x.done ? "done" : ""}" data-key="${x.key}" draggable="${!x.done && PUBF === "todo"}">
    ${!x.done && PUBF === "todo" ? `<span class="grip">${IC.grip}</span><span class="num">${i + 1}</span>` : ""}
    <img class="pthumb" src="${coverSrc(x)}" data-pcov="${x.cover_file ? x.key : ""}" loading="lazy">
    <div class="pmain"><div class="pt">${esc(x.title)}</div><div class="small muted">${esc(x.video)} · ${Math.round(x.duration || 0)} с · ★ ${Math.round(x.score)}${last ? " · опубликовано " + ago(last) : ""}</div></div>
    <div class="chips">${P.map((p) => `<button class="chip ${p in x.pub ? "on" : ""}" data-pm="${p}" data-key="${x.key}" title="${names[p]}: ${p in x.pub ? "опубликовано " + ago(x.pub[p]) + " (нажми, чтобы снять)" : "отметить опубликованным"}">${PICON[p]} ${names[p].split(" ")[0]}</button>`).join("")}</div>
    <button class="icon-btn" data-pc="all" data-key="${x.key}" title="Копировать тексты">${IC.copy}</button>
    <button class="icon-btn" data-pf="video" data-key="${x.key}" title="Показать в папке">${IC.folder}</button>
  </div>`;
}
async function postTo(key, p, main) {
  const x = PUBD.items.find((i) => i.key === key);
  await copy(pubText(x));
  openFolder(x.job, x.file);
  openUrl(UPLOAD[p]);
  toast(`Текст скопирован, файл открыт в папке. Выложил в ${PUBD.names[p]}?`, "", {
    label: "Да, отметить", fn: async () => { PUBD = await api.post("/api/publish/mark", { key, platform: p, on: true }); if (S.page === "publish") drawPublish(main); },
  });
}

let voiceAudio = null;
async function playVoice(text, btn, opts) {
  const D = (S.settings && S.settings.defaults) || {};
  if (!text || !text.trim()) { toast("Фраза пустая — нейросеть придумает её при монтаже"); return; }
  if (voiceAudio) voiceAudio.pause();
  btn && (btn.disabled = true);
  try {
    if (btn) btn.innerHTML = btn.innerHTML.replace("Прослушать", "Синтезирую…");
    const r = await api.post("/api/voice_test", { text, ...(opts || {}) });
    voiceAudio = new Audio(r.url); voiceAudio.play();
    if (r.engine === "piper" && ((opts && opts.voice_engine) || D.voice_engine || "auto") !== "piper") toast("Выбранный сервис не ответил — играет офлайн-голос Piper");
  } catch (e) { toast("Озвучка не получилась: " + e.message, "err"); }
  if (btn) { btn.disabled = false; btn.innerHTML = btn.innerHTML.replace("Синтезирую…", "Прослушать"); }
}

/* ============================================================ фоновый опрос */
async function refresh() {
  try {
    const st = await api.get("/api/state");
    S.tasks = st.tasks;
  } catch { return; }
  const active = S.tasks.filter((t) => t.status === "running" || t.status === "queued");
  const b = $("#qbadge"); b.hidden = !active.length; b.textContent = active.length;
  const run = S.tasks.find((t) => t.status === "running");
  const side = $("#sidetask");
  side.hidden = !run || S.page === "queue";
  if (run) side.innerHTML = `<div class="t">${esc(run.title)}</div><div class="s">${esc(run.detail || run.stage_text)}</div><div class="bar anim"><div style="width:${Math.max(2, run.pct)}%"></div></div>`;
  side.onclick = () => location.hash = "#/queue";
  for (const t of S.tasks) {
    const prev = S.prevStatus[t.id];
    if (prev && prev !== t.status) {
      if (t.status === "done") toast(`<b>Готово:</b> ${esc(t.title)}`, "ok", t.job ? { label: "Смотреть", fn: () => location.hash = "#/job/" + t.job } : null);
      if (t.status === "error") toast(`<b>Ошибка:</b> ${esc(t.error || t.title)}`, "err", { label: "Журнал", fn: () => { openLogs.add(t.id); location.hash = "#/queue"; } });
      if (S.page === "job" && JOB && t.job === JOB.job && !$("#modal").innerHTML) pageJob(JOB.job, true);
    }
    if (S.page === "job" && JOB && t.job === JOB.job && t.status === "running" && t.clips_done.length !== (S.prevStatus[t.id + ":c"] || 0) && !$("#modal").innerHTML) {
      pageJob(JOB.job, true);
    }
    S.prevStatus[t.id] = t.status;
    S.prevStatus[t.id + ":c"] = t.clips_done.length;
  }
  if (S.page === "queue") renderTasks();
  if (++pubTick % 8 === 1) api.get("/api/publish").then((d) => { const n = d.items.filter((x) => !x.done).length; const b = $("#pbadge"); b.hidden = !n; b.textContent = n; }).catch(() => {});
}
let pubTick = 0;
setInterval(refresh, 1000);
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !$("#modal").hidden) { $("#modal").hidden = true; $("#modal").innerHTML = ""; } });

refresh().then(nav);
