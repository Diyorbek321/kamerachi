"use strict";
// Sotuv demosi: "Umumiy" bo'limida ssenariy tugmalari. app.js dagi $, $$, el, api, toast dan foydalanadi.

async function initDemo() {
  let data;
  try { data = await api("/api/demo"); } catch { return; }
  if (!data.demo) return;
  $("#demo-banner").hidden = false;
  $(".card.service").hidden = true;
  $("#demo-card").hidden = false;
  $("#demo-hint").textContent = data.telegram
    ? "Tugmani bosing — xabar Telegram'ga (mijoz telefoniga) keladi va shu yerda ham ko'rinadi."
    : "Telegram ulanmagan: xabar faqat shu yerda ko'rinadi. Telefonga yuborish uchun Sozlamalar → Telegram (bot token, chat id).";
  $("#demo-buttons").replaceChildren(...data.scenarios.map((s) =>
    el("button", { type: "button", "data-scenario": s.id, onclick: (e) => runScenario(s.id, e.currentTarget) }, s.title)));
}

$("#demo-reset").addEventListener("click", (e) => busy(e.currentTarget, async () => {
  await api("/api/demo-reset", { method: "POST" });
  $("#demo-result").hidden = true;
  toast("Demo asl holiga qaytarildi");
  loaders.overview();
}));

function showResult(r) {
  $("#demo-result").hidden = false;
  const status = $("#demo-status");
  status.textContent = r.sent ? "✅ Telegram'ga yuborildi" : (r.error || "Telegram ulanmagan — namuna shu yerda");
  status.className = `demo-status ${r.sent ? "ok" : r.error ? "bad" : ""}`;
  const img = $("#demo-image");
  img.hidden = !r.image;
  img.src = r.image || "";
  $("#demo-text").textContent = r.text;
}

async function runScenario(id, button) {
  const buttons = $$("#demo-buttons button");
  buttons.forEach((b) => { b.disabled = true; });
  const old = button.textContent;
  button.textContent = `⏳ ${old}`;
  try {
    showResult(await api(`/api/demo/${id}`, { method: "POST" }));
  } catch (err) {
    toast(err.message, true);
  } finally {
    button.textContent = old;
    buttons.forEach((b) => { b.disabled = false; });
  }
}

// Login'dan keyin, "Umumiy" birinchi yuklanganda bir marta tekshiriladi.
let demoChecked = false;
const overviewLoader = loaders.overview;
loaders.overview = async (quiet = false) => {
  await overviewLoader(quiet);
  if (!demoChecked) {
    demoChecked = true;
    await initDemo();
  }
};
