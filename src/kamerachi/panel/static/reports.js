"use strict";
// "Hisobot" bo'limi (zona + qoida rejimi): kun / hafta / oy. app.js dagi $, $$, el, api, toast, loaders dan foydalanadi.
// Grafik: bitta o'lchov — bitta rang (legend shart emas, sarlavha nomlaydi); qiymatsiz nuqta — "yo'q" (0 emas).

let reportSpan = "day";
const SVG_NS = "http://www.w3.org/2000/svg";

function svg(tag, attrs = {}, ...children) {
  const node = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  children.forEach((c) => node.append(c));
  return node;
}

function fmt(value, unit) {
  if (value === null || value === undefined) return "ma'lumot yo'q";
  const n = Number.isInteger(value) ? value : Math.round(value * 10) / 10;
  return unit === "%" ? `${n}%` : `${n} ${unit}`;
}

// O'q: 4 ta oraliq, qadam 1/2/5 × 10^n — o'qiladigan raqamlar (13, 38 emas).
function niceStep(max, unit) {
  if (unit === "%" || unit === "ball") return 25; // 0–100 shkala
  const raw = Math.max(max, 1) / 4;
  const power = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 5, 10].map((m) => m * power).find((s) => s >= raw);
  return Math.max(1, step);
}

// Ustunli grafik: 4px yumaloq uchi, ustunlar orasida 2px bo'shliq, xira to'r, kursor — qiymat.
function barChart(points, unit) {
  const W = 640, H = 220, L = 40, R = 8, T = 10, B = 26;
  const values = points.map((p) => p.value).filter((v) => v !== null);
  const step = niceStep(Math.max(0, ...values), unit);
  const top = step * 4;
  const plotW = W - L - R, plotH = H - T - B;
  const slot = plotW / Math.max(points.length, 1);
  const barW = Math.max(2, Math.min(28, slot - 2));
  const y = (v) => T + plotH - (v / top) * plotH;
  const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, role: "img" });
  for (let i = 0; i <= 4; i++) {
    const v = (top / 4) * i;
    root.append(svg("line", { class: i ? "gridline" : "baseline", x1: L, x2: W - R, y1: y(v), y2: y(v) }));
    root.append(svg("text", { class: "axis", x: L - 6, y: y(v) + 4, "text-anchor": "end" }, unit === "%" ? `${v}%` : String(v)));
  }
  const labelEvery = Math.ceil(points.length / 12);
  const wrap = el("div", { class: "chart-wrap viz" });
  const tip = el("div", { class: "chart-tip", hidden: true });
  points.forEach((p, i) => {
    const cx = L + slot * i + slot / 2;
    if (p.value === null) {
      root.append(svg("text", { class: "nodata", x: cx, y: T + plotH - 4, "text-anchor": "middle" }, "—"));
    } else if (p.value > 0) {
      const h = Math.max(1, (p.value / top) * plotH), x = cx - barW / 2, yy = T + plotH - h, r = Math.min(4, barW / 2, h);
      // tepasi yumaloq, pasti tekis (asosga tayangan)
      root.append(svg("path", { class: "bar", d: `M${x},${T + plotH} V${yy + r} Q${x},${yy} ${x + r},${yy} H${x + barW - r} Q${x + barW},${yy} ${x + barW},${yy + r} V${T + plotH} Z` }));
    }
    if (i % labelEvery === 0) root.append(svg("text", { class: "axis", x: cx, y: H - 8, "text-anchor": "middle" }, p.label));
    const hit = svg("rect", { class: "hit", x: L + slot * i, y: T, width: slot, height: plotH });
    const show = () => {
      tip.textContent = `${p.label}: ${fmt(p.value, unit)}`;
      tip.style.left = `${(cx / W) * 100}%`;
      tip.style.top = `${((p.value ? y(p.value) : T + plotH) / H) * 100}%`;
      tip.hidden = false;
    };
    hit.addEventListener("mouseenter", show);
    hit.addEventListener("mouseleave", () => { tip.hidden = true; });
    root.append(hit);
  });
  wrap.append(root, tip);
  return wrap;
}

function tableView(points, unit) {
  return el("details", {}, el("summary", {}, "Jadval ko'rinishi"),
    el("div", { class: "table-wrap" }, el("table", { class: "table" },
      el("thead", {}, el("tr", {}, el("th", {}, "Vaqt"), el("th", {}, "Qiymat"))),
      el("tbody", {}, points.map((p) => el("tr", {}, el("td", {}, p.label), el("td", {}, fmt(p.value, unit))))))));
}

function delta(now, before, unit, goodUp) {
  if (now === null || now === undefined || before === null || before === undefined) return null;
  const diff = Math.round((now - before) * 10) / 10;
  if (Math.abs(diff) < 0.5) return el("div", { class: "kpi-delta" }, "o'tgan davr bilan bir xil");
  const good = (diff > 0) === goodUp;
  return el("div", { class: `kpi-delta ${good ? "good" : "bad"}` },
    `${good ? "▲ yaxshilandi" : "▼ yomonlashdi"}: ${diff > 0 ? "+" : ""}${diff}${unit === "%" ? " foiz punkt" : ` ${unit}`}`);
}

function kpi(label, value, extra) {
  return el("div", { class: "kpi" }, el("div", { class: "kpi-label" }, label), el("div", { class: "kpi-value" }, value), extra);
}

function zoneKpis(z, data) {
  const prev = z.previous || {};
  const name = `${z.zone}`;
  if (z.kind === "post") {
    return kpi(`${name}: ${data.present_label.toLowerCase()}`, fmt(z.coverage_pct, "%"), delta(z.coverage_pct, prev.coverage_pct, "%", true));
  }
  if (z.kind === "door") return kpi(`${name}: kirdi`, `${z.entered} kishi`, delta(z.entered, prev.entered, "kishi", true));
  if (z.kind === "queue") return kpi(`${name}: uzun navbat`, `${z.long_queue_minutes} daq`, delta(z.long_queue_minutes, prev.long_queue_minutes, "daq", false));
  return kpi(`${name}: eng ko'p bir vaqtda`, z.peak === null ? "—" : `${z.peak} kishi`);
}

function subtitle(z, data) {
  if (data.kind === "day") {
    if (z.kind === "post") return z.has_data ? `Bo'sh qolish (${z.empty_incidents} marta), eng uzuni ${z.longest_empty_min} daqiqa` : "Ma'lumot yo'q";
    if (z.kind === "door") return `Kirdi ${z.entered}, chiqdi ${z.exited}`;
    if (z.kind === "queue") return z.has_data ? `Uzun navbat ${z.long_queue_minutes} daqiqa, eng ko'p ${z.peak} kishi` : "Ma'lumot yo'q";
    return z.has_data ? `Bir vaqtda eng ko'p ${z.peak} kishi` : "Ma'lumot yo'q";
  }
  return `${z.days_with_data} kun ma'lumot bor`;
}

function renderStaff(data) {
  const box = $("#report-staff");
  if (!data.staff.length && !(data.absent || []).length) { box.replaceChildren(); return; }
  const day = data.kind === "day";
  const head = day ? ["Xodim", "Birinchi", "Oxirgi", "Kechikish", "Postda"] : ["Xodim", "Kelgan kunlar", "Kechikkan", "O'rtacha kechikish", "Postda"];
  const hours = (m) => (m >= 60 ? `${Math.round(m / 6) / 10} soat` : `${m} daq`);
  const rows = data.staff.map((s) => el("tr", {}, ...(day
    ? [s.name, s.first, s.last, s.late_min ? `${s.late_min} daq` : "—", hours(s.post_minutes)]
    : [s.name, `${s.days_seen}/${data.open_days}`, s.late_days ? `${s.late_days} marta` : "—", s.avg_late_min ? `${s.avg_late_min} daq` : "—", hours(s.post_minutes)]
  ).map((v) => el("td", {}, v))));
  (data.absent || []).forEach((name) => rows.push(el("tr", {}, el("td", {}, name), el("td", { colspan: 4, class: "muted" }, "bugun tanilmadi"))));
  box.replaceChildren(el("h3", {}, "👤 Xodimlar (yuzidan tanilgan)"),
    el("div", { class: "table-wrap" }, el("table", { class: "table" },
      el("thead", {}, el("tr", {}, head.map((h) => el("th", {}, h)))), el("tbody", {}, rows))));
}

function renderReport(data) {
  const range = data.first === data.last ? data.first : `${data.first} — ${data.last}`;
  $("#report-caption").textContent = data.kind === "day"
    ? (data.closed ? `${range}: dam olish kuni` : `${range} · soatlar bo'yicha`)
    : `${range} · ${data.open_days} ish kuni · o'tgan shuncha davr bilan solishtirildi`
      + (data.excluded_today ? " · bugun tugamagani uchun kirmadi" : "");
  $("#report-kpis").replaceChildren(...data.zones.map((z) => zoneKpis(z, data)));
  $("#report-charts").replaceChildren(...data.zones.filter((z) => z.series.length).map((z) =>
    el("div", { class: "card chart-card" },
      el("h3", {}, `${z.camera} · ${z.zone} — ${z.measure}`),
      el("p", { class: "chart-sub" }, subtitle(z, data)),
      barChart(z.series, z.unit), tableView(z.series, z.unit))));
  renderStaff(data);
}

async function loadReports() {
  const dayInput = $("#report-day");
  const params = new URLSearchParams({ span: reportSpan });
  if (dayInput.value) params.set("day", dayInput.value);
  try {
    const data = await api(`/api/shop/report?${params}`);
    dayInput.max = data.today;
    if (!dayInput.value) dayInput.value = data.today;
    renderReport(data);
  } catch (err) {
    $("#report-kpis").replaceChildren();
    $("#report-charts").replaceChildren(el("p", { class: "muted" }, err.message));
    $("#report-staff").replaceChildren();
  }
}

$$(".report-controls [data-span]").forEach((b) => b.addEventListener("click", () => {
  reportSpan = b.dataset.span;
  $$(".report-controls [data-span]").forEach((x) => {
    x.classList.toggle("active", x === b);
    x.setAttribute("aria-pressed", x === b ? "true" : "false");
  });
  loadReports();
}));
$("#report-day").addEventListener("change", loadReports);
loaders.reports = loadReports;
