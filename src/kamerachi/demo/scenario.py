"""Demo tugmalari: haqiqiy kuzatuv kodidan (ShopWatcher, guard, hisobot) o'tgan xabar + sun'iy kadr.

Matn real ishdagi bilan aynan bir xil bo'ladi — demoda ko'rsatilgan narsa mahsulotda ham shunday keladi.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, time, timedelta

from ..camera import Frame
from ..config import AppConfig
from ..geometry import Box
from ..shop.alert_photo import render_alert_photo
from ..shop.clip import build_clip
from ..shop.config import ShopCamera, ShopZone
from ..shop.guard import OFFLINE_ALERT_SEC, AfterHoursGuard, CameraHealth
from ..shop.watch import Alert, ShopWatcher
from ..storage import Storage
from .scene import DemoDetector, Layout, Situation, boxes, render
from .seed import STAFF

SCENARIOS: dict[str, str] = {
    "post_empty": "Xodim joyida yo'q",
    "queue": "Uzun navbat",
    "after_hours": "Yopiq vaqtda odam (video)",
    "camera_offline": "Kamera uzildi",
    "daily": "Kunlik hisobot",
    "weekly": "Haftalik hisobot",
}
CLIP_FRAMES = 12


@dataclass(frozen=True)
class DemoMessage:
    text: str
    photo: bytes | None = None
    clip: bytes | None = None


def _camera(config: AppConfig, kind: str) -> tuple[ShopCamera, ShopZone]:
    shop = config.shop
    assert shop is not None
    for camera in shop.cameras:
        for zone in camera.zones:
            if zone.kind == kind:
                return camera, zone
    raise ValueError(f"Demo configda '{kind}' zonasi yo'q")


def _photo(config: AppConfig, layout: Layout, situation: Situation, camera: ShopCamera, zone: ShopZone | None) -> bytes:
    others = [z for z in camera.zones if zone is None or z.id != zone.id]
    return render_alert_photo(render(layout, situation), zone, boxes(layout, situation), others,
                              blur=config.privacy.blur_faces)


def _first(alerts: Sequence[Alert] | Alert | None) -> Alert:
    found = alerts if isinstance(alerts, Alert) else next(iter(alerts or ()), None)
    if found is None:
        raise RuntimeError("Demo ssenariy xabar bermadi")  # bo'lmasligi kerak — test tekshiradi
    return found


def _working_moment(config: AppConfig, now: datetime) -> datetime:
    return datetime.combine(now.date(), time(15, 0), tzinfo=config.tz)


def _post_empty(config: AppConfig, now: datetime) -> DemoMessage:
    camera, zone = _camera(config, "post")
    watch = ShopWatcher(config.shop, config.tz)
    start = _working_moment(config, now).timestamp()
    watch.observe(camera.id, {zone.id: 1}, start, {zone.id: STAFF[0]})
    limit = (zone.max_empty_min or 5) * 60
    alerts: tuple[Alert, ...] = ()
    for step in range(0, limit + 120, 30):
        alerts = watch.observe(camera.id, {zone.id: 0}, start + 60 + step) or alerts
        if alerts:
            break
    return DemoMessage(_first(alerts).text, _photo(config, "kassa", "empty", camera, zone))


def _queue(config: AppConfig, now: datetime) -> DemoMessage:
    camera, zone = _camera(config, "queue")
    shop = config.shop
    assert shop is not None
    watch = ShopWatcher(shop, config.tz)
    start = _working_moment(config, now).timestamp()
    alerts: tuple[Alert, ...] = ()
    for step in range(0, shop.queue_alert_after_min * 60 + 120, 30):
        alerts = watch.observe(camera.id, {zone.id: 6}, start + step)
        if alerts:
            break
    return DemoMessage(_first(alerts).text, _photo(config, "kassa", "queue", camera, zone))


def _after_hours(config: AppConfig, now: datetime) -> DemoMessage:
    camera, _ = _camera(config, "post")
    shop = config.shop
    assert shop is not None
    guard = AfterHoursGuard(shop, config.tz)
    moment = datetime.combine(now.date(), time(23, 14), tzinfo=config.tz).timestamp()
    guard.observe(camera, 1, moment - 30)
    alert = _first(guard.observe(camera, 1, moment))
    frames, known = [], {}
    for index in range(CLIP_FRAMES):
        t = index / (CLIP_FRAMES - 1)
        image = render("kassa", "closed", t)
        known[id(image)] = boxes("kassa", "closed", t)
        frames.append(Frame(image, moment - (CLIP_FRAMES - index) * 0.5))
    clip = build_clip(frames, config.tz, DemoDetector(known), blur=config.privacy.blur_faces) if shop.alert_clips else None
    return DemoMessage(alert.text, _photo(config, "kassa", "closed", camera, None), clip)


def _camera_offline(config: AppConfig, now: datetime) -> DemoMessage:
    shop = config.shop
    assert shop is not None
    camera = shop.cameras[-1]
    health = CameraHealth()
    start = _working_moment(config, now).timestamp()
    health.observe(camera, False, start, None, True)
    return DemoMessage(_first(health.observe(camera, False, start + OFFLINE_ALERT_SEC, None, True)).text)


def build(config: AppConfig, storage: Storage, scenario: str, now: datetime) -> DemoMessage:
    """`now` — config.tz dagi vaqt. Hisobotlar kechagi (to'liq) kun bo'yicha."""
    if scenario not in SCENARIOS:
        raise ValueError("Noma'lum ssenariy")
    yesterday = now.date() - timedelta(days=1)
    if scenario == "daily":
        from ..autoreport import daily_text

        return DemoMessage(daily_text(config, storage, yesterday))
    if scenario == "weekly":
        from ..autoreport import week_text

        return DemoMessage(week_text(config, storage, yesterday))
    builders = {"post_empty": _post_empty, "queue": _queue, "after_hours": _after_hours, "camera_offline": _camera_offline}
    return builders[scenario](config, now)


__all__ = ("SCENARIOS", "Box", "DemoMessage", "build")
