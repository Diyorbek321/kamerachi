"use strict";
// Zona muharriri: surat ustida ko'pburchak (0..1 koordinatalar).
window.ZoneEditor = class ZoneEditor {
  constructor(canvas) {
    this.canvas = canvas;
    this.ctx = canvas.getContext("2d");
    this.image = null;
    this.points = [];
    this.others = []; // boshqa zonalar: [{points, label}] — xira chiziladi
    this.arrow = null; // "up" | "down" | "left" | "right" — kirish eshigi: ichkariga yo'nalish
    this.drag = -1;
    canvas.addEventListener("pointerdown", (e) => this.down(e));
    canvas.addEventListener("pointermove", (e) => this.move(e));
    canvas.addEventListener("pointerup", () => { this.drag = -1; });
    canvas.addEventListener("contextmenu", (e) => { e.preventDefault(); this.remove(e); });
  }
  setImage(img) {
    this.image = img;
    this.canvas.width = img.naturalWidth;
    this.canvas.height = img.naturalHeight;
    this.draw();
  }
  setPoints(points) { this.points = (points || []).map(([x, y]) => [x, y]); this.draw(); }
  pos(e) {
    const r = this.canvas.getBoundingClientRect();
    const clamp = (v) => Math.min(1, Math.max(0, v));
    return [clamp((e.clientX - r.left) / r.width), clamp((e.clientY - r.top) / r.height)];
  }
  nearest(p) {
    const r = this.canvas.getBoundingClientRect();
    let best = -1, bestD = 14; // ekran pikselida
    this.points.forEach(([x, y], i) => {
      const d = Math.hypot((x - p[0]) * r.width, (y - p[1]) * r.height);
      if (d < bestD) { best = i; bestD = d; }
    });
    return best;
  }
  down(e) {
    if (e.button !== 0) return;
    const p = this.pos(e);
    const hit = this.nearest(p);
    if (hit >= 0) { this.drag = hit; this.canvas.setPointerCapture(e.pointerId); return; }
    this.points.splice(this.insertIndex(p), 0, p);
    this.draw();
  }
  // Yangi nuqta eng yaqin qirraga qo'shiladi — shakl o'z-o'zini kesmaydi.
  insertIndex(p) {
    const n = this.points.length;
    if (n < 3) return n;
    let best = n, bestD = Infinity;
    for (let i = 0; i < n; i++) {
      const a = this.points[i], b = this.points[(i + 1) % n];
      const dx = b[0] - a[0], dy = b[1] - a[1];
      const t = Math.max(0, Math.min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy || 1)));
      const d = Math.hypot(a[0] + t * dx - p[0], a[1] + t * dy - p[1]);
      if (d < bestD) { bestD = d; best = i + 1; }
    }
    return best;
  }
  move(e) {
    if (this.drag < 0) return;
    this.points[this.drag] = this.pos(e);
    this.draw();
  }
  remove(e) {
    const hit = this.nearest(this.pos(e));
    if (hit >= 0) { this.points.splice(hit, 1); this.draw(); }
  }
  draw() {
    const { ctx, canvas } = this;
    const w = canvas.width || 1280, h = canvas.height || 720;
    ctx.clearRect(0, 0, w, h);
    if (this.image) ctx.drawImage(this.image, 0, 0, w, h);
    ctx.strokeStyle = "rgba(255,255,255,.25)"; ctx.lineWidth = 1;
    for (let i = 1; i < 10; i++) {
      ctx.beginPath(); ctx.moveTo((w * i) / 10, 0); ctx.lineTo((w * i) / 10, h); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(0, (h * i) / 10); ctx.lineTo(w, (h * i) / 10); ctx.stroke();
    }
    const lw = Math.max(2, w / 400);
    ctx.font = `${Math.max(14, Math.round(w / 60))}px system-ui, sans-serif`;
    for (const other of this.others) {
      if (other.points.length < 3) continue;
      ctx.beginPath();
      other.points.forEach(([x, y], i) => (i ? ctx.lineTo(x * w, y * h) : ctx.moveTo(x * w, y * h)));
      ctx.closePath();
      ctx.fillStyle = "rgba(0,200,255,.12)"; ctx.fill();
      ctx.strokeStyle = "rgba(0,200,255,.8)"; ctx.lineWidth = lw / 1.5; ctx.stroke();
      const [lx, ly] = other.points[0];
      ctx.fillStyle = "#00c8ff"; ctx.fillText(other.label, lx * w + 6, ly * h + 20);
    }
    if (!this.points.length) return;
    ctx.beginPath();
    this.points.forEach(([x, y], i) => (i ? ctx.lineTo(x * w, y * h) : ctx.moveTo(x * w, y * h)));
    if (this.points.length > 2) ctx.closePath();
    ctx.fillStyle = "rgba(255,200,0,.22)"; ctx.fill();
    ctx.strokeStyle = "#ffc800"; ctx.lineWidth = lw; ctx.stroke();
    this.points.forEach(([x, y]) => {
      ctx.beginPath(); ctx.arc(x * w, y * h, lw * 3, 0, Math.PI * 2);
      ctx.fillStyle = "#ffc800"; ctx.fill(); ctx.strokeStyle = "#000"; ctx.lineWidth = lw / 2; ctx.stroke();
    });
    if (this.arrow && this.points.length > 2) this.drawArrow(ctx, w, h, lw);
  }

  // Kirish eshigi: markaz chizig'i (shu yerdan o'tganda sanaladi) va "ichkariga" strelkasi.
  drawArrow(ctx, w, h, lw) {
    const xs = this.points.map((p) => p[0] * w), ys = this.points.map((p) => p[1] * h);
    const [x1, x2, y1, y2] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
    const cx = (x1 + x2) / 2, cy = (y1 + y2) / 2;
    const vertical = this.arrow === "up" || this.arrow === "down";
    ctx.setLineDash([lw * 4, lw * 3]); ctx.strokeStyle = "#ff3b30"; ctx.lineWidth = lw;
    ctx.beginPath();
    if (vertical) { ctx.moveTo(x1, cy); ctx.lineTo(x2, cy); } else { ctx.moveTo(cx, y1); ctx.lineTo(cx, y2); }
    ctx.stroke(); ctx.setLineDash([]);
    const len = Math.min(x2 - x1, y2 - y1) * 0.35;
    const [dx, dy] = { up: [0, -1], down: [0, 1], left: [-1, 0], right: [1, 0] }[this.arrow];
    const tx = cx + dx * len, ty = cy + dy * len, head = lw * 6;
    ctx.strokeStyle = ctx.fillStyle = "#ff3b30"; ctx.lineWidth = lw * 1.5;
    ctx.beginPath(); ctx.moveTo(cx - dx * len, cy - dy * len); ctx.lineTo(tx, ty); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(tx, ty);
    ctx.lineTo(tx - dx * head - dy * head * 0.6, ty - dy * head - dx * head * 0.6);
    ctx.lineTo(tx - dx * head + dy * head * 0.6, ty - dy * head + dx * head * 0.6);
    ctx.closePath(); ctx.fill();
    ctx.font = `${Math.max(12, lw * 6)}px sans-serif`; ctx.fillText("ichkariga", tx + 6, ty - 6);
  }
};
