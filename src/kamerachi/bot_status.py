"""/hozir va /bugun javoblari: kameralarning so'nggi kadri + bazadagi oxirgi sanoq."""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable, Mapping
from datetime import datetime

from .bot import Reply
from .config import AppConfig
from .i18n import tr
from .storage import Storage
from .worker import STALE_AFTER_SEC, FrameReader

logger = logging.getLogger("kamerachi.bot")

RECENT_SEC = 120.0  # sanoq shundan eski bo'lsa — "ma'lumot yo'q"
MAX_PHOTOS = 6


class ReaderBox:
    """Worker'dagi kamera o'quvchilari — bot ular orqali yangi kadrni oladi (kameraga qayta ulanmaydi)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._readers: Mapping[str, FrameReader] = {}
        self.detector = None  # PersonDetector — yuzni xiralashtirish uchun (worker o'rnatadi)

    def attach(self, readers: Mapping[str, FrameReader]) -> None:
        with self._lock:
            self._readers = dict(readers)

    def frame(self, camera_id: str, now: float):  # noqa: ANN201 — Frame | None
        with self._lock:
            reader = self._readers.get(camera_id)
        frame = reader.latest() if reader is not None else None
        return frame if frame is not None and now - frame.ts <= STALE_AFTER_SEC else None


def _photo(image, box: ReaderBox, blur: bool, zones=()) -> bytes | None:  # noqa: ANN001
    from .shop.alert_photo import render_alert_photo

    try:
        if blur and box.detector is None:
            return None  # odamlarni topa olmasak — xiralashtirilmagan rasmni yubormaymiz
        from .privacy import find_people

        boxes = find_people(box.detector, image) if blur else ()
        return render_alert_photo(image, None, boxes, zones, blur=blur)
    except Exception:
        logger.exception("Kadrni rasmga aylantirib bo'lmadi")
        return None


def shop_now(config: AppConfig, storage: Storage, box: ReaderBox, now: float) -> list[Reply]:
    shop = config.shop
    assert shop is not None
    from .shop.watch import is_open

    state = tr("ochiq") if is_open(datetime.fromtimestamp(now, config.tz), shop) else tr("yopiq")
    lines = [tr("📡 {name} — hozir ({time}, {state})", name=shop.name, time=f"{datetime.fromtimestamp(now, config.tz):%H:%M}", state=state)]
    photos: list[Reply] = []
    for camera in shop.cameras:
        frame = box.frame(camera.id, now)
        if frame is None:
            lines.append(tr("🔴 {name}: kadr yo'q (uzilgan)", name=camera.name))
            continue
        parts = []
        day_start = datetime.fromtimestamp(now, config.tz).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
        for zone in camera.zones:
            if zone.kind == "door":
                events = storage.door_between(camera.id, zone.id, day_start, now + 1)
                parts.append(tr("{zone} — bugun {n} kishi kirdi", zone=zone.name, n=sum(1 for _, d in events if d == "in")))
                continue
            recent = storage.zone_between(camera.id, zone.id, now - RECENT_SEC, now + 1)
            parts.append(tr("{zone} — {n} kishi", zone=zone.name, n=recent[-1].persons) if recent else f"{zone.name} — ?")
        lines.append(f"🟢 {camera.name}: " + ", ".join(parts))
        if len(photos) < MAX_PHOTOS and (
            photo := _photo(frame.image, box, config.privacy.blur_faces, camera.zones)
        ) is not None:
            photos.append(Reply(camera.name, photo))
    return [Reply("\n".join(lines)), *photos]


def rooms_now(config: AppConfig, storage: Storage, box: ReaderBox, now: float) -> list[Reply]:
    lines = [tr("📡 Xonalar — hozir ({time})", time=f"{datetime.fromtimestamp(now, config.tz):%H:%M}")]
    photos: list[Reply] = []
    for room in config.rooms:
        frame = box.frame(room.id, now)
        if frame is None:
            lines.append(tr("🔴 {name}: kadr yo'q (uzilgan)", name=room.name))
            continue
        recent = storage.presence_between(room.id, now - RECENT_SEC, now + 1)
        if recent:
            last = recent[-1]
            teacher = tr(", o'qituvchi: {name}", name=last.teacher) if last.teacher else (
                tr(", dars zonasida odam bor") if last.persons_in_zone else tr(", dars zonasi bo'sh"))
            lines.append(tr("🟢 {name}: {n} kishi", name=room.name, n=last.persons_total) + teacher)
        else:
            lines.append(tr("🟢 {name}: kamera ishlayapti, sanoq hali yo'q", name=room.name))
        if len(photos) < MAX_PHOTOS and (photo := _photo(frame.image, box, config.privacy.blur_faces)) is not None:
            photos.append(Reply(room.name, photo))
    return [Reply("\n".join(lines)), *photos]


def today_report(config: AppConfig, storage: Storage, now: float) -> list[Reply]:
    from .autoreport import daily_text

    moment = datetime.fromtimestamp(now, config.tz)
    text = daily_text(config, storage, moment.date())
    note = tr("⏱ Hozirgacha ({time}) — kun tugamagan, raqamlar o'zgaradi.", time=f"{moment:%H:%M}")
    return [Reply(f"{note}\n\n{text}")]


def week_now(config: AppConfig, storage: Storage, now: float) -> str:
    from .autoreport import week_text

    return week_text(config, storage, datetime.fromtimestamp(now, config.tz).date())


def month_now(config: AppConfig, storage: Storage, now: float) -> str:
    from .autoreport import month_text

    today = datetime.fromtimestamp(now, config.tz).date()
    return month_text(config, storage, today.replace(day=1), today)


def make_handlers(
    config: AppConfig, storage: Storage, box: ReaderBox, clock: Callable[[], float] = time.time
) -> dict[str, Callable[[], list[Reply]]]:
    now_fn = shop_now if config.is_shop else rooms_now
    return {
        "hozir": lambda: now_fn(config, storage, box, clock()),
        "bugun": lambda: today_report(config, storage, clock()),
        "hafta": lambda: [Reply(week_now(config, storage, clock()))],
        "oy": lambda: [Reply(month_now(config, storage, clock()))],
    }
