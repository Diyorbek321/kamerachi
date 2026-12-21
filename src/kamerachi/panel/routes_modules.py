"""Panel: "Modullar" — biznes uchun kerakli funksiyalarni yoqish/o'chirish va taxminiy yuklama."""

from __future__ import annotations

import os
from typing import Any

from fastapi import FastAPI
from pydantic import BaseModel, Field

from ..modules import (
    PRESETS,
    ModuleError,
    apply_preset,
    business_kind,
    estimate_load,
    module_states,
    set_modules,
)
from .context import PanelContext, envelope, fail


class ModulesIn(BaseModel):
    modules: dict[str, bool] = Field(max_length=32)


def _cores() -> int:
    return os.cpu_count() or 2


def _payload(ctx: PanelContext, raw: dict[str, Any]) -> dict[str, Any]:
    kind = business_kind(raw)
    return {
        "business": kind,
        "modules": module_states(raw),
        "load": estimate_load(raw, _cores()),
        "presets": [
            {"id": key, "title": value["title"], "hint": value["hint"],
             "load": estimate_load(apply_preset(raw, key), _cores())["level"]}
            for key, value in PRESETS.items()
        ],
    }


def mount_modules(app: FastAPI, ctx: PanelContext) -> None:
    def save(updated: dict[str, Any]) -> dict[str, Any]:
        dashboard = updated.get("dashboard") if isinstance(updated.get("dashboard"), dict) else {}
        if dashboard.get("enabled") and dashboard.get("token") == "${DASHBOARD_TOKEN}":
            ctx.env_file.ensure_token("DASHBOARD_TOKEN")  # aks holda config ${...} ni ocha olmaydi
        ctx.save(updated)
        return envelope({**_payload(ctx, updated), "restart_needed": ctx.service.status() == "running"})

    @app.get("/api/modules")
    def list_modules() -> dict[str, Any]:
        return envelope(_payload(ctx, ctx.raw()))

    @app.put("/api/modules")
    def update_modules(body: ModulesIn) -> dict[str, Any]:
        try:
            updated = set_modules(ctx.raw(), body.modules)
        except ModuleError as exc:
            raise fail(422, str(exc)) from exc
        return save(updated)

    @app.post("/api/modules/preset/{preset}")
    def preset(preset: str) -> dict[str, Any]:
        try:
            updated = apply_preset(ctx.raw(), preset)
        except ModuleError as exc:
            raise fail(422, str(exc)) from exc
        return save(updated)
