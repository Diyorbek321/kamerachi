"""Do'kon rejimi sikli: har bir kameradan kadr → zonalardagi odamlar soni → baza + ogohlantirish."""

from __future__ import annotations

import dataclasses
import logging
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from functools import partial
from zoneinfo import ZoneInfo

from ..camera import ClipBuffer, LatestFrameReader, _default_opener
from ..config import AppConfig
from ..detector import PersonDetector
from ..faces import FaceRecognizer
from ..geometry import Box, anchor_point, point_in_polygon
from ..privacy import find_people
from ..storage import Storage
from ..worker import STALE_AFTER_SEC, FrameReader, log_status_changes
from .alert_photo import render_alert_photo
from .clip import build_clip
from .config import ShopCamera, ShopConfig
from .doors import DoorCounter
from .guard import AfterHoursGuard, CameraHealth
from .identify import StaffFaces, identify_staff
from .sender import AlertSender, Notify
from .watch import Alert, ShopWatcher, is_open

logger = logging.getLogger("kamerachi.shop")

GALLERY_RELOAD_SEC = 300.0



def count_zones(camera: ShopCamera, boxes: Sequence[Box], width: int, height: int) -> dict[str, int]:
    return {
        zone.id: sum(
            1 for box in boxes if point_in_polygon(anchor_point(box, width, height, zone.anchor), zone.polygon)
        )
        for zone in camera.zones
    }


def shop_collect_once(
    cameras: Sequence[ShopCamera],
    readers: Mapping[str, FrameReader],
    detector: PersonDetector,
    storage: Storage,
    watcher: ShopWatcher,
    now: float,
    last_ts: Mapping[str, float],
    staff: StaffFaces | None = None,
    guards: Guards | None = None,
    doors: Mapping[str, DoorCounter] | None = None,
) -> tuple[dict[str, bool], dict[str, float], tuple[Alert, ...]]:
    """Bitta aylanish. Qaytaradi: (kamera onlaynmi, oxirgi tahlil qilingan kadr vaqti, xabarlar)."""
    status: dict[str, bool] = {}
    processed = dict(last_ts)
    alerts: list[Alert] = []
    for camera in cameras:
        frame = readers[camera.id].latest()
        online = frame is not None and now - frame.ts <= STALE_AFTER_SEC
        status[camera.id] = online
        fresh = online and processed.get(camera.id) != frame.ts
        if guards is not None:
            health = guards.health.observe(camera, online, now, frame.image if fresh else None, guards.open_at(now))
            if fresh and guards.photos and any(a.kind in PHOTO_KINDS for a in health):
                health = _health_photos(health, camera, frame.image, guards, detector)
            alerts.extend(health)
        if not fresh:
            continue
        processed[camera.id] = frame.ts
        try:
            height, width = frame.image.shape[:2]
            boxes = detector.detect(frame.image)
            _count_doors(doors, camera.id, boxes, width, height, frame.ts, storage)
            counts = count_zones(camera, boxes, width, height)
            storage.add_zone_counts(camera.id, frame.ts, counts)
            sightings = identify_staff(camera, frame.image, counts, staff, frame.ts) if staff else ()
            if sightings:
                storage.add_sightings(sightings)
            seen = {s.zone_id: s.name for s in sightings}
            found = list(watcher.observe(camera.id, counts, frame.ts, seen))
            if guards is not None:
                intrusion = guards.after_hours.observe(camera, len(boxes), frame.ts)
                found += [intrusion] if intrusion is not None else []
                if guards.photos and any(a.kind in PHOTO_KINDS for a in found):
                    blur_boxes = find_people(detector, frame.image) if guards.blur else None
                    found = [_with_photo(a, camera, frame.image, boxes, blur_boxes) for a in found]
                found = [_with_clip(a, guards, detector) for a in found]
            alerts.extend(found)
            logger.debug("[%s] zonalar: %s", camera.id, counts)
        except Exception:  # bitta kamera xatosi boshqalarni to'xtatmasin
            logger.exception("[%s] kadrni tahlil qilishda xato", camera.id)
    return status, processed, tuple(alerts)


def _count_doors(
    doors: Mapping[str, DoorCounter] | None, camera_id: str, boxes: Sequence[Box], width: int, height: int,
    ts: float, storage: Storage,
) -> None:
    counter = (doors or {}).get(camera_id)
    if counter is None:
        return
    events = counter.update(boxes, width, height, ts)
    if events:
        storage.add_door_events([(e.camera_id, e.zone_id, e.ts, e.direction) for e in events])


def door_pass(
    cameras: Sequence[ShopCamera], readers: Mapping[str, FrameReader], detector: PersonDetector,
    storage: Storage, doors: Mapping[str, DoorCounter], now: float, last_ts: Mapping[str, float],
) -> dict[str, float]:
    """Oraliq aylanish: faqat eshik kameralari — aniqlash + kirdi/chiqdi (zona sanog'i va xabarlarsiz)."""
    processed = dict(last_ts)
    for camera in cameras:
        if camera.id not in doors:
            continue
        frame = readers[camera.id].latest()
        if frame is None or now - frame.ts > STALE_AFTER_SEC or processed.get(camera.id) == frame.ts:
            continue
        processed[camera.id] = frame.ts
        try:
            height, width = frame.image.shape[:2]
            _count_doors(doors, camera.id, detector.detect(frame.image), width, height, frame.ts, storage)
        except Exception:
            logger.exception("[%s] eshik kadrini tahlil qilishda xato", camera.id)
    return processed


# Burilgan/xira kamera: hozirgi kadr — egasi nima ko'rinayotganini darhol ko'radi.
PHOTO_KINDS = frozenset({
    "post_empty", "post_back", "queue", "after_hours", "customer_waiting", "camera_moved", "camera_blurry",
})


@dataclass(frozen=True)
class Guards:
    after_hours: AfterHoursGuard
    health: CameraHealth
    photos: bool
    blur: bool
    shop: ShopConfig
    tz: ZoneInfo
    clips: Mapping[str, ClipBuffer] = dataclasses.field(default_factory=dict)

    def open_at(self, ts: float) -> bool:
        return is_open(datetime.fromtimestamp(ts, self.tz), self.shop)


def make_guards(config: AppConfig, clips: Mapping[str, ClipBuffer] | None = None) -> Guards:
    shop = config.shop
    assert shop is not None
    return Guards(
        AfterHoursGuard(shop, config.tz), CameraHealth(), shop.alert_photos, config.privacy.blur_faces,
        shop, config.tz, dict(clips or {}),
    )


def _health_photos(
    alerts: tuple[Alert, ...], camera: ShopCamera, image, guards: Guards, detector: PersonDetector
) -> tuple[Alert, ...]:
    """Burilgan/xira kamera xabariga kadr. Odamlarni topib bo'lmasa — rasmsiz (xiralashtirilmagan yuz ketmasin)."""
    try:
        blur_boxes = find_people(detector, image) if guards.blur else None
    except Exception:
        logger.exception("[%s] xabar rasmi uchun odamlarni topib bo'lmadi — faqat matn", camera.id)
        return alerts
    return tuple(_with_photo(a, camera, image, (), blur_boxes) for a in alerts)


def _with_clip(alert: Alert, guards: Guards, detector: PersonDetector) -> Alert:
    buffer = guards.clips.get(alert.camera_id)
    if alert.kind != "after_hours" or buffer is None:
        return alert
    frames = buffer.frames()  # hozirgi holat; GIF yuborish oqimida yasaladi
    return dataclasses.replace(alert, clip=partial(
        build_clip, frames, guards.tz, detector if guards.blur else None, guards.blur
    ))


def _with_photo(alert: Alert, camera: ShopCamera, image, boxes: Sequence[Box], blur_boxes) -> Alert:
    """`blur_boxes` — None: xiralashtirmaslik; aks holda boshi piksellanadigan odamlar (past chegara)."""
    if alert.kind not in PHOTO_KINDS:
        return alert
    zone = next((z for z in camera.zones if z.id == alert.zone_id), None)
    try:
        if blur_boxes is not None:
            from ..privacy import blur_heads

            image = blur_heads(image, blur_boxes)
        return dataclasses.replace(alert, photo=render_alert_photo(image, zone, boxes))
    except Exception:  # rasm chizilmasa ham matn ketsin
        logger.exception("[%s] ogohlantirish rasmini tayyorlab bo'lmadi", camera.id)
        return alert


def run_shop_worker(
    config: AppConfig,
    storage: Storage,
    detector: PersonDetector,
    stop_event: threading.Event,
    notify: Notify,
    reader_factory: Callable[[str, str], FrameReader] | None = None,
    face_engine: FaceRecognizer | None = None,
    on_readers: Callable[[Mapping[str, FrameReader]], None] | None = None,
    clock: Callable[[], float] = time.time,
    wait: Callable[[float], object] | None = None,
) -> None:
    shop = config.shop
    if shop is None:
        raise ValueError("Do'kon rejimi uchun shop bo'limi kerak")
    clips: dict[str, ClipBuffer] = {}
    if reader_factory is None:
        opener = partial(_default_opener, snapshot_interval=config.sample_interval_sec)
        if shop.alert_clips:
            clips = {camera.id: ClipBuffer() for camera in shop.cameras}

        def reader_factory(camera_id: str, url: str) -> FrameReader:
            return LatestFrameReader(camera_id, url, opener=opener, clip=clips.get(camera_id))
    sleep = wait or stop_event.wait
    sender = AlertSender(notify)
    guards = make_guards(config, clips)
    readers = {camera.id: reader_factory(camera.id, camera.camera_url) for camera in shop.cameras}
    if on_readers is not None:
        on_readers(readers)  # Telegram /hozir shu o'quvchilardan kadr oladi
    watcher = ShopWatcher(shop, config.tz)
    previous: dict[str, bool] = {}
    last_ts: dict[str, float] = {}
    doors = {c.id: DoorCounter(c) for c in shop.cameras if any(z.kind == "door" for z in c.zones)}
    tick = min(config.sample_interval_sec, 1.0 / shop.door_fps) if doors else config.sample_interval_sec
    last_full = float("-inf")
    staff: StaffFaces | None = None
    gallery_loaded = float("-inf")
    try:
        sender.start()
        for reader in readers.values():
            reader.start()
        while not stop_event.is_set():
            started = clock()
            if started - last_full < config.sample_interval_sec:
                last_ts = door_pass(shop.cameras, readers, detector, storage, doors, started, last_ts)
                sleep(max(0.0, tick - (clock() - started)))
                continue
            last_full = started
            if face_engine is not None and started - gallery_loaded >= GALLERY_RELOAD_SEC:
                # Panel orqali qo'shilgan yangi xodim qayta ishga tushirmasdan tanila boshlaydi.
                staff = StaffFaces(face_engine, storage.face_gallery(), config.faces)
                gallery_loaded = started
            status, last_ts, alerts = shop_collect_once(
                shop.cameras, readers, detector, storage, watcher, started, last_ts, staff, guards, doors
            )
            log_status_changes(previous, status)
            previous = status
            for alert in alerts:
                sender.submit(alert)
            sleep(max(0.0, tick - (clock() - started)))
    finally:
        for reader in readers.values():
            reader.stop()
        sender.stop()
