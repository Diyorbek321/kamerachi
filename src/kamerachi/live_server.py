"""Jonli monitor uchun kichik HTTP server (standart kutubxona, worker ichida alohida oqimda).

  /                 — barcha xonalar sahifasi
  /stream/<xona>    — MJPEG video (brauzer <img> da to'g'ridan-to'g'ri ko'rsatadi)
  /status.json      — holat (o'qituvchi, tik/o'tir, odamlar)

Token sozlangan bo'lsa, har so'rovda ?token=... kerak (<img> sarlavha yubora olmaydi).
"""

from __future__ import annotations

import dataclasses
import hmac
import html
import json
import logging
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from .config import LiveConfig
from .live import LiveHub

logger = logging.getLogger(__name__)

BOUNDARY = "kamerachiframe"


def render_page(hub: LiveHub) -> str:
    cards = "\n".join(
        f'<section class="card"><h2>{html.escape(room.name)}</h2>'
        f'<img data-room="{html.escape(room.id)}" alt="{html.escape(room.name)}">'
        f'<div class="status" id="st-{html.escape(room.id)}">…</div></section>'
        for room in hub.rooms
    )
    return _PAGE.replace("{{CARDS}}", cards)


def _authorized(query: str, token: str | None) -> bool:
    if token is None:
        return True
    given = parse_qs(query).get("token", [""])[0]
    return hmac.compare_digest(given.encode(), token.encode())


def make_handler(hub: LiveHub, config: LiveConfig) -> type[BaseHTTPRequestHandler]:
    streams = threading.BoundedSemaphore(config.max_streams)
    interval = 1.0 / config.fps
    room_ids = {room.id for room in hub.rooms}

    class Handler(BaseHTTPRequestHandler):
        server_version = "Kamerachi"

        def log_message(self, fmt: str, *args: object) -> None:  # so'rov URL'ida token bo'lishi mumkin
            logger.debug("live: %s", self.command)

        def do_GET(self) -> None:  # noqa: N802 — http.server API nomi
            url = urlsplit(self.path)
            if not _authorized(url.query, config.token):
                return self._send(HTTPStatus.UNAUTHORIZED, b"token kerak", "text/plain; charset=utf-8")
            if url.path == "/":
                return self._send(HTTPStatus.OK, render_page(hub).encode(), "text/html; charset=utf-8")
            if url.path == "/status.json":
                body = json.dumps([dataclasses.asdict(s) for s in hub.status()], ensure_ascii=False)
                return self._send(HTTPStatus.OK, body.encode(), "application/json; charset=utf-8")
            room_id = url.path.removeprefix("/stream/")
            if url.path.startswith("/stream/") and room_id in room_ids:
                return self._stream(room_id)
            return self._send(HTTPStatus.NOT_FOUND, b"topilmadi", "text/plain; charset=utf-8")

        def _send(self, status: HTTPStatus, body: bytes, content_type: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def _stream(self, room_id: str) -> None:
            if not streams.acquire(blocking=False):
                return self._send(HTTPStatus.SERVICE_UNAVAILABLE, b"juda ko'p tomoshabin", "text/plain")
            try:
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", f"multipart/x-mixed-replace; boundary={BOUNDARY}")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                while not getattr(self.server, "stopping", False):
                    jpeg = hub.frame_jpeg(room_id)
                    if jpeg is not None:
                        self.wfile.write(
                            f"--{BOUNDARY}\r\nContent-Type: image/jpeg\r\n"
                            f"Content-Length: {len(jpeg)}\r\n\r\n".encode() + jpeg + b"\r\n"
                        )
                    threading.Event().wait(interval)
            except (BrokenPipeError, ConnectionResetError):
                pass  # tomoshabin sahifani yopdi
            finally:
                streams.release()

    return Handler


class LiveServer:
    def __init__(self, hub: LiveHub, config: LiveConfig) -> None:
        self._server = ThreadingHTTPServer((config.host, config.port), make_handler(hub, config))
        self._server.daemon_threads = True
        self._thread = threading.Thread(target=self._server.serve_forever, name="live", daemon=True)

    @property
    def port(self) -> int:
        return self._server.server_address[1]

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._server.stopping = True  # type: ignore[attr-defined]
        self._server.shutdown()
        self._server.server_close()


_PAGE = """<!doctype html>
<html lang="uz"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Kamerachi — jonli</title>
<style>
  :root { --bg:#111; --card:#1c1c1c; --fg:#eee; --muted:#999; --ok:#3c3; --warn:#fa0; }
  body { margin:0; background:var(--bg); color:var(--fg); font:15px system-ui, sans-serif; }
  header { padding:12px 16px; border-bottom:1px solid #333; display:flex; gap:12px; align-items:baseline; }
  header h1 { margin:0; font-size:18px; } header span { color:var(--muted); font-size:13px; }
  main { display:grid; gap:16px; padding:16px; grid-template-columns:repeat(auto-fit, minmax(min(100%, 560px), 1fr)); }
  .card { background:var(--card); border-radius:10px; padding:12px; }
  .card h2 { margin:0 0 8px; font-size:16px; }
  .card img { width:100%; border-radius:6px; background:#000; aspect-ratio:4/3; object-fit:contain; }
  .status { margin-top:8px; font-size:16px; line-height:1.6; }
  .ok { color:var(--ok); } .warn { color:var(--warn); } .muted { color:var(--muted); }
</style></head>
<body>
<header><h1>Kamerachi — jonli monitor</h1><span>faqat shu tarmoqdagi ruxsatli tomoshabinlar uchun</span></header>
<main>{{CARDS}}</main>
<script>
const q = location.search;
const POSTURE = { standing: "🧍 Tik turibdi", sitting: "🪑 O'tiribdi" };
document.querySelectorAll("img[data-room]").forEach(img => {
  img.src = "/stream/" + encodeURIComponent(img.dataset.room) + q;
});
function line(cls, text) { const s = document.createElement("div"); s.className = cls; s.textContent = text; return s; }
async function refresh() {
  try {
    const rows = await (await fetch("/status.json" + q, { cache: "no-store" })).json();
    for (const r of rows) {
      const el = document.getElementById("st-" + r.room_id);
      if (!el) continue;
      const teacher = r.teacher ? `✅ O'qituvchi: ${r.teacher} (${r.similarity.toFixed(2)})`
                    : (r.in_zone ? "❓ Zonada notanish odam" : "— Zonada hech kim yo'q");
      el.replaceChildren(
        line(r.online ? "ok" : "warn", r.online ? "● Kamera onlayn" : "● Kamera oflayn"),
        line(r.teacher ? "ok" : "warn", teacher),
        line("", POSTURE[r.posture] || "Holat: aniqlanmadi (oyoqlar ko'rinmayapti)"),
        line("", r.badge === null ? "Bedjik: —" : (r.badge ? "Bedjik: bor" : "Bedjik: yo'q")),
        line("muted", `Odamlar: ${r.persons} · zonada: ${r.in_zone}` +
             (r.analyzed_ago_sec !== null ? ` · tahlil ${r.analyzed_ago_sec} s oldin` : "")),
      );
    }
  } catch (e) { /* server qayta ishga tushayotgan bo'lishi mumkin */ }
}
refresh(); setInterval(refresh, 1000);
</script>
</body></html>
"""
