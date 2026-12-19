"""Panel: o'rnatish ustasi (qadamlar ro'yxati)."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from fastapi import FastAPI

from .context import PanelContext, envelope
from .setup_steps import Facts, progress, steps, was_tested

logger = logging.getLogger("kamerachi.panel")


def setup_marker(ctx: PanelContext) -> Path:
    return ctx.log_path.parent / "setup.json"


def _facts(ctx: PanelContext) -> Facts:
    staff = lessons = 0
    config = ctx.config_file.load_or_none()
    if config is not None:
        from ..storage import Storage

        try:
            with Storage(config.database) as storage:
                staff = len(storage.list_teachers())
            if not config.is_shop:
                from ..daily import load_lessons

                lessons = len(load_lessons(config))
        except Exception:  # noqa: BLE001 — usta ko'rsatkichi; xato panelni yiqitmasin
            logger.debug("O'rnatish holatini to'liq o'qib bo'lmadi", exc_info=True)
    return Facts(staff=staff, lessons=lessons, service_running=ctx.service.status() == "running",
                 telegram_tested=was_tested(setup_marker(ctx)))


def mount_setup(app: FastAPI, ctx: PanelContext) -> None:
    @app.get("/api/setup")
    def get_setup() -> dict[str, Any]:
        return envelope(progress(steps(ctx.raw(), ctx.env_file.values(), _facts(ctx))))
