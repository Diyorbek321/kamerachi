"""Panel: o'quv markaz "Hisobot" bo'limi — kunlik darslar, reyting, o'qituvchi sahifasi, CSV eksport.

Eski 8080/dashboard bilan bir xil hisob (`edu_report`), lekin panel paroli bilan, bitta joyda.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from fastapi import FastAPI, Query
from fastapi.responses import Response

from .. import edu_report as er
from ..config import AppConfig
from ..daily import compute_day, compute_period, load_lessons
from ..schedule import Lesson, ScheduleError
from ..storage import Storage
from .business import business_of
from .context import PanelContext, envelope, fail

MAX_AGE_DAYS = 400
DAY = Query(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
SPAN = Query(default=30)
NAME = Query(min_length=1, max_length=120)


def mount_edu(app: FastAPI, ctx: PanelContext) -> None:
    def config() -> AppConfig:
        if business_of(ctx.raw()) != "education":
            raise fail(409, "Bu bo'lim faqat o'quv markaz rejimida")
        return ctx.config()

    def today(cfg: AppConfig) -> date:
        return datetime.fromtimestamp(ctx.clock(), cfg.tz).date()

    def chosen(cfg: AppConfig, value: str | None) -> date:
        now = today(cfg)
        try:
            day = date.fromisoformat(value) if value else now
        except ValueError:
            raise fail(422, "Sana noto'g'ri") from None
        if day > now or (now - day).days > MAX_AGE_DAYS:
            raise fail(422, "Sana bugundan keyin yoki juda eski")
        return day

    def lessons(cfg: AppConfig) -> tuple[Lesson, ...]:
        try:
            return load_lessons(cfg)
        except FileNotFoundError:
            raise fail(409, "Dars jadvali hali kiritilmagan — \"Jadval\" bo'limida qo'shing") from None
        except (OSError, ScheduleError) as exc:
            raise fail(409, f"Dars jadvalini o'qib bo'lmadi: {exc}") from None

    def span_of(days: int) -> int:
        if days not in er.ALLOWED_DAYS:
            raise fail(422, "Davr 7, 30 yoki 90 kun bo'lishi kerak")
        return days

    def period(cfg: AppConfig, last: date, days: int) -> tuple[tuple[er.Scored, ...], tuple[er.Scored, ...]]:
        """(shu davr, undan oldingi xuddi shuncha davr) — solishtirish uchun."""
        schedule = lessons(cfg)
        with Storage(cfg.database) as storage:
            now = compute_period(cfg, storage, schedule, last, days)
            before = compute_period(cfg, storage, schedule, last - timedelta(days=days), days)
        return er.score_all(cfg, now), er.score_all(cfg, before)

    def day_data(cfg: AppConfig, day: date) -> dict[str, Any]:
        schedule = lessons(cfg)
        with Storage(cfg.database) as storage:
            scored = er.score_all(cfg, compute_day(cfg, storage, schedule, day))
        return {**er.day_view(cfg, scored, day), "today": today(cfg).isoformat(), "features": er.features(cfg)}

    def rating_data(cfg: AppConfig, last: date, days: int) -> dict[str, Any]:
        now, before = period(cfg, last, days)
        first = last - timedelta(days=days - 1)
        view = er.rating_view(cfg, [x.report for x in now], [x.report for x in before], first, last)
        return {**view, "today": today(cfg).isoformat(), "features": er.features(cfg)}

    def teacher_data(cfg: AppConfig, name: str, last: date, days: int) -> dict[str, Any]:
        now, before = period(cfg, last, days)
        known = {lesson.teacher for lesson in lessons(cfg)}
        if name not in known:
            raise fail(404, "Bunday o'qituvchi jadvalda yo'q")
        first = last - timedelta(days=days - 1)
        return {
            **er.teacher_view(cfg, name, now, before, first, last),
            "today": today(cfg).isoformat(), "features": er.features(cfg),
        }

    @app.get("/api/edu/day")
    def day_view(day: str | None = DAY) -> dict[str, Any]:
        cfg = config()
        return envelope(day_data(cfg, chosen(cfg, day)))

    @app.get("/api/edu/rating")
    def rating_view(day: str | None = DAY, days: int = SPAN) -> dict[str, Any]:
        cfg = config()
        return envelope(rating_data(cfg, chosen(cfg, day), span_of(days)))

    @app.get("/api/edu/teachers")
    def teachers() -> dict[str, Any]:
        cfg = config()
        return envelope(sorted({lesson.teacher for lesson in lessons(cfg)}))

    @app.get("/api/edu/teacher")
    def teacher_view(name: str = NAME, day: str | None = DAY, days: int = SPAN) -> dict[str, Any]:
        cfg = config()
        return envelope(teacher_data(cfg, name, chosen(cfg, day), span_of(days)))

    @app.get("/api/edu/export")
    def export(
        kind: str = Query(pattern="^(day|rating|teacher)$"),
        day: str | None = DAY,
        days: int = SPAN,
        name: str | None = Query(default=None, max_length=120),
    ) -> Response:
        cfg = config()
        last = chosen(cfg, day)
        if kind == "day":
            body, stem = er.lessons_csv(day_data(cfg, last)["lessons"]), f"darslar-{last}"
        elif kind == "rating":
            body, stem = er.rating_csv(rating_data(cfg, last, span_of(days))), f"reyting-{days}kun-{last}"
        else:
            if not name:
                raise fail(422, "O'qituvchi tanlanmagan")
            body = er.lessons_csv(teacher_data(cfg, name, last, span_of(days))["recent"])
            stem = f"oqituvchi-{days}kun-{last}"
        return Response(
            body.encode("utf-8"),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{stem}.csv"'},
        )
