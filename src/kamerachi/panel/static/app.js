"use strict";
// Kamerachi boshqaruv paneli. Ma'lumot faqat textContent orqali qo'yiladi (XSS'dan himoya).

const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => Array.from(document.querySelectorAll(sel));

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (value === null || value === undefined || value === false) continue;
    if (key === "class") node.className = value;
    else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else node.setAttribute(key, value === true ? "" : value);
  }
  for (const child of children.flat()) {
    if (child === null || child === undefined || child === false) continue;
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return node;
}

class ApiError extends Error {
  constructor(message, status) { super(message); this.status = status; }
}

async function api(path, { method = "GET", body } = {}) {
  const options = { method, headers: { "X-Kamerachi": "1" }, credentials: "same-origin" };
  if (body !== undefined) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }
  let response;
  try {
    response = await fetch(path, options);
  } catch {
    throw new ApiError("Panel bilan aloqa yo'q (dastur yopilganmi?)", 0);
  }
  const payload = await response.json().catch(() => ({}));
  if (response.status === 401 && !path.startsWith("/api/auth/")) {
    showAuth(true);
    throw new ApiError("Qaytadan kiring", 401);
  }
  if (!response.ok || payload.success === false) {
    throw new ApiError(payload.error || `Xato (${response.status})`, response.status);
  }
  return payload.data;
}

let toastTimer;
function toast(text, bad = false) {
  const node = $("#toast");
  node.textContent = text;
  node.className = bad ? "toast bad" : "toast";
  node.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { node.hidden = true; }, bad ? 7000 : 3500);
}

async function busy(button, work) {
  if (button) { button.disabled = true; button.classList.add("spin"); }
  try { return await work(); }
  catch (err) { toast(err.message, true); return undefined; }
  finally { if (button) { button.disabled = false; button.classList.remove("spin"); } }
}

// ---------- Kirish ----------
let setupMode = false;

function showAuth(passwordSet) {
  setupMode = !passwordSet;
  $("#app").hidden = true;
  $("#auth").hidden = false;
  $("#auth-hint").textContent = setupMode
    ? "Birinchi kirish: panel uchun parol o'ylab toping (kamida 8 belgi). Uni yozib qo'ying."
    : "Boshqaruv paneliga kirish";
  $("#auth-repeat-row").hidden = !setupMode;
  $("#auth-submit").textContent = setupMode ? "Parolni o'rnatish" : "Kirish";
  $("#auth-password").autocomplete = setupMode ? "new-password" : "current-password";
  $("#auth-password").focus();
}

$("#auth-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const password = $("#auth-password").value;
  $("#auth-error").textContent = "";
  if (setupMode && password !== $("#auth-repeat").value) {
    $("#auth-error").textContent = "Parollar bir xil emas";
    return;
  }
  try {
    await api(setupMode ? "/api/auth/setup" : "/api/auth/login", { method: "POST", body: { password } });
    $("#auth-password").value = ""; $("#auth-repeat").value = "";
    startApp();
  } catch (err) {
    $("#auth-error").textContent = err.message;
  }
});

$("#logout").addEventListener("click", async () => {
  await api("/api/auth/logout", { method: "POST" }).catch(() => {});
  showAuth(true);
});

// ---------- Bo'limlar ----------
const loaders = {};
let current = "overview";
let overviewTimer;

function openTab(name) {
  current = name;
  $$("#tabs button").forEach((b) => {
    b.classList.toggle("active", b.dataset.tab === name);
    if (b.dataset.tab === name) b.setAttribute("aria-current", "page"); else b.removeAttribute("aria-current");
  });
  window.scrollTo(0, 0);
  $$(".tab").forEach((t) => { t.hidden = t.id !== `tab-${name}`; });
  clearInterval(overviewTimer);
  if (name === "overview") overviewTimer = setInterval(() => loaders.overview(true), 5000);
  loaders[name]?.();
}
$$("#tabs button").forEach((b) => b.addEventListener("click", () => openTab(b.dataset.tab)));

document.addEventListener("click", (e) => {
  const closer = e.target.closest("[data-close-dialog]");
  if (closer) closer.closest("dialog").close();
  const hide = e.target.closest("[data-close]");
  if (hide) $(`#${hide.dataset.close}`).hidden = true;
});

// ---------- Umumiy ----------
const SERVICE_TEXT = { running: "● Ishlayapti", stopped: "● To'xtagan", unknown: "● Noma'lum" };
const POSTURE = { standing: "tik turibdi", sitting: "o'tiribdi" };

loaders.overview = async (quiet = false) => {
  let data;
  try { data = await api("/api/overview"); }
  catch (err) { if (!quiet) toast(err.message, true); return; }
  const state = $("#service-state");
  state.textContent = SERVICE_TEXT[data.service] || data.service;
  state.className = `state ${data.service}`;
  const box = $("#config-error");
  box.hidden = !data.config_error;
  box.textContent = data.config_error ? `Sozlamada xato:\n${data.config_error}` : "";
  $("#warnings").replaceChildren(...(data.warnings || []).map((w) => el("li", {}, w)));
  $("#welcome").hidden = data.rooms.length > 0 || Boolean(data.config_error);

  const host = location.hostname;
  const links = [];
  if (data.dashboard_port) links.push(el("a", { href: `http://${host}:${data.dashboard_port}/dashboard`, target: "_blank", rel: "noopener" }, "📊 Hisobot sahifasi (dashboard)"));
  if (data.live_port) links.push(el("a", { href: `http://127.0.0.1:${data.live_port}/${data.live_token ? `?token=${encodeURIComponent(data.live_token)}` : ""}`, target: "_blank", rel: "noopener" }, "🎥 Jonli monitor (shu kompyuterda)"));
  $("#links").replaceChildren(...links);

  $("#live-note").textContent = !isEducation()
    ? "Bu sohada jonli holat hozircha yo'q — ogohlantirishlar Telegram'ga keladi."
    : data.service !== "running"
    ? "Xizmat o'chiq — kameralar holati ko'rinmaydi. \"Yoqish\" ni bosing."
    : (data.live_available ? "Har 5 soniyada yangilanadi." : "Jonli holat hali tayyor emas (xizmat ishga tushyapti yoki jonli monitor o'chiq).");
  $("#room-status").replaceChildren(...data.rooms.map((r) => {
    const online = r.online === true ? el("span", { class: "badge ok" }, "onlayn")
      : r.online === false ? el("span", { class: "badge bad" }, "oflayn") : el("span", { class: "badge warn" }, "—");
    const teacher = r.teacher ? `✅ ${r.teacher}` : (r.in_zone ? "❓ zonada notanish odam" : (r.online ? "zonada hech kim yo'q" : ""));
    return el("div", { class: "card room-card" },
      el("h3", {}, r.name, " ", online),
      el("div", { class: "meta" }, r.id),
      r.zones && r.zones.length ? el("div", { class: "chips" }, r.zones.map((z) => el("span", {}, z))) : null,
      teacher ? el("div", {}, teacher) : null,
      r.posture ? el("div", { class: "muted" }, POSTURE[r.posture] || r.posture) : null,
      r.persons !== null && r.persons !== undefined ? el("div", { class: "muted" }, `Odamlar: ${r.persons}`) : null);
  }));
};

$$("[data-service]").forEach((b) => b.addEventListener("click", () => busy(b, async () => {
  const action = b.dataset.service;
  if (action === "stop" && !confirm("Kuzatuvni to'xtatasizmi? Shu vaqt hisobotga kirmaydi.")) return;
  await api(`/api/service/${action}`, { method: "POST" });
  toast(action === "stop" ? "To'xtatildi" : "Ishga tushirildi");
  setTimeout(() => loaders.overview(true), 2500);
  await loaders.overview(true);
})));

// ---------- Kameralar ----------
let roomsCache = [];

function roomAddress(r) {
  if (r.kind === "custom") return "qo'lda kiritilgan manzil";
  return `${r.kind === "snapshot" ? "surat" : "video"} · ${r.user}@${r.host}:${r.port} · kanal ${r.stream_id}`;
}

loaders.cameras = async () => {
  try { roomsCache = await api(camerasPath()); } catch (err) { toast(err.message, true); return; }
  if (!roomsCache.length) {
    $("#rooms").replaceChildren(el("div", { class: "card muted" },
      "Hali kamera yo'q. \"Tarmoqdan qidirish\" — kameralarni o'zi topadi, yoki \"+ Kamera qo'shish\" — IP manzil bilan qo'lda."));
    return;
  }
  $("#rooms").replaceChildren(...roomsCache.map((r) => {
    const img = el("img", { alt: r.name, loading: "lazy" });
    const card = el("div", { class: "card room-card" },
      img,
      el("h3", {}, r.name),
      el("div", { class: "meta" }, `${r.id} · ${roomAddress(r)}`),
      r.zones ? el("div", { class: "chips" }, r.zones.map((z) => el("span", {}, z.identify ? `👤 ${z.name}` : z.name))) : null,
      r.password_set === false ? el("p", { class: "error" }, "Parol saqlanmagan — tahrirlab kiriting") : null,
      el("div", { class: "actions" },
        el("button", { onclick: (e) => busy(e.currentTarget, () => loadSnapshot(r.id, img, true)) }, "Surat"),
        el("button", { onclick: () => (isEducation() ? openZone(r) : openZones(r)) }, isEducation() ? "Zona" : "Zonalar"),
        el("button", { onclick: () => openRoom(r) }, "Tahrirlash"),
        el("button", { class: "danger", onclick: (e) => deleteRoom(r, e.currentTarget) }, "O'chirish")));
    loadSnapshot(r.id, img, false).catch(() => { img.alt = "surat olinmadi"; });
    return card;
  }));
};

async function snapshotUrl(roomId, fresh) {
  const response = await fetch(`/api/rooms/${encodeURIComponent(roomId)}/snapshot${fresh ? "?fresh=1" : ""}`, { credentials: "same-origin" });
  if (!response.ok) {
    const payload = await response.json().catch(() => ({}));
    throw new ApiError(payload.error || "Surat olinmadi", response.status);
  }
  return URL.createObjectURL(await response.blob());
}

async function loadSnapshot(roomId, img, fresh) {
  const url = await snapshotUrl(roomId, fresh);
  if (img.src.startsWith("blob:")) URL.revokeObjectURL(img.src);
  img.src = url;
}

async function deleteRoom(r, button) {
  if (!confirm(`"${r.name}" kamerasini o'chirasizmi?`)) return;
  await busy(button, async () => {
    await api(`${camerasPath()}/${encodeURIComponent(r.id)}`, { method: "DELETE" });
    toast("O'chirildi. Kuchga kirishi uchun xizmatni qayta ishga tushiring.");
    loaders.cameras();
  });
}

// Kamera formasi
let editingId = null;
const roomForm = $("#room-form");

function syncKind() {
  const custom = roomForm.kind.value === "custom";
  $$("#room-form [data-kind=std]").forEach((n) => { n.hidden = custom; });
  $$("#room-form [data-kind=custom]").forEach((n) => { n.hidden = !custom; });
  if (!custom && roomForm.kind.value === "snapshot" && roomForm.port.value === "554") roomForm.port.value = "80";
  if (!custom && roomForm.kind.value === "rtsp" && roomForm.port.value === "80") roomForm.port.value = "554";
}
roomForm.kind.addEventListener("change", syncKind);

function openRoom(r = null) {
  editingId = r ? r.id : null;
  roomForm.reset();
  $("#room-title").textContent = r ? `Tahrirlash: ${r.name}` : "Kamera qo'shish";
  $("#room-error").textContent = "";
  $("#room-preview").replaceChildren();
  if (r) {
    for (const key of ["id", "name", "kind", "host", "user", "port", "stream_id", "raw"]) {
      if (roomForm[key] && r[key] !== undefined && r[key] !== null) roomForm[key].value = r[key];
    }
  }
  $("#room-password-hint").textContent = r && r.password_set
    ? "Parol saqlangan. O'zgartirmasangiz bo'sh qoldiring."
    : "Kamera (yoki NVR) paroli. U .env faylida saqlanadi, config.yaml'ga yozilmaydi.";
  syncKind();
  $("#room-dialog").showModal();
}
$("#open-add").addEventListener("click", () => openRoom());

function roomBody() {
  const f = roomForm;
  return {
    id: f.id.value.trim(), name: f.name.value.trim(), kind: f.kind.value, host: f.host.value.trim(),
    user: f.user.value.trim(), port: Number(f.port.value || 554), stream_id: Number(f.stream_id.value || 101),
    password: f.password.value, raw: f.raw.value.trim(),
  };
}

$("#room-test").addEventListener("click", (e) => busy(e.currentTarget, async () => {
  $("#room-error").textContent = "";
  try {
    const data = await api("/api/camera/test", { method: "POST", body: { ...roomBody(), room_id: editingId } });
    $("#room-preview").replaceChildren(
      el("p", { class: data.face_ready ? "" : "muted" },
        `✅ Kamera ishlayapti: ${data.width}×${data.height}`,
        data.face_ready ? "" : " — o'lcham kichik, yuz tanish qiyin bo'lishi mumkin (asosiy oqim 101 ni tanlang)"),
      el("img", { src: data.image, alt: "kamera surati" }));
  } catch (err) { $("#room-error").textContent = err.message; }
}));

roomForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  $("#room-error").textContent = "";
  try {
    const path = editingId ? `${camerasPath()}/${encodeURIComponent(editingId)}` : camerasPath();
    await api(path, { method: editingId ? "PUT" : "POST", body: roomBody() });
    $("#room-dialog").close();
    toast("Saqlandi. Kuchga kirishi uchun xizmatni qayta ishga tushiring.");
    loaders.cameras();
  } catch (err) { $("#room-error").textContent = err.message; }
});

// Zona
const zone = new window.ZoneEditor($("#zone-canvas"));
let zoneRoom = null;

async function openZone(r, fresh = false) {
  zoneRoom = r;
  $("#zone-room").textContent = r.name;
  $("#zone-error").textContent = "";
  zone.others = [];
  $("#zone-side").hidden = true;
  $("#zone-title").textContent = "O'qituvchi zonasi";
  $("#zone-hint").textContent = "Rasm ustiga bosib doska oldidagi joyni belgilang (kamida 3 nuqta). Nuqtani sudrab surish mumkin, o'ng tugma — o'chirish.";
  $$("[data-edu]").forEach((n) => { n.hidden = false; });
  zone.setPoints(r.teacher_zone || []);
  if (!$("#zone-dialog").open) $("#zone-dialog").showModal();
  await loadZoneImage(r.id, fresh);
}

async function loadZoneImage(cameraId, fresh) {
  try {
    const img = new Image();
    img.onload = () => zone.setImage(img);
    img.src = await snapshotUrl(cameraId, fresh);
  } catch (err) { $("#zone-error").textContent = err.message; }
}
$("#zone-refresh").addEventListener("click", (e) => busy(e.currentTarget, () => loadZoneImage(zoneRoom.id, true)));
$("#zone-clear").addEventListener("click", () => zone.setPoints([]));
$("#zone-front").addEventListener("click", () => zone.setPoints([[0.05, 0.05], [0.95, 0.05], [0.95, 0.4], [0.05, 0.4]]));
$("#zone-save").addEventListener("click", (e) => busy(e.currentTarget, async () => {
  if (!isEducation()) { await saveZones(); return; } // business.js
  if (zone.points.length < 3) { $("#zone-error").textContent = "Kamida 3 nuqta belgilang"; return; }
  await api(`/api/rooms/${encodeURIComponent(zoneRoom.id)}/zone`, { method: "PUT", body: { zone: zone.points } });
  $("#zone-dialog").close();
  toast("Zona saqlandi. Xizmatni qayta ishga tushiring.");
  loaders.cameras();
}));

// Qidiruv
const scanForm = $("#scan-form");
let scanTimer;
let scanIndex = -1;

function syncScanMode() {
  const nvr = scanForm.mode.value === "nvr";
  $$("#scan-form [data-mode=ip]").forEach((n) => { n.hidden = nvr; });
  $$("#scan-form [data-mode=nvr]").forEach((n) => { n.hidden = !nvr; });
}
scanForm.mode.addEventListener("change", syncScanMode);
// Kompyuterning tarmoqlari (LAN kabel / Wi-Fi): bosilsa qidiruv oralig'i to'ldiriladi.
const NET_KIND = { lan: "🔌 LAN (kabel)", wifi: "📶 Wi-Fi", other: "🌐 Tarmoq" };

function useNetwork(net) {
  scanForm.mode.value = "ip";
  scanForm.ip_from.value = net.ip_from; scanForm.ip_to.value = net.ip_to;
  $$("#net-list button").forEach((b) => b.classList.toggle("active", b.dataset.ip === net.ip));
  syncScanMode();
}

async function loadNetworks() {
  const box = $("#net-list");
  let nets = [];
  try { nets = await api("/api/networks"); } catch (err) { box.replaceChildren(el("p", { class: "error" }, err.message)); return; }
  if (!nets.length) {
    box.replaceChildren(el("p", { class: "error" }, "Kompyuter hech qanday lokal tarmoqqa ulanmagan — LAN kabel yoki Wi-Fi ni ulang."));
    return;
  }
  const hint = el("p", { class: "muted" }, nets.length > 1
    ? "Kompyuter bir nechta tarmoqqa ulangan. Kameralar qaysi tarmoqda bo'lsa, o'shani tanlang:"
    : "Kompyuter shu tarmoqqa ulangan (bosilsa qidiruv oralig'i to'ldiriladi):");
  const buttons = nets.map((n) => el("button", { type: "button", "data-ip": n.ip, onclick: () => useNetwork(n),
    title: `${n.name} · ${n.network}` }, `${NET_KIND[n.kind] || n.kind} · ${n.ip}`));
  const warn = nets.some((n) => n.conflict)
    ? el("p", { class: "error" }, "LAN va Wi-Fi bir xil tarmoqda (bir xil IP oraliq) — kameraga ulanish beqaror bo'lishi mumkin. Bittasini o'chiring yoki kameralarni alohida tarmoqqa qo'ying.")
    : null;
  box.replaceChildren(hint, el("div", { class: "nets-row" }, ...buttons), ...(warn ? [warn] : []));
  if (!scanForm.ip_from.value) useNetwork(nets[0]);
}

$("#open-scan").addEventListener("click", () => {
  $("#scan-box").hidden = false;
  loadNetworks();
  syncScanMode();
  pollScan();
});

scanForm.addEventListener("submit", (e) => {
  e.preventDefault();
  const f = scanForm;
  busy(f.querySelector("[type=submit]"), async () => {
    await api("/api/scan", { method: "POST", body: {
      mode: f.mode.value, ip_from: f.ip_from.value.trim(), ip_to: f.ip_to.value.trim(), host: f.host.value.trim(),
      channels: f.channels.value.trim() || "1-16", user: f.user.value.trim() || "admin", password: f.password.value,
    } });
    pollScan();
  });
});

async function pollScan() {
  clearTimeout(scanTimer);
  let data;
  try { data = await api("/api/scan"); } catch (err) { toast(err.message, true); return; }
  $("#scan-state").textContent = data.state === "idle" ? "" : data.message;
  $("#scan-state").className = data.state === "running" ? "muted spin" : (data.state === "error" ? "error" : "muted");
  const known = new Set(roomsCache.map((r) => `${r.host}/${r.stream_id}`));
  $("#scan-results").replaceChildren(...data.found.map((c) => el("div", { class: "card room-card" },
    el("img", { src: `/api/scan/${c.index}.jpg`, alt: c.host }),
    el("h3", {}, c.host || "kamera"),
    el("div", { class: "meta" }, `${c.width}×${c.height} · kanal ${c.stream_id}`, c.width < 2560 ? " · yuz tanish uchun kichik" : ""),
    known.has(`${c.host}/${c.stream_id}`) ? el("span", { class: "badge ok" }, "qo'shilgan")
      : el("button", { class: "primary", onclick: () => openScanAdd(c) }, "Xona sifatida qo'shish"))));
  if (data.state === "running") scanTimer = setTimeout(pollScan, 1500);
}

function openScanAdd(c) {
  scanIndex = c.index;
  const f = $("#scan-add-form");
  f.reset();
  $("#scan-add-host").textContent = c.host;
  $("#scan-add-error").textContent = "";
  const n = roomsCache.length + 1;
  f.id.value = `room-${String(n).padStart(2, "0")}`;
  f.name.value = `${n}-xona`;
  $("#scan-add-dialog").showModal();
}

$("#scan-add-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const f = e.currentTarget;
  try {
    await api(`/api/scan/${scanIndex}/add`, { method: "POST", body: { id: f.id.value.trim(), name: f.name.value.trim(), snapshot: f.snapshot.checked } });
    $("#scan-add-dialog").close();
    toast("Qo'shildi. Endi \"Zona\" tugmasi bilan doska oldini belgilang.");
    await loaders.cameras();
    pollScan();
  } catch (err) { $("#scan-add-error").textContent = err.message; }
});

// ---------- O'qituvchilar ----------
loaders.teachers = async () => {
  let rows;
  try { rows = await api("/api/teachers"); } catch (err) { toast(err.message, true); return; }
  $("#teachers").replaceChildren(...(rows.length ? rows.map((t) => el("tr", {},
    el("td", {}, t.name), el("td", {}, t.samples),
    el("td", {}, el("button", { class: "danger", onclick: (e) => busy(e.currentTarget, async () => {
      if (!confirm(`${t.name} yuz ma'lumotini o'chirasizmi?`)) return;
      await api(`/api/teachers/${encodeURIComponent(t.name)}`, { method: "DELETE" });
      loaders.teachers();
    }) }, "O'chirish")))) : [el("tr", {}, el("td", { colspan: 3, class: "muted" }, "Hali hech kim qo'shilmagan"))]));
};

function readFile(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = () => reject(new Error(`${file.name}: o'qib bo'lmadi`));
    reader.readAsDataURL(file);
  });
}

$("#enroll-form").addEventListener("submit", (e) => {
  e.preventDefault();
  const f = e.currentTarget;
  const files = Array.from(f.photos.files);
  if (files.length > 10) { toast("Ko'pi bilan 10 ta foto", true); return; }
  if (files.some((x) => x.size > 4_000_000)) { toast("Har bir foto 4 MB dan oshmasin", true); return; }
  busy(f.querySelector("[type=submit]"), async () => {
    const photos = await Promise.all(files.map(async (x) => ({ name: x.name, data: await readFile(x) })));
    const data = await api("/api/teachers", { method: "POST", body: { name: f.name.value.trim(), photos } });
    $("#enroll-result").replaceChildren(
      el("p", { class: data.enrolled ? "" : "error" }, data.enrolled ? `✅ Qo'shildi: ${data.samples} ta sifatli namuna` : data.message),
      el("ul", {}, data.photos.map((p) => el("li", { class: p.ok ? "" : "muted" }, `${p.ok ? "✓" : "✗"} ${p.photo} — ${p.note}`))));
    if (data.enrolled) { f.reset(); loaders.teachers(); }
  });
});

// ---------- Jadval ----------
const WEEKDAYS = [["du", "Dushanba"], ["se", "Seshanba"], ["ch", "Chorshanba"], ["pa", "Payshanba"], ["ju", "Juma"], ["sh", "Shanba"], ["ya", "Yakshanba"]];
let scheduleRooms = [];

function lessonRow(row = {}) {
  const roomSelect = el("select", { "data-f": "room_id" }, scheduleRooms.map((r) => el("option", { value: r.id }, r.name)));
  const daySelect = el("select", { "data-f": "weekday" }, WEEKDAYS.map(([v, t]) => el("option", { value: v }, t)));
  if (row.room_id) {
    if (!scheduleRooms.some((r) => r.id === row.room_id)) roomSelect.append(el("option", { value: row.room_id }, `${row.room_id} (yo'q xona)`));
    roomSelect.value = row.room_id;
  }
  const day = String(row.weekday || "du").toLowerCase();
  daySelect.value = (WEEKDAYS.find(([v, t]) => v === day || t.toLowerCase() === day || String(WEEKDAYS.findIndex((w) => w[0] === v) + 1) === day) || WEEKDAYS[0])[0];
  return el("tr", {},
    el("td", {}, roomSelect), el("td", {}, daySelect),
    el("td", {}, el("input", { "data-f": "start", type: "time", value: row.start || "09:00" })),
    el("td", {}, el("input", { "data-f": "end", type: "time", value: row.end || "10:30" })),
    el("td", {}, el("input", { "data-f": "teacher", list: "teacher-names", value: row.teacher || "", maxlength: 80 })),
    el("td", {}, el("input", { "data-f": "group", value: row.group || "", maxlength: 64 })),
    el("td", {}, el("button", { class: "danger", title: "O'chirish", onclick: (e) => e.currentTarget.closest("tr").remove() }, "✕")));
}

loaders.schedule = async () => {
  if (!isEducation()) { loadHours(); return; } // business.js
  let data;
  try { data = await api("/api/schedule"); } catch (err) { toast(err.message, true); return; }
  scheduleRooms = data.rooms;
  $("#teacher-names").replaceChildren(...data.teachers.map((t) => el("option", { value: t })));
  $("#lessons").replaceChildren(...data.rows.map(lessonRow));
};
$("#add-lesson").addEventListener("click", () => {
  if (!scheduleRooms.length) { toast("Avval kamera (xona) qo'shing", true); return; }
  $("#lessons").append(lessonRow());
});
$("#save-schedule").addEventListener("click", (e) => busy(e.currentTarget, async () => {
  const rows = $$("#lessons tr").map((tr) => Object.fromEntries(
    Array.from(tr.querySelectorAll("[data-f]")).map((n) => [n.dataset.f, n.value.trim()])));
  const data = await api("/api/schedule", { method: "PUT", body: { rows } });
  toast(`Jadval saqlandi: ${data.lessons} ta dars`);
}));

// ---------- Sozlamalar ----------
const settingsForm = $("#settings-form");
loaders.settings = async () => {
  let s;
  try { s = await api("/api/settings"); } catch (err) { toast(err.message, true); return; }
  const f = settingsForm;
  f.badge_color.replaceChildren(...s.badge_colors.map((c) => el("option", { value: c }, c)));
  for (const key of ["faces", "posture", "badge", "autoreport"]) f[key].checked = s[key];
  f.badge_color.value = s.badge_color;
  f.daily_at.value = s.daily_at;
  f.sample_interval_sec.value = s.sample_interval_sec;
  f.telegram_chat_id.value = s.telegram_chat_id;
  f.telegram_commands.checked = s.telegram_commands !== false;
  f.telegram_language.value = s.telegram_language || "uz";
  f.blur_faces.checked = s.blur_faces !== false;
  f.monthly_report.checked = s.monthly_report !== false;
  f.telegram_bot_token.value = "";
  f.telegram_bot_token.placeholder = s.telegram_token_set ? "saqlangan — o'zgartirish uchun yangisini kiriting" : "123456:ABC... (@BotFather beradi)";
};
settingsForm.addEventListener("submit", (e) => {
  e.preventDefault();
  const f = settingsForm;
  busy(f.querySelector("[type=submit]"), async () => {
    const data = await api("/api/settings", { method: "PUT", body: {
      faces: f.faces.checked, posture: f.posture.checked, badge: f.badge.checked, badge_color: f.badge_color.value,
      autoreport: f.autoreport.checked, daily_at: f.daily_at.value, sample_interval_sec: Number(f.sample_interval_sec.value),
      telegram_chat_id: f.telegram_chat_id.value.trim(), telegram_bot_token: f.telegram_bot_token.value.trim(),
      telegram_commands: f.telegram_commands.checked,
      telegram_language: f.telegram_language.value,
      blur_faces: f.blur_faces.checked,
      monthly_report: f.monthly_report.checked,
    } });
    toast(data.restart_needed ? "Saqlandi. Xizmatni qayta ishga tushiring." : "Saqlandi");
    loaders.settings();
  });
});
$("#telegram-test").addEventListener("click", (e) => busy(e.currentTarget, async () => {
  await api("/api/telegram/test", { method: "POST" });
  toast("Telegram'ga sinov xabari yuborildi");
}));
$("#show-dash-token").addEventListener("click", (e) => busy(e.currentTarget, async () => {
  const data = await api("/api/secrets/dashboard");
  $("#dash-token").textContent = data.token;
}));
$("#password-form").addEventListener("submit", (e) => {
  e.preventDefault();
  const f = e.currentTarget;
  busy(f.querySelector("[type=submit]"), async () => {
    await api("/api/auth/password", { method: "POST", body: { old: f.old.value, new: f.new.value } });
    f.reset();
    toast("Parol o'zgartirildi");
  });
});

// ---------- Log ----------
loaders.log = async () => {
  try {
    const data = await api("/api/log?lines=300");
    const pre = $("#log");
    pre.textContent = data.text || "Log hali bo'sh (xizmat ishga tushmagan).";
    pre.scrollTop = pre.scrollHeight;
  } catch (err) { toast(err.message, true); }
};
$("#refresh-log").addEventListener("click", () => loaders.log());

// ---------- Boshlash ----------
async function startApp() {
  $("#auth").hidden = true;
  $("#app").hidden = false;
  await loadBusiness(); // business.js: soha va rejim
  openTab("overview");
  api(camerasPath()).then((rows) => { roomsCache = rows; }).catch(() => {});
}

// Barcha skriptlar (business.js ham) yuklangandan keyin boshlanadi.
document.addEventListener("DOMContentLoaded", async () => {
  try {
    const state = await api("/api/auth/state");
    if (state.logged_in) startApp(); else showAuth(state.password_set);
  } catch (err) {
    showAuth(true);
    $("#auth-error").textContent = err.message;
  }
});
