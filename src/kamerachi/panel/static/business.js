"use strict";
// Soha (biznes turi): tanlash, rejimga qarab bo'limlar, ish vaqti va bir kamerada bir nechta zona.
// app.js dagi umumiy yordamchilardan foydalanadi: $, $$, el, api, toast, busy, zone, loaders, openTab, loadZoneImage.

let business = "education";
let sectorCatalog = [];

const KIND_TEXT = { post: "Joyida odam bo'lsin", queue: "Navbat", traffic: "Gavjumlik (hisobot)", door: "Kirish eshigi (kirdi/chiqdi)" };
const INWARD_TEXT = { down: "⬇ Ichkariga — kadr pastiga", up: "⬆ Ichkariga — kadr tepasiga", right: "➡ Ichkariga — o'ngga", left: "⬅ Ichkariga — chapga" };
const WEEKDAY_SHORT = ["Du", "Se", "Ch", "Pa", "Ju", "Sh", "Ya"];

function isEducation() { return business === "education"; }
function camerasPath() { return isEducation() ? "/api/rooms" : "/api/shop/cameras"; }
function currentSector() { return sectorCatalog.find((s) => s.id === business) || sectorCatalog[0]; }

async function loadBusiness() {
  try {
    const data = await api("/api/business");
    business = data.business;
    sectorCatalog = data.catalog;
  } catch (err) { toast(err.message, true); }
  applyMode();
}

function applyMode() {
  const edu = isEducation();
  $('[data-tab="teachers"]').textContent = edu ? "O'qituvchilar" : "Xodimlar";
  $("#people-title").textContent = edu ? "O'qituvchilar" : "Xodimlar";
  $("#people-hint").textContent = edu
    ? "Yuz tanish uchun har bir o'qituvchining 3–10 ta toza, yuzi to'g'ri ko'rinadigan fotosini yuklang. Ism dars jadvalidagi bilan aynan bir xil bo'lsin. Rasm saqlanmaydi — faqat raqamli iz. O'qituvchining yozma roziligini oling."
    : "Kameralar → Zonalar da \"Yuzidan tanish\" belgilangan zonada xodim ismi bilan tanilib, xabar va hisobotda ismi chiqadi. Har xodimning 3–10 ta toza fotosini yuklang. Rasm saqlanmaydi — faqat raqamli iz. Har xodimdan yozma rozilik oling (mehnat shartnomasiga ilova).";
  $('[data-tab="schedule"]').textContent = edu ? "Jadval" : "Ish vaqti";
  $('[data-tab="reports"]').hidden = edu;
  $('[data-tab="edu"]').hidden = !edu;
  if (!edu && current === "edu") openTab("overview");
  $("#hours-form").hidden = edu;
  $("#edu-schedule").hidden = !edu;
  const sector = currentSector();
  $("#brand-sector").textContent = sector ? `${sector.icon} ${sector.title}` : "";
  renderPickers();
}

function renderPickers() {
  $$("[data-sector-picker]").forEach((box) => {
    box.replaceChildren(...sectorCatalog.map((s) => el("button", {
      type: "button",
      class: s.id === business ? "active" : "",
      "aria-pressed": s.id === business ? "true" : "false",
      onclick: (e) => chooseSector(s, e.currentTarget),
    }, el("span", { class: "icon" }, s.icon), s.title)));
  });
}

async function chooseSector(sector, button) {
  if (sector.id === business) return;
  const leavingEdu = isEducation() && sector.id !== "education";
  if (leavingEdu && !confirm(`"${sector.title}" rejimiga o'tasizmi? O'quv markaz xonalari o'chmaydi, qaytib kelish mumkin.`)) return;
  await busy(button, async () => {
    const data = await api("/api/business", { method: "PUT", body: { business: sector.id } });
    business = data.business;
    applyMode();
    roomsCache = await api(camerasPath()).catch(() => []);
    toast(data.restart_needed ? `${sector.title} tanlandi. Xizmatni qayta ishga tushiring.` : `${sector.title} tanlandi`);
    if (current === "overview") loaders.overview(true); else loaders[current]?.();
  });
}

// ---------- Ish vaqti ----------
const hoursForm = $("#hours-form");

async function loadHours() {
  let data;
  try { data = await api("/api/business"); } catch (err) { toast(err.message, true); return; }
  const shop = data.shop || {};
  const f = hoursForm;
  f.name.value = shop.name || "";
  f.open_at.value = shop.open_at || "09:00";
  f.close_at.value = shop.close_at || "21:00";
  f.queue_alert_after_min.value = shop.queue_alert_after_min || 2;
  f.alert_cooldown_min.value = shop.alert_cooldown_min || 15;
  f.alert_photos.checked = shop.alert_photos !== false;
  f.after_hours_alert.checked = shop.after_hours_alert !== false;
  f.alert_clips.checked = shop.alert_clips !== false;
  f.after_hours_grace_min.value = shop.after_hours_grace_min ?? 30;
  const closed = new Set(shop.closed_weekdays || []);
  const days = f.querySelector(".days");
  days.replaceChildren(el("legend", {}, "Dam olish kunlari"), ...WEEKDAY_SHORT.map((label, i) => el("label", { class: "check" },
    el("input", { type: "checkbox", name: "day", value: i + 1, checked: closed.has(i + 1) }), label)));
}

hoursForm.addEventListener("submit", (e) => {
  e.preventDefault();
  const f = hoursForm;
  busy(f.querySelector("[type=submit]"), async () => {
    await api("/api/business/hours", { method: "PUT", body: {
      name: f.name.value.trim(), open_at: f.open_at.value, close_at: f.close_at.value,
      closed_weekdays: Array.from(f.querySelectorAll("[name=day]:checked")).map((n) => Number(n.value)),
      queue_alert_after_min: Number(f.queue_alert_after_min.value || 2),
      alert_cooldown_min: Number(f.alert_cooldown_min.value || 15),
      alert_photos: f.alert_photos.checked,
      after_hours_alert: f.after_hours_alert.checked,
      alert_clips: f.alert_clips.checked,
      after_hours_grace_min: Number(f.after_hours_grace_min.value || 0),
    } });
    toast("Ish vaqti saqlandi. Xizmatni qayta ishga tushiring.");
  });
});

// ---------- Bir kamerada bir nechta zona ----------
let zoneCamera = null;
let zoneItems = [];
let activeZone = -1;

function syncActive() {
  if (activeZone >= 0 && zoneItems[activeZone]) zoneItems[activeZone].polygon = zone.points.map((p) => [...p]);
}

function syncArrow() {
  const z = zoneItems[activeZone];
  zone.arrow = z && z.kind === "door" ? z.inward || "down" : null;
  zone.draw();
}

function selectZone(index) {
  syncActive();
  activeZone = index;
  const picked = zoneItems[index];
  zone.arrow = picked && picked.kind === "door" ? picked.inward || "down" : null;
  zone.points = index >= 0 ? zoneItems[index].polygon.map((p) => [...p]) : [];
  zone.others = zoneItems.filter((_, i) => i !== index).map((z) => ({ points: z.polygon, label: z.name }));
  zone.draw();
  renderZoneList();
}

function zoneParam(z) {
  if (z.kind === "post") {
    return el("label", {}, "Necha daqiqa bo'sh qolsa xabar",
      el("input", { type: "number", min: 1, max: 240, value: z.max_empty_min || 5,
        oninput: (e) => { z.max_empty_min = Number(e.target.value); } }));
  }
  if (z.kind === "queue") {
    return el("label", {}, "Necha kishi bo'lsa uzun navbat",
      el("input", { type: "number", min: 1, max: 100, value: z.max_people || 4,
        oninput: (e) => { z.max_people = Number(e.target.value); } }));
  }
  if (z.kind === "door") {
    const select = el("select", { "aria-label": "Ichkariga yo'nalish",
      onchange: (e) => { z.inward = e.target.value; syncArrow(); } },
      Object.entries(INWARD_TEXT).map(([v, t]) => el("option", { value: v }, t)));
    select.value = z.inward || "down";
    return el("label", {}, "Qaysi tomonga yurish — kirish (qizil strelka)", select,
      el("p", { class: "muted small" }, "Zonani eshik ustiga, eshikdan biroz kengroq chizing. Qizil uzuq chiziqdan o'tgan odam sanaladi."));
  }
  return el("p", { class: "muted small" }, "Faqat hisobot: qaysi soatda gavjum.");
}

function renderZoneList() {
  $("#zone-list").replaceChildren(...zoneItems.map((z, i) => {
    const kind = el("select", { onchange: (e) => { z.kind = e.target.value; renderZoneList(); if (i === activeZone) syncArrow(); } },
      Object.entries(KIND_TEXT).map(([v, t]) => el("option", { value: v }, t)));
    kind.value = z.kind;
    const anchor = el("select", { title: "Odamning qaysi nuqtasi hisoblanadi",
      onchange: (e) => { z.anchor = e.target.value; } },
      el("option", { value: "bottom" }, "Oyoq (old/yon kamera)"),
      el("option", { value: "center" }, "Gavda (tepadan / prilavka ortida)"));
    anchor.value = z.anchor || "bottom";
    return el("div", { class: `zone-item${i === activeZone ? " active" : ""}` },
      el("div", { class: "row" },
        el("input", { value: z.name, maxlength: 64, "aria-label": "Zona nomi",
          oninput: (e) => { z.name = e.target.value; } }),
        el("button", { type: "button", onclick: () => selectZone(i) }, i === activeZone ? "Chizilmoqda" : "Chizish"),
        el("button", { type: "button", class: "danger", title: "O'chirish", onclick: () => removeZone(i) }, "✕")),
      kind, zoneParam(z), anchor,
      el("label", { class: "check", title: "Kamera yuzga yaqin bo'lishi kerak (yuz kamida ~40 px)" },
        el("input", { type: "checkbox", checked: Boolean(z.identify), onchange: (e) => { z.identify = e.target.checked; } }),
        "Yuzidan tanish (xodim)"));
  }));
}

function removeZone(index) {
  if (zoneItems.length <= 1) { toast("Kamerada kamida bitta zona bo'lishi kerak", true); return; }
  syncActive();
  zoneItems.splice(index, 1);
  activeZone = -1;
  selectZone(Math.min(index, zoneItems.length - 1));
}

function addTemplate(t) {
  syncActive();
  zoneItems.push({ name: t.name, kind: t.kind, anchor: t.anchor, max_empty_min: t.max_empty_min,
    max_people: t.max_people, polygon: [[0.3, 0.3], [0.7, 0.3], [0.7, 0.7], [0.3, 0.7]] });
  activeZone = -1;
  selectZone(zoneItems.length - 1);
}

async function openZones(camera) {
  zoneCamera = camera;
  zoneItems = (camera.zones || []).map((z) => ({ ...z, polygon: z.polygon.map((p) => [...p]) }));
  activeZone = -1;
  $("#zone-room").textContent = camera.name;
  $("#zone-error").textContent = "";
  $("#zone-side").hidden = false;
  $("#zone-title").textContent = "Zonalar";
  $("#zone-hint").textContent = "O'ngdagi ro'yxatdan zonani tanlab \"Chizish\" ni bosing, so'ng rasm ustida chegarasini belgilang. Ko'k — boshqa zonalar. Nuqtani sudrab surish mumkin, o'ng tugma — o'chirish.";
  $$("[data-edu]").forEach((n) => { n.hidden = true; });
  const sector = currentSector();
  $("#zone-templates").replaceChildren(...(sector?.templates || []).map((t) =>
    el("button", { type: "button", title: t.hint, onclick: () => addTemplate(t) }, `+ ${t.name}`)));
  selectZone(zoneItems.length ? 0 : -1);
  if (!$("#zone-dialog").open) $("#zone-dialog").showModal();
  // zoneRoom — app.js dagi "Yangi surat" tugmasi uchun
  zoneRoom = camera;
  await loadZoneImage(camera.id, false);
}

async function saveZones() {
  syncActive();
  const bad = zoneItems.find((z) => z.polygon.length < 3 || !z.name.trim());
  if (bad) { $("#zone-error").textContent = `"${bad.name || "nomsiz"}" zonasi: nom va kamida 3 nuqta kerak`; return; }
  await api(`/api/shop/cameras/${encodeURIComponent(zoneCamera.id)}/zones`, { method: "PUT", body: {
    zones: zoneItems.map((z) => ({ id: z.id || null, name: z.name.trim(), kind: z.kind, polygon: z.polygon,
      anchor: z.anchor || "bottom", max_empty_min: z.kind === "post" ? z.max_empty_min || 5 : null,
      max_people: z.kind === "queue" ? z.max_people || 4 : null, identify: Boolean(z.identify),
      inward: z.inward || "down", serves: z.kind === "post" ? z.serves || [] : [] })),
  } });
  $("#zone-dialog").close();
  toast("Zonalar saqlandi. Xizmatni qayta ishga tushiring.");
  loaders.cameras();
}
