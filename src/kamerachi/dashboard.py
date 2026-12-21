"""Dashboard yo'llari: kunlik darslar va o'qituvchilar reytingi.

Kirish: /login da token → HttpOnly, SameSite=Strict cookie. Cookie'da token emas,
undan olingan HMAC saqlanadi. Sahifalar faqat o'qiydi (GET) — CSRF xavfi yo'q.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import time
from collections.abc import Callable
from datetime import date, datetime, timedelta
from urllib.parse import parse_qs

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from .config import AppConfig
from .daily import compute_day, compute_period, load_lessons
from .dashboard_html import render_day, render_login, render_rating
from .edu_report import features
from .schedule import Lesson, ScheduleError
from .scoring import rate_teachers, score_lesson
from .storage import Storage

logger = logging.getLogger("kamerachi.dashboard")

COOKIE = "kamerachi_session"
COOKIE_MAX_AGE = 7 * 24 * 3600
ALLOWED_DAYS = (7, 30, 90)
LOGIN_MIN_INTERVAL_SEC = 1.0


def session_value(token: str) -> str:
    return hmac.new(token.encode(), b"kamerachi-dashboard-v1", hashlib.sha256).hexdigest()


def _parse_date(value: str | None, today: date) -> date:
    if not value:
        return today
    try:
        return date.fromisoformat(value)
    except ValueError:
        return today


def mount_dashboard(
    app: FastAPI,
    config: AppConfig,
    storage: Storage,
    clock: Callable[[], float] = time.time,
    monotonic: Callable[[], float] = time.monotonic,
) -> None:
    assert config.dashboard.token is not None  # config validatori kafolatlaydi
    expected = session_value(config.dashboard.token)
    room_names = {room.id: room.name for room in config.rooms}
    last_login: dict[str, float] = {}

    def authorized(request: Request) -> bool:
        return hmac.compare_digest(request.cookies.get(COOKIE, "").encode(), expected.encode())

    def today() -> date:
        return datetime.fromtimestamp(clock(), config.tz).date()

    def lessons() -> tuple[tuple[Lesson, ...], str]:
        try:
            return load_lessons(config), ""
        except (OSError, ScheduleError) as exc:
            logger.warning("Jadvalni o'qib bo'lmadi: %s", exc)
            return (), "Dars jadvalini o'qib bo'lmadi — check-schedule bilan tekshiring"

    def scorer(report):  # noqa: ANN001, ANN202
        return score_lesson(report, config.scoring, config.analysis)

    @app.get("/login", response_class=HTMLResponse)
    def login_form() -> str:
        return render_login()

    @app.post("/login")
    async def login(request: Request) -> Response:
        client = request.client.host if request.client else "?"
        now = monotonic()
        if now - last_login.get(client, float("-inf")) < LOGIN_MIN_INTERVAL_SEC:
            return HTMLResponse(render_login(error=True), status_code=429)
        last_login[client] = now
        form = parse_qs((await request.body()).decode("utf-8", "replace"))
        token = form.get("token", [""])[0]
        if not hmac.compare_digest(session_value(token).encode(), expected.encode()):
            logger.warning("Dashboard: noto'g'ri token (%s)", client)
            return HTMLResponse(render_login(error=True), status_code=401)
        response = RedirectResponse("/dashboard", status_code=303)
        response.set_cookie(
            COOKIE, expected, max_age=COOKIE_MAX_AGE, httponly=True, samesite="strict", path="/"
        )
        return response

    @app.post("/logout")
    def logout() -> Response:
        response = RedirectResponse("/login", status_code=303)
        response.delete_cookie(COOKIE, path="/")
        return response

    @app.get("/dashboard")
    def day_view(request: Request, date: str | None = None) -> Response:  # noqa: A002
        if not authorized(request):
            return RedirectResponse("/login", status_code=303)
        day = _parse_date(date, today())
        schedule, notice = lessons()
        reports = compute_day(config, storage, schedule, day)
        return HTMLResponse(render_day(day, reports, room_names, scorer, notice, features(config)))

    @app.get("/dashboard/rating")
    def rating_view(request: Request, days: int = 7, date: str | None = None) -> Response:  # noqa: A002
        if not authorized(request):
            return RedirectResponse("/login", status_code=303)
        span = days if days in ALLOWED_DAYS else ALLOWED_DAYS[0]
        last = _parse_date(date, today())
        schedule, notice = lessons()
        reports = compute_period(config, storage, schedule, last, span)
        ratings = rate_teachers(reports, config.scoring, config.analysis)
        first = last - timedelta(days=span - 1)
        return HTMLResponse(render_rating(first, last, span, ratings, notice, features(config)))
