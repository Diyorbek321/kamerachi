"""Soha tanlash, ish vaqti, "zona + qoida" rejimidagi kameralar va ularning zonalari."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI
from pydantic import BaseModel, Field

from ..shop.sectors import SECTORS
from .business import (
    business_of,
    catalog,
    delete_camera,
    find_camera,
    list_cameras,
    set_business,
    set_hours,
    set_zones,
    upsert_camera,
)
from .context import PanelContext, envelope, fail
from .files import PLACEHOLDER_ID
from .rooms import RoomError
from .routes_rooms import RoomIn, commit, resolve_url, room_view


class BusinessIn(BaseModel):
    business: str = Field(max_length=32)


class HoursIn(BaseModel):
    name: str = Field(max_length=80)
    open_at: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    close_at: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    closed_weekdays: list[int] = Field(default_factory=list, max_length=7)
    queue_alert_after_min: int = Field(default=2, ge=1, le=60)
    alert_cooldown_min: int = Field(default=15, ge=1, le=240)
    alert_photos: bool = True
    alert_clips: bool = True
    after_hours_alert: bool = True
    after_hours_grace_min: int = Field(default=30, ge=0, le=180)


class ZoneIn(BaseModel):
    id: str | None = Field(default=None, max_length=32)
    name: str = Field(max_length=64)
    kind: str = Field(pattern="^(post|queue|traffic|door)$")
    polygon: list[tuple[float, float]] = Field(min_length=3, max_length=32)
    anchor: str = Field(default="bottom", pattern="^(center|bottom)$")
    max_empty_min: int | None = Field(default=None, ge=1, le=240)
    max_people: int | None = Field(default=None, ge=1, le=100)
    identify: bool = False
    inward: str = Field(default="down", pattern="^(up|down|left|right)$")
    serves: list[str] = Field(default_factory=list, max_length=12)  # post: xizmat qiladigan navbat zonalari


class ZonesIn(BaseModel):
    zones: list[ZoneIn] = Field(min_length=1, max_length=12)


def _shop_info(raw: dict[str, Any]) -> dict[str, Any] | None:
    if business_of(raw) == "education":
        return None
    config = raw.get("shop") or {}
    return {
        "name": config.get("name", ""),
        "open_at": str(config.get("open_at", "09:00")),
        "close_at": str(config.get("close_at", "21:00")),
        "closed_weekdays": list(config.get("closed_weekdays") or []),
        "queue_alert_after_min": int(config.get("queue_alert_after_min", 2)),
        "alert_cooldown_min": int(config.get("alert_cooldown_min", 15)),
        "alert_photos": bool(config.get("alert_photos", True)),
        "alert_clips": bool(config.get("alert_clips", True)),
        "after_hours_alert": bool(config.get("after_hours_alert", True)),
        "after_hours_grace_min": int(config.get("after_hours_grace_min", 30)),
    }


def mount_business(app: FastAPI, ctx: PanelContext) -> None:
    def guarded(change: Any) -> dict[str, Any]:
        try:
            return change()
        except RoomError as exc:
            raise fail(422, str(exc)) from exc

    @app.get("/api/business")
    def business() -> dict[str, Any]:
        raw = ctx.raw()
        return envelope({"business": business_of(raw), "catalog": catalog(), "shop": _shop_info(raw)})

    @app.put("/api/business")
    def choose(body: BusinessIn) -> dict[str, Any]:
        updated = guarded(lambda: set_business(ctx.raw(), body.business))
        ctx.save(updated)
        return envelope({"business": business_of(updated), "shop": _shop_info(updated),
                         "restart_needed": ctx.service.status() == "running"})

    @app.put("/api/business/hours")
    def hours(body: HoursIn) -> dict[str, Any]:
        raw = ctx.raw()
        if business_of(raw) == "education":
            raise fail(409, "O'quv markaz rejimida ish vaqti dars jadvali orqali belgilanadi")
        updated = guarded(lambda: set_hours(raw, **body.model_dump()))
        ctx.save(updated)
        return envelope(_shop_info(updated))

    @app.get("/api/shop/cameras")
    def cameras() -> dict[str, Any]:
        env = ctx.config_file.env()
        return envelope([room_view(c, env) for c in list_cameras(ctx.raw()) if c.get("id") != PLACEHOLDER_ID])

    def save_camera(body: RoomIn, old_id: str | None) -> dict[str, Any]:
        raw = ctx.raw()
        if business_of(raw) == "education":
            raise fail(409, "Avval Sozlamalarda sohani tanlang")
        existing = guarded(lambda: find_camera(raw, old_id).get("camera_url")) if old_id else None
        url, var = resolve_url(ctx, body, existing)
        updated = guarded(lambda: upsert_camera(raw, body.id, body.name, url, old_id))
        commit(ctx, updated, body, var, old_id)
        return envelope(room_view(find_camera(updated, body.id), ctx.config_file.env()))

    @app.post("/api/shop/cameras")
    def add_camera(body: RoomIn) -> dict[str, Any]:
        return save_camera(body, None)

    @app.put("/api/shop/cameras/{camera_id}")
    def edit_camera(camera_id: str, body: RoomIn) -> dict[str, Any]:
        return save_camera(body, camera_id)

    @app.delete("/api/shop/cameras/{camera_id}")
    def remove_camera(camera_id: str) -> dict[str, Any]:
        try:
            updated = delete_camera(ctx.raw(), camera_id)
        except RoomError as exc:
            raise fail(404, str(exc)) from exc
        ctx.save(updated)
        ctx.snapshots.pop(camera_id, None)
        return envelope({"deleted": camera_id})

    @app.put("/api/shop/cameras/{camera_id}/zones")
    def zones(camera_id: str, body: ZonesIn) -> dict[str, Any]:
        payload = [zone.model_dump() for zone in body.zones]
        updated = guarded(lambda: set_zones(ctx.raw(), camera_id, payload))
        ctx.save(updated)
        return envelope({"zones": find_camera(updated, camera_id)["zones"]})

    assert set(SECTORS)  # katalog bo'sh emas
