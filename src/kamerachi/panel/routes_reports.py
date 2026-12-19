"""Panel: "Hisobot" bo'limi (zona + qoida rejimi) — kun / hafta / oy."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from fastapi import FastAPI, Query

from .business import business_of
from ..storage import Storage
from .context import PanelContext, envelope, fail
from .files import PLACEHOLDER_ID

MAX_SPAN_DAYS = 400  # juda eski sana — ma'lumot yo'q, lekin bazani behuda aylantirmasin


def mount_reports(app: FastAPI, ctx: PanelContext) -> None:
    @app.get("/api/shop/report")
    def report(
        day: str | None = Query(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
        span: str = Query(default="day", pattern="^(day|week|month)$"),
    ) -> dict[str, Any]:
        if business_of(ctx.raw()) == "education":
            raise fail(409, "O'quv markaz rejimida hisobot — dashboard sahifasida")
        config = ctx.config()
        if config.shop is None or all(c.id == PLACEHOLDER_ID for c in config.shop.cameras):
            raise fail(409, "Hali kamera qo'shilmagan")
        today = datetime.now(config.tz).date()
        try:
            chosen = date.fromisoformat(day) if day else today
        except ValueError:
            raise fail(422, "Sana noto'g'ri") from None
        if chosen > today or (today - chosen).days > MAX_SPAN_DAYS:
            raise fail(422, "Sana bugundan keyin yoki juda eski")
        from ..shop.series import view

        with Storage(config.database) as storage:
            return envelope({**view(config, storage, chosen, span, today), "today": today.isoformat()})
