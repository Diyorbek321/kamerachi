"use strict";
// O'rnatish ustasi: "Umumiy" bo'limida qadamlar ro'yxati. app.js dagi $, el, api, openTab, loaders dan foydalanadi.

function renderSetup(data) {
  const card = $("#setup-card");
  card.hidden = data.complete;
  if (data.complete) return;
  $("#setup-count").textContent = `${data.done} / ${data.total}`;
  $("#setup-fill").style.width = `${Math.round((100 * data.done) / Math.max(data.total, 1))}%`;
  const next = data.steps.find((s) => !s.done && !s.optional);
  $("#setup-steps").replaceChildren(...data.steps.map((s, i) => {
    const state = s.done ? "done" : s === next ? "next" : "";
    return el("li", { class: state },
      el("span", { class: "mark", "aria-label": s.done ? "bajarilgan" : "bajarilmagan" }, s.done ? "✓" : String(i + 1)),
      el("div", { class: "body" },
        el("strong", {}, s.title + (s.optional ? " (ixtiyoriy)" : "")),
        el("small", {}, s.hint)),
      s.done || s.tab === "overview" ? null
        : el("button", { type: "button", class: s === next ? "primary" : "", onclick: () => openTab(s.tab) }, "Ochish"));
  }));
}

async function loadSetup() {
  if (!$("#demo-banner").hidden) return; // demoda usta kerak emas
  try { renderSetup(await api("/api/setup")); } catch { /* usta ixtiyoriy — xato panelni to'xtatmasin */ }
}

const overviewWithDemo = loaders.overview;
loaders.overview = async (quiet = false) => {
  await overviewWithDemo(quiet);
  if (!quiet) await loadSetup();
};
