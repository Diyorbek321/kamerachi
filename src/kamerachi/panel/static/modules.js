"use strict";
// "Modullar": biznesga kerakli funksiyalarni yoqish/o'chirish va taxminiy yuklama. (app.js dagi el/api/busy/toast)

const WEIGHT = {
  light: { label: "Yengil", tone: "ok" },
  medium: { label: "O'rta", tone: "warn" },
  heavy: { label: "Og'ir", tone: "bad" },
};
const LOAD_TEXT = {
  light: "Kompyuter bemalol tortadi",
  medium: "Ishlaydi, lekin boshqa og'ir dastur ochmang",
  heavy: "Kompyuter qiynaladi — modullarni kamaytiring yoki tahlil oralig'ini oshiring",
};

function weightChip(weight) {
  const w = WEIGHT[weight] || WEIGHT.light;
  return el("span", { class: `chip chip-${w.tone}` }, w.label);
}

function renderLoad(load) {
  const pct = Math.min(100, load.cpu_pct);
  const w = WEIGHT[load.level];
  // Panel CSP inline style="" ni bloklaydi — CSS o'zgaruvchisi CSSOM orqali beriladi.
  const ring = el("div", { class: `load-ring ring-${w.tone}`, role: "img",
    "aria-label": `Protsessor yuklamasi taxminan ${load.cpu_pct}%` },
    el("strong", {}, `${Math.round(load.cpu_pct)}%`), el("small", {}, "CPU"));
  ring.style.setProperty("--p", String(Math.max(pct, 1.5)));
  $("#load-card").replaceChildren(
    el("div", { class: "load-main" },
      ring,
      el("div", { class: "load-text" },
        el("span", { class: "eyebrow" }, "Taxminiy yuklama"),
        el("h3", {}, w.label, " ", weightChip(load.level)),
        el("p", { class: "muted" }, LOAD_TEXT[load.level]))),
    el("dl", { class: "load-stats" },
      stat("Yoqilgan", `${load.enabled} / ${load.total}`),
      stat("Kameralar", String(load.cameras)),
      stat("Xotira", `~${load.ram_mb} MB`),
      stat("Bir kadr", `~${load.frame_ms} ms`),
      stat("Yadrolar", String(load.cores))),
  );
}

function stat(label, value) {
  return el("div", {}, el("dt", {}, label), el("dd", {}, value));
}

function renderPresets(presets) {
  $("#module-presets").replaceChildren(...presets.map((p) =>
    el("button", { type: "button", class: "preset", onclick: (e) => choosePreset(e.currentTarget, p) },
      el("span", { class: "preset-head" }, el("strong", {}, p.title), weightChip(p.load)),
      el("span", { class: "muted" }, p.hint))));
}

function renderModules(modules) {
  const core = el("article", { class: "module core" },
    el("div", { class: "module-icon", "aria-hidden": "true" }, "👁"),
    el("div", { class: "module-body" },
      el("div", { class: "module-head" }, el("h4", {}, "Asosiy tahlil"), el("span", { class: "chip" }, "Doim yoqiq")),
      el("p", {}, "Odamlarni aniqlash va zonada kim borligini hisoblash. Qolgan modullar shu natijadan foydalanadi.")),
  );
  $("#module-grid").replaceChildren(core, ...modules.map(moduleCard));
}

function moduleCard(m) {
  const id = `mod-${m.id}`;
  const input = el("input", { type: "checkbox", role: "switch", id, checked: m.enabled,
    onchange: (e) => toggleModule(e.currentTarget, m) });
  return el("article", { class: `module${m.enabled ? " on" : ""}` },
    el("div", { class: "module-icon", "aria-hidden": "true" }, m.icon),
    el("div", { class: "module-body" },
      el("div", { class: "module-head" }, el("h4", {}, el("label", { for: id }, m.title)), weightChip(m.weight)),
      el("p", {}, m.summary),
      m.note ? el("p", { class: "module-note" }, m.note) : null),
    el("span", { class: "switch" }, input, el("span", { class: "track", "aria-hidden": "true" })),
  );
}

function renderAll(data) {
  renderLoad(data.load);
  renderPresets(data.presets);
  renderModules(data.modules);
  if (data.restart_needed) $("#module-restart").hidden = false;
}

async function toggleModule(input, m) {
  input.disabled = true;
  try {
    const data = await api("/api/modules", { method: "PUT", body: { modules: { [m.id]: input.checked } } });
    renderAll(data);
    toast(`${m.title}: ${input.checked ? "yoqildi" : "o'chirildi"}`);
  } catch (err) {
    input.checked = !input.checked;
    toast(err.message, true);
  } finally {
    input.disabled = false;
  }
}

function choosePreset(button, preset) {
  busy(button, async () => {
    renderAll(await api(`/api/modules/preset/${preset.id}`, { method: "POST" }));
    toast(`«${preset.title}» to'plami qo'llandi`);
  });
}

loaders.modules = async () => {
  try { renderAll(await api("/api/modules")); } catch (err) { toast(err.message, true); }
};

$("#module-restart-btn").addEventListener("click", (e) => busy(e.currentTarget, async () => {
  await api("/api/service/restart", { method: "POST" });
  $("#module-restart").hidden = true;
  toast("Xizmat qayta ishga tushirildi");
}));

document.addEventListener("click", (e) => {
  const link = e.target.closest("[data-goto]");
  if (!link) return;
  e.preventDefault();
  openTab(link.dataset.goto);
});
