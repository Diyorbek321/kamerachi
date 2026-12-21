"use strict";
// O'quv markaz "Hisobot" bo'limi: Kunlik / Reyting / O'qituvchi + CSV eksport + chop etish.
// app.js ($, $$, el, api, toast, loaders, openTab) va reports.js (barChart, tableView, kpi, delta) dan foydalanadi.
// Hamma matn el() → textContent orqali qo'yiladi (XSS'dan himoya).

const edu = { view: "day", teacher: "", teachers: null };

const dash = () => el("span", { class: "muted" }, "—");
const mins = (v) => (v === null || v === undefined ? dash() : v === 0 ? "0" : `${v} daq`);
const pct = (v) => (v === null || v === undefined ? dash() : `${Math.round(v)}%`);

function counted(value, ok) {
  if (value === null || value === undefined || ok) return pct(value);
  return el("span", { class: "muted", title: "Namuna kam — bahoga kirmadi" }, `${Math.round(value)}%*`);
}

function scoreBadge(value) {
  if (value === null || value === undefined) return el("span", { class: "score s-none", title: "Kamera ma'lumoti yo'q — baholanmadi" }, "—");
  const kind = value >= 80 ? "good" : value >= 60 ? "mid" : "bad";
  return el("span", { class: `score s-${kind}` }, String(Math.round(value)));
}

function change(now, before) {
  if (now === null || before === null || now === undefined || before === undefined) return dash();
  const diff = Math.round((now - before) * 10) / 10;
  if (Math.abs(diff) < 0.5) return el("span", { class: "muted" }, "=");
  return el("span", { class: diff > 0 ? "up" : "down", title: `O'tgan davr: ${before}` }, `${diff > 0 ? "▲" : "▼"} ${Math.abs(diff)}`);
}

// Kenglik CSSOM orqali beriladi: panel CSP inline style="" atributini bloklaydi.
function meter(value, tone = "", big = false) {
  const bar = el("i", { class: tone });
  bar.style.width = `${Math.max(0, Math.min(100, value))}%`;
  return el("div", { class: big ? "meter big" : "meter" }, bar);
}

function teacherLink(name) {
  return el("a", { href: "#", class: "teacher-link", onclick: (e) => { e.preventDefault(); showTeacher(name); } }, name);
}

// Jadval: har katakka data-label — telefonda qator karta bo'lib ko'rinadi.
function table(head, rows, cls = "") {
  return el("div", { class: `table-wrap ${cls}` }, el("table", { class: "table stack" },
    el("thead", {}, el("tr", {}, head.map(([label, num]) => el("th", { class: num ? "num" : "" }, label)))),
    el("tbody", {}, rows.map((cells) => el("tr", {}, cells.map((c, i) =>
      el("td", { class: head[i][1] ? "num" : "", "data-label": head[i][0] }, c)))))));
}

function alertsCell(alerts) {
  if (!alerts.length) return el("span", { class: "ok-mark" }, "✓");
  return el("div", { class: "alerts" }, alerts.map((a) => el("div", {}, a)));
}

// Ustun: [sarlavha, raqammi, modul (null — doim), qiymat]. O'chirilgan modul ustuni ko'rsatilmaydi.
const LESSON_COLS = [
  ["Kechikish", 1, null, (r) => mins(r.late_min)],
  ["Erta ketish", 1, null, (r) => mins(r.early_leave_min)],
  ["Zonada", 1, null, (r) => pct(r.presence_pct)],
  ["Tik turib", 1, "standing", (r) => counted(r.standing_pct, r.standing_counted)],
  ["Bedjik", 1, "badge", (r) => counted(r.badge_pct, r.badge_counted)],
  ["Material", 1, "material", (r) => pct(r.material_pct)],
  ["Baho", 0, null, (r) => el("span", { title: r.parts.map((p) => `${p.label} ${p.value}`).join(" · ") || "Baholanmadi" }, scoreBadge(r.score))],
  ["Ogohlantirish", 0, null, (r) => alertsCell(r.alerts)],
];
const shown = (cols) => cols.filter((c) => !c[2] || (edu.features || {})[c[2]] !== false);
const lessonHead = () => shown(LESSON_COLS).map(([label, num]) => [label, num]);

function lessonCells(r, withDay) {
  const who = withDay ? [`${r.day.slice(8, 10)}.${r.day.slice(5, 7)}`] : [];
  const teacher = el("div", {}, teacherLink(r.teacher), r.group ? el("span", { class: "muted" }, ` · ${r.group}`) : null);
  return [...who, `${r.start}–${r.end}`, r.room, ...(withDay ? [] : [teacher]), ...shown(LESSON_COLS).map((c) => c[3](r))];
}

// ---------- Kunlik ----------
function renderDay(d) {
  edu.features = d.features;
  const k = d.kpis;
  $("#edu-caption").textContent = `${fmtDay(d.day)} · ${k.lessons} ta dars` + (d.day === d.today ? " · bugun (tugamagan darslar to'liq emas)" : "");
  const tiles = [
    kpi("Darslar", String(k.lessons), el("div", { class: "kpi-delta" }, `${k.scored} tasi baholandi`)),
    kpi("O'rtacha baho", k.avg_score === null ? "—" : String(Math.round(k.avg_score))),
    kpi("Kechikkan darslar", String(k.late)),
    kpi("Ogohlantirishli", String(k.flagged)),
  ];
  if (k.no_data) tiles.push(kpi("Kamera ma'lumoti yo'q", String(k.no_data), el("div", { class: "kpi-delta bad" }, "kamera yoki xizmatni tekshiring")));
  const body = d.lessons.length
    ? table([["Vaqt", 0], ["Xona", 0], ["O'qituvchi", 0], ...lessonHead()], d.lessons.map((r) => lessonCells(r, false)))
    : el("div", { class: "card empty" }, "Bu kun uchun jadvalda dars yo'q.");
  $("#edu-body").replaceChildren(el("div", { class: "kpis" }, tiles), body, legend());
}

// ---------- Reyting ----------
function renderRating(d) {
  edu.features = d.features;
  $("#edu-caption").textContent = `${fmtDay(d.first)} — ${fmtDay(d.last)} · ${d.days} kun · o'tgan shuncha davr bilan solishtirildi`;
  const ranked = d.teachers.filter((t) => t.score !== null);
  const weak = ranked.filter((t) => t.score < 60).length;
  const best = ranked[0];
  const tiles = [
    kpi("O'rtacha baho", d.avg_score === null ? "—" : String(Math.round(d.avg_score)), delta(d.avg_score, d.previous_avg_score, "ball", true)),
    kpi("O'qituvchilar", String(d.teachers.length), el("div", { class: "kpi-delta" }, `${ranked.length} tasi baholandi`)),
    kpi("Eng yuqori", best ? best.teacher : "—", best ? el("div", { class: "kpi-delta" }, `${Math.round(best.score)} ball`) : null),
    kpi("E'tibor kerak (60 dan past)", String(weak)),
  ];
  const cols = shown([
    ["#", 1, null, (t) => String(t.place)],
    ["O'qituvchi", 0, null, (t) => teacherLink(t.teacher)],
    ["Baho", 0, null, (t) => scoreBadge(t.score)],
    ["", 0, null, (t) => meter(t.score || 0)],
    ["O'zgarish", 1, null, (t) => change(t.score, t.previous_score)],
    ["Darslar", 1, null, (t) => `${t.scored}/${t.lessons}`],
    ["Kechikish o'rt.", 1, null, (t) => mins(t.late_avg === null ? null : Math.round(t.late_avg))],
    ["Zonada", 1, null, (t) => pct(t.presence_avg)],
    ["Tik turib", 1, "standing", (t) => pct(t.standing_avg)],
    ["Bedjik", 1, "badge", (t) => pct(t.badge_avg)],
    ["Ogohl.", 1, null, (t) => String(t.alerts)],
  ]);
  const rows = d.teachers.map((t) => cols.map((c) => c[3](t)));
  const body = rows.length
    ? table(cols.map(([label, num]) => [label, num]), rows, "rating")
    : el("div", { class: "card empty" }, "Bu davrda dars yo'q.");
  $("#edu-body").replaceChildren(el("div", { class: "kpis" }, tiles), body,
    el("p", { class: "muted small" }, "Baho 0–100: vaqtida kelish/ketish, zonada bo'lish, tik turish, bedjik, material. O'lchanmagan mezon hisobga olinmaydi. O'qituvchi ismini bosing — batafsil sahifa."));
}

// ---------- O'qituvchi ----------
const VERDICT = { strong: ["Kuchli tomon", "ok"], ok: ["Yaxshi", "warn"], weak: ["E'tibor kerak", "bad"] };

function criteriaCard(items) {
  if (!items.length) return el("div", { class: "card" }, el("h3", {}, "Mezonlar"), el("p", { class: "muted" }, "Baholangan dars yo'q."));
  return el("div", { class: "card chart-card" }, el("h3", {}, "Mezonlar bo'yicha"),
    el("p", { class: "chart-sub" }, "Har mezon 0–100, davrdagi baholangan darslar o'rtachasi"),
    el("div", { class: "criteria" }, items.map((c) => {
      const [label, tone] = VERDICT[c.verdict];
      return el("div", { class: "criterion" },
        el("div", { class: "criterion-head" }, el("strong", {}, c.label), el("span", { class: `badge ${tone}` }, label)),
        meter(c.value, c.verdict, true),
        el("div", { class: "muted small" }, `${c.value} / 100 · ${c.lessons} dars`));
    })));
}

function renderTeacher(d) {
  edu.features = d.features;
  $("#edu-caption").textContent = `${d.teacher} · ${fmtDay(d.first)} — ${fmtDay(d.last)} · ${d.days} kun`;
  const tiles = [
    kpi("Baho", d.score === null ? "—" : String(Math.round(d.score)), delta(d.score, d.previous_score, "ball", true)),
    kpi("Reytingda o'rni", d.place ? `${d.place} / ${d.ranked}` : "—"),
    kpi("Darslar", `${d.scored}/${d.lessons}`, el("div", { class: "kpi-delta" }, "baholangan / jami")),
    kpi("Kechikkan darslar", String(d.late_lessons), d.late_avg ? el("div", { class: "kpi-delta bad" }, `o'rtacha ${Math.round(d.late_avg)} daq`) : null),
    kpi("Ogohlantirishlar", String(d.alerts)),
  ];
  const trend = el("div", { class: "card chart-card" }, el("h3", {}, "Kunlik o'rtacha baho"),
    el("p", { class: "chart-sub" }, "Dars bo'lmagan yoki baholanmagan kun — «—»"),
    barChart(d.trend, "ball"), tableView(d.trend, "ball"));
  const lessons = d.recent.length
    ? table([["Sana", 0], ["Vaqt", 0], ["Xona", 0], ...lessonHead()], d.recent.map((r) => lessonCells(r, true)))
    : el("div", { class: "card empty" }, "Bu davrda dars yo'q.");
  $("#edu-body").replaceChildren(el("div", { class: "kpis" }, tiles),
    el("div", { class: "teacher-grid" }, trend, criteriaCard(d.criteria)),
    el("h3", {}, "Darslar"), lessons, legend());
}

function legend() {
  return el("p", { class: "muted small" }, "* — namuna kam, bahoga kirmagan. «—» — o'lchanmagan. Baho ustiga sichqonchani olib boring — mezonlar bo'yicha bo'linishi.");
}

// ---------- Boshqaruv ----------
function fmtDay(iso) { return `${iso.slice(8, 10)}.${iso.slice(5, 7)}.${iso.slice(0, 4)}`; }

function params(kind) {
  const p = new URLSearchParams();
  if ($("#edu-day").value) p.set("day", $("#edu-day").value);
  if (kind !== "day") p.set("days", $("#edu-span").value);
  if (kind === "teacher") p.set("name", edu.teacher);
  return p;
}

async function loadTeachers() {
  if (edu.teachers) return;
  edu.teachers = await api("/api/edu/teachers");
  $("#edu-teacher").replaceChildren(...edu.teachers.map((t) => el("option", { value: t }, t)));
  if (!edu.teacher || !edu.teachers.includes(edu.teacher)) edu.teacher = edu.teachers[0] || "";
  $("#edu-teacher").value = edu.teacher;
}

function syncControls() {
  $$("[data-edu-view]").forEach((b) => {
    const on = b.dataset.eduView === edu.view;
    b.classList.toggle("active", on);
    b.setAttribute("aria-pressed", on ? "true" : "false");
  });
  $("#edu-span").hidden = edu.view === "day";
  $("#edu-teacher").hidden = edu.view !== "teacher";
  $("#edu-prev").hidden = $("#edu-next").hidden = edu.view !== "day";
}

async function loadEdu() {
  syncControls();
  const body = $("#edu-body");
  body.classList.add("loading");
  try {
    if (edu.view === "teacher") {
      await loadTeachers();
      if (!edu.teacher) throw new Error("Jadvalda o'qituvchi yo'q — avval \"Jadval\" bo'limini to'ldiring");
    }
    const data = await api(`/api/edu/${edu.view}?${params(edu.view)}`);
    const input = $("#edu-day");
    input.max = data.today;
    if (!input.value) input.value = data.today;
    ({ day: renderDay, rating: renderRating, teacher: renderTeacher })[edu.view](data);
  } catch (err) {
    $("#edu-caption").textContent = "";
    body.replaceChildren(el("div", { class: "card empty" }, err.message));
  } finally {
    body.classList.remove("loading");
  }
}

function showTeacher(name) {
  edu.view = "teacher";
  edu.teacher = name;
  if ($("#edu-teacher").querySelector(`option[value="${CSS.escape(name)}"]`)) $("#edu-teacher").value = name;
  loadEdu();
  window.scrollTo(0, 0);
}

function shiftDay(step) {
  const input = $("#edu-day");
  const d = new Date(`${input.value || input.max}T12:00:00`);
  d.setDate(d.getDate() + step);
  const iso = d.toISOString().slice(0, 10);
  if (input.max && iso > input.max) return;
  input.value = iso;
  loadEdu();
}

async function exportCsv(button) {
  const p = params(edu.view);
  p.set("kind", edu.view);
  await busy(button, async () => {
    const response = await fetch(`/api/edu/export?${p}`, { credentials: "same-origin" });
    if (!response.ok) {
      const payload = await response.json().catch(() => ({}));
      throw new Error(payload.error || `Xato (${response.status})`);
    }
    const name = (response.headers.get("content-disposition") || "").match(/filename="([^"]+)"/)?.[1] || "hisobot.csv";
    const url = URL.createObjectURL(await response.blob());
    const a = el("a", { href: url, download: name });
    document.body.append(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    toast(`${name} yuklab olindi — Excel'da oching`);
  });
}

$$("[data-edu-view]").forEach((b) => b.addEventListener("click", () => { edu.view = b.dataset.eduView; loadEdu(); }));
$("#edu-day").addEventListener("change", loadEdu);
$("#edu-span").addEventListener("change", loadEdu);
$("#edu-teacher").addEventListener("change", (e) => { edu.teacher = e.target.value; loadEdu(); });
$("#edu-prev").addEventListener("click", () => shiftDay(-1));
$("#edu-next").addEventListener("click", () => shiftDay(1));
$("#edu-export").addEventListener("click", (e) => exportCsv(e.currentTarget));
$("#edu-print").addEventListener("click", () => {
  $("#edu-print-title").textContent = $("#edu-caption").textContent;
  window.print();
});
loaders.edu = () => { edu.teachers = null; loadEdu(); };
