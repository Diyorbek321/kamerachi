"""Panel HTTP ilovasi: sahifa, kirish, umumiy holat, xizmat, sozlamalar, log.

Xavfsizlik:
- Barcha /api (kirishdan tashqari) — sessiya cookie talab qiladi.
- O'zgartiruvchi so'rovlar `X-Kamerachi: 1` sarlavhasini talab qiladi (CSRF: begona sayt
  bunday sarlavhani preflight'siz yubora olmaydi) + cookie SameSite=Strict.
- Maxfiy qiymatlar (parol, token) brauzerga qaytarilmaydi — faqat "o'rnatilgan/yo'q".
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException as StarletteHTTPException

from ..config import ConfigError
from .auth import AuthError, check_password_rules
from .cameras import live_status
from .context import PanelContext, envelope, fail
from .files import PLACEHOLDER_ID
from .routes_demo import is_demo
from .service import ServiceError, restart, tail_log

logger = logging.getLogger("kamerachi.panel")

COOKIE = "kamerachi_panel"
STATIC = Path(__file__).parent / "static"
MAX_BODY = 1_000_000
MAX_UPLOAD_BODY = 40_000_000
UPLOAD_PATHS = ("/api/teachers",)
PUBLIC_API = ("/api/auth/state", "/api/auth/login", "/api/auth/setup")
BADGE_COLORS = ("yellow", "orange", "green", "blue", "pink", "red")


class PasswordIn(BaseModel):
    password: str = Field(max_length=128)


class ChangePasswordIn(BaseModel):
    old: str = Field(max_length=128)
    new: str = Field(max_length=128)


class SettingsIn(BaseModel):
    # Yoqish/o'chirish endi "Modullar" bo'limida; bu maydonlar eski mijozlar uchun (None — o'zgartirmaslik).
    faces: bool | None = None
    posture: bool | None = None
    badge: bool | None = None
    badge_color: str = Field(pattern="^(yellow|orange|green|blue|pink|red)$")
    autoreport: bool | None = None
    daily_at: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    sample_interval_sec: float = Field(ge=1, le=60)
    telegram_chat_id: str = Field(default="", max_length=64, pattern=r"^-?[0-9]*$|^@[A-Za-z0-9_]{4,64}$")
    telegram_bot_token: str = Field(default="", max_length=128, pattern=r"^$|^\d{5,15}:[A-Za-z0-9_-]{20,}$")
    telegram_commands: bool = True
    telegram_language: str = Field(default="uz", pattern="^(uz|ru)$")
    blur_faces: bool | None = None
    monthly_report: bool = True


def _client(request: Request) -> str:
    return request.client.host if request.client else "?"


LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "[::1]", "::1", "testserver"})


def _host_name(header: str) -> str:
    host = header.strip().lower()
    if host.startswith("["):
        return host.split("]", 1)[0] + "]"
    return host.rsplit(":", 1)[0] if host.count(":") == 1 else host


def create_panel(ctx: PanelContext, allowed_hosts: frozenset[str] | None = LOCAL_HOSTS) -> FastAPI:
    """`allowed_hosts` — Host sarlavhasi ro'yxati (DNS-rebinding'dan himoya); None — tarmoqqa ochiq rejim."""
    app = FastAPI(title="Kamerachi panel", docs_url=None, redoc_url=None, openapi_url=None)
    setup_lock = threading.Lock()

    @app.middleware("http")
    async def _guard(request: Request, call_next: Callable[[Request], Any]) -> Response:
        path = request.url.path
        if allowed_hosts is not None and _host_name(request.headers.get("host", "")) not in allowed_hosts:
            return JSONResponse(envelope(error="Ruxsat yo'q (host)"), status_code=403)
        length = request.headers.get("content-length")
        if "transfer-encoding" in request.headers:  # chunked tana hajm chegarasini chetlab o'tmasin
            return JSONResponse(envelope(error="Content-Length kerak"), status_code=411)
        limit = MAX_UPLOAD_BODY if path.startswith(UPLOAD_PATHS) else MAX_BODY
        if length is not None and (not length.isdigit() or int(length) > limit):
            return JSONResponse(envelope(error="So'rov juda katta"), status_code=413)
        if request.method not in ("GET", "HEAD") and request.headers.get("x-kamerachi") != "1":
            return JSONResponse(envelope(error="Ruxsat yo'q"), status_code=403)
        if path.startswith("/api/") and path not in PUBLIC_API:
            if not ctx.sessions.valid(request.cookies.get(COOKIE, "")):
                return JSONResponse(envelope(error="Kirish kerak"), status_code=401)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers.setdefault("Cache-Control", "no-store")
        return response

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        return JSONResponse(envelope(error=str(exc.detail)), status_code=exc.status_code)

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        fields = sorted({".".join(map(str, e["loc"][1:])) or "body" for e in exc.errors()})
        return JSONResponse(envelope(error=f"Noto'g'ri maydonlar: {', '.join(fields)}"), status_code=422)

    @app.get("/")
    def index() -> Response:
        return FileResponse(STATIC / "index.html", headers={
            "Content-Security-Policy": (
                "default-src 'self'; img-src 'self' data: blob:; style-src 'self'; script-src 'self'; "
                "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
            ),
        })

    @app.get("/static/{name}")
    def static(name: str) -> Response:
        if name not in ("app.js", "business.js", "demo.js", "edu.js", "modules.js", "reports.js", "setup.js", "style.css", "zone.js"):
            raise fail(404, "topilmadi")
        return FileResponse(STATIC / name, headers={"Cache-Control": "no-cache"})

    _mount_auth(app, ctx, setup_lock)
    _mount_overview(app, ctx)
    _mount_settings(app, ctx)

    from .routes_business import mount_business
    from .routes_demo import mount_demo
    from .routes_edu import mount_edu
    from .routes_modules import mount_modules
    from .routes_people import mount_people
    from .routes_reports import mount_reports
    from .routes_rooms import mount_rooms
    from .routes_setup import mount_setup

    mount_rooms(app, ctx)
    mount_people(app, ctx)
    mount_business(app, ctx)
    mount_reports(app, ctx)
    mount_edu(app, ctx)
    mount_modules(app, ctx)
    mount_demo(app, ctx)
    mount_setup(app, ctx)
    return app


def _login_response(ctx: PanelContext) -> JSONResponse:
    response = JSONResponse(envelope({"logged_in": True}))
    response.set_cookie(COOKIE, ctx.sessions.create(), httponly=True, samesite="strict", path="/")
    return response


def _mount_auth(app: FastAPI, ctx: PanelContext, setup_lock: threading.Lock) -> None:
    @app.get("/api/auth/state")
    def state(request: Request) -> dict[str, Any]:
        return envelope({
            "password_set": ctx.passwords.is_set(),
            "logged_in": ctx.sessions.valid(request.cookies.get(COOKIE, "")),
        })

    @app.post("/api/auth/setup")
    def setup(body: PasswordIn) -> Response:
        with setup_lock:  # ikki so'rov bir vaqtda "birinchi" bo'lib qolmasin
            if ctx.passwords.is_set():
                raise fail(409, "Parol allaqachon o'rnatilgan")
            try:
                ctx.passwords.set_password(body.password)
            except AuthError as exc:
                raise fail(422, str(exc)) from exc
        return _login_response(ctx)

    @app.post("/api/auth/login")
    def login(body: PasswordIn, request: Request) -> Response:
        client = _client(request)
        if ctx.sessions.locked(client):
            raise fail(429, "Ko'p marta noto'g'ri parol — 1 daqiqa kuting")
        if not ctx.passwords.verify(body.password):
            ctx.sessions.record_failure(client)
            logger.warning("Panel: noto'g'ri parol (%s)", client)
            raise fail(401, "Parol noto'g'ri")
        ctx.sessions.record_success(client)
        return _login_response(ctx)

    @app.post("/api/auth/logout")
    def logout(request: Request) -> Response:
        ctx.sessions.drop(request.cookies.get(COOKIE, ""))
        response = JSONResponse(envelope({"logged_in": False}))
        response.delete_cookie(COOKIE, path="/")
        return response

    @app.post("/api/auth/password")
    def change_password(body: ChangePasswordIn) -> Response:
        if not ctx.passwords.verify(body.old):
            raise fail(401, "Eski parol noto'g'ri")
        try:
            check_password_rules(body.new)
            ctx.passwords.set_password(body.new)
        except AuthError as exc:
            raise fail(422, str(exc)) from exc
        ctx.sessions.drop_all()
        return _login_response(ctx)


def _cameras(config: Any) -> list[Any]:
    """Haqiqiy kameralar: o'quv markazda xonalar, boshqa sohada zona kameralari."""
    items = config.shop.cameras if config.is_shop else config.rooms
    return [item for item in items if item.id != PLACEHOLDER_ID]


def _warnings(ctx: PanelContext, config: Any) -> list[str]:
    if getattr(config, "demo", False):
        return []  # demo: sun'iy kamera va galereya — ogohlantirish chalg'itadi
    warnings = []
    if not _cameras(config):
        warnings.append("Hali birorta kamera qo'shilmagan — \"Kameralar\" bo'limidan qo'shing.")
    for path, label in ((config.detector.model_path, "odam aniqlash"),):
        if not Path(path).is_file():
            warnings.append(f"Model fayli yo'q ({label}): KAMERACHI.bat → 1 (o'rnatish) ni bosing.")
    identify = config.is_shop and any(z.identify for c in config.shop.cameras for z in c.zones)
    if identify and not config.faces.enabled:
        warnings.append("Zonada \"yuzidan tanish\" belgilangan, lekin yuz tanish o'chiq (\"Sozlamalar\").")
    elif identify:
        from ..storage import Storage

        with Storage(config.database) as storage:
            if not storage.list_teachers():
                warnings.append("Yuzidan tanish uchun xodimlar qo'shilmagan — \"Xodimlar\" bo'limida fotolarini yuklang.")
    if config.telegram is None:
        warnings.append("Telegram sozlanmagan — hisobotlar yuborilmaydi (\"Sozlamalar\").")
    if not config.is_shop and not Path(config.schedule_file).is_file():
        warnings.append("Dars jadvali bo'sh — \"Jadval\" bo'limida darslarni kiriting.")
    return warnings


def _mount_overview(app: FastAPI, ctx: PanelContext) -> None:
    @app.get("/api/overview")
    def overview() -> dict[str, Any]:
        service = ctx.service.status()
        try:
            config = ctx.config_file.validate(ctx.config_file.read_raw())
        except ConfigError as exc:
            return envelope({"service": service, "config_error": str(exc), "rooms": [], "warnings": []})
        education = not config.is_shop
        live = live_status(config.live.host, config.live.port, config.live.token, ctx.live_get) \
            if education and service == "running" and config.live.enabled else []
        by_room = {row.get("room_id"): row for row in live if isinstance(row, dict)}
        rooms = [
            {"id": r.id, "name": r.name, "zones": [z.name for z in getattr(r, "zones", ())],
             **{k: by_room.get(r.id, {}).get(k) for k in
                ("online", "persons", "in_zone", "teacher", "posture", "badge")}}
            for r in _cameras(config)
        ]
        if not education:
            return envelope({
                "service": service, "config_error": None, "rooms": rooms, "live_available": False,
                "warnings": _warnings(ctx, config), "business": config.shop.sector,
                "dashboard_port": None, "live_port": None, "live_token": None,
            })
        return envelope({
            "business": "education",
            "service": service,
            "config_error": None,
            "rooms": rooms,
            "live_available": bool(live),
            "warnings": _warnings(ctx, config),
            "dashboard_port": config.server.port if config.dashboard.enabled else None,
            "live_port": config.live.port if config.live.enabled else None,
            # Jonli monitor <img> sarlavha yubora olmaydi — token havolada (faqat kirgan adminga).
            "live_token": config.live.token if config.live.enabled else None,
        })

    @app.post("/api/service/{action}")
    def service(action: str) -> dict[str, Any]:
        actions = {"start": ctx.service.start, "stop": ctx.service.stop, "restart": lambda: restart(ctx.service)}
        if action not in actions:
            raise fail(404, "Noma'lum amal")
        if action != "stop":
            if is_demo(ctx.raw()):
                raise fail(409, "Demo rejimida kuzatuv ishga tushirilmaydi — kamera sun'iy. Haqiqiy o'rnatishda ishlaydi.")
            if ctx.config_file.load_or_none() is None:
                raise fail(409, "Avval kamida bitta kamera qo'shing va sozlamalardagi xatolarni tuzating")
        try:
            actions[action]()
        except ServiceError as exc:
            raise fail(500, str(exc)) from exc
        return envelope({"service": ctx.service.status()})

    @app.get("/api/log")
    def log(lines: int = 200) -> dict[str, Any]:
        return envelope({"text": tail_log(ctx.log_path, max(10, min(lines, 1000)))})


def config_weekday(raw: dict[str, Any]) -> int | None:
    section = raw.get("autoreport") if isinstance(raw.get("autoreport"), dict) else {}
    value = section.get("weekly_rating_weekday", 1)
    return value if isinstance(value, int) and 1 <= value <= 7 else None


def _mount_settings(app: FastAPI, ctx: PanelContext) -> None:
    @app.get("/api/settings")
    def get_settings() -> dict[str, Any]:
        config = ctx.config()
        env = ctx.env_file.values()
        return envelope({
            "faces": config.faces.enabled,
            "posture": config.posture.enabled,
            "badge": config.badge.enabled,
            "badge_color": config.badge.color,
            "autoreport": config.autoreport.enabled,
            "daily_at": f"{config.autoreport.daily_at:%H:%M}",
            "monthly_report": config.autoreport.monthly or config.autoreport.weekly_rating_weekday is not None,
            "sample_interval_sec": config.sample_interval_sec,
            "telegram_chat_id": env.get("TELEGRAM_CHAT_ID", ""),
            "telegram_token_set": bool(env.get("TELEGRAM_BOT_TOKEN")),
            "blur_faces": config.privacy.blur_faces,
            "telegram_commands": bool((ctx.raw().get("telegram") or {}).get("commands", True)),
            "telegram_language": str((ctx.raw().get("telegram") or {}).get("language", "uz")),
            "badge_colors": list(BADGE_COLORS),
        })

    @app.put("/api/settings")
    def put_settings(body: SettingsIn) -> dict[str, Any]:
        raw = ctx.raw()

        def section(name: str, **values: Any) -> dict[str, Any]:
            current = raw.get(name) if isinstance(raw.get(name), dict) else {}
            return {**current, **values}

        def given(**values: Any) -> dict[str, Any]:
            """Modul toggle'lari: kelmagan (None) qiymat config'da o'zgarmaydi."""
            return {key: value for key, value in values.items() if value is not None}

        updated = {
            **raw,
            "sample_interval_sec": body.sample_interval_sec,
            "faces": section("faces", **given(enabled=body.faces)),
            "posture": section("posture", **given(enabled=body.posture)),
            "badge": section("badge", color=body.badge_color, **given(enabled=body.badge)),
            "autoreport": section(
                "autoreport", daily_at=body.daily_at, monthly=body.monthly_report, **given(enabled=body.autoreport),
                weekly_rating_weekday=(config_weekday(raw) or 1) if body.monthly_report else None,
            ),
            "privacy": section("privacy", **given(blur_faces=body.blur_faces)),
            "telegram": {"bot_token": "${TELEGRAM_BOT_TOKEN:-}", "chat_id": "${TELEGRAM_CHAT_ID:-}",
                         "commands": body.telegram_commands, "language": body.telegram_language},
        }
        changes = {"TELEGRAM_CHAT_ID": body.telegram_chat_id}
        if body.telegram_bot_token:
            changes["TELEGRAM_BOT_TOKEN"] = body.telegram_bot_token
        env_before = ctx.env_file.values()
        ctx.env_file.update(changes)
        try:
            ctx.save(updated)
        except Exception:
            ctx.env_file.update({k: env_before.get(k, "") for k in changes})
            raise
        return envelope({"saved": True, "restart_needed": ctx.service.status() == "running"})

    @app.post("/api/telegram/test")
    def telegram_test() -> dict[str, Any]:
        env = ctx.env_file.values()
        token, chat = env.get("TELEGRAM_BOT_TOKEN", ""), env.get("TELEGRAM_CHAT_ID", "")
        if not token or not chat:
            raise fail(409, "Avval bot token va chat id ni saqlang")
        from ..telegram import TelegramError, send_message

        try:
            (ctx.send_telegram or send_message)(token, chat, "✅ Kamerachi paneli: Telegram ulandi.")
        except TelegramError as exc:
            raise fail(502, f"Telegram xatosi: {exc}") from exc
        from .routes_setup import setup_marker
        from .setup_steps import mark_tested

        mark_tested(setup_marker(ctx))
        return envelope({"sent": True})

    @app.get("/api/secrets/dashboard")
    def dashboard_token() -> dict[str, Any]:
        """Dashboard paroli — faqat panelga kirgan admin ko'radi (o'zi so'raganda)."""
        return envelope({"token": ctx.env_file.ensure_token("DASHBOARD_TOKEN")})
