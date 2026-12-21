"""Asosiy sikl: har `sample_interval_sec` da har bir xona kadrini tahlil qilib bazaga yozadi."""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from functools import partial
from typing import Protocol

from .camera import Frame, LatestFrameReader, _default_opener
from .config import AppConfig, BadgeConfig, QualityConfig, RoomConfig
from .detector import PersonDetector
from .faces import FaceRecognizer
from .frame_analysis import (  # noqa: F401 — eski import yo'llari uchun qayta eksport
    FaceContext,
    FrameAnalysis,
    analyze_frame,
    identify_teacher,
    recognize_faces,
)
from .posture import PoseEstimator
from .storage import Storage

Publisher = Callable[[str, FrameAnalysis], None]

logger = logging.getLogger(__name__)

STALE_AFTER_SEC = 10.0
GALLERY_REFRESH_SEC = 60.0


class FrameReader(Protocol):
    room_id: str

    def start(self) -> None: ...
    def stop(self, timeout: float = ...) -> None: ...
    def latest(self) -> Frame | None: ...


def collect_once(
    rooms: Sequence[RoomConfig],
    readers: Mapping[str, FrameReader],
    detector: PersonDetector,
    storage: Storage,
    now: float,
    last_ts: Mapping[str, float],
    faces: FaceContext | None = None,
    pose: PoseEstimator | None = None,
    publish: Publisher | None = None,
    badge: BadgeConfig | None = None,
    quality: QualityConfig | None = None,
) -> tuple[dict[str, bool], dict[str, float]]:
    """Bitta aylanish. Qaytaradi: (xona -> kamera onlaynmi, xona -> oxirgi tahlil qilingan kadr vaqti).

    Allaqachon tahlil qilingan kadr qayta yozilmaydi — aks holda kamera "qotib"
    qolganda bir xil namuna ko'payib, daqiqa ulushini buzadi.
    """
    status: dict[str, bool] = {}
    processed = dict(last_ts)
    for room in rooms:
        frame = readers[room.id].latest()
        online = frame is not None and now - frame.ts <= STALE_AFTER_SEC
        status[room.id] = online
        if not online or processed.get(room.id) == frame.ts:
            continue
        processed[room.id] = frame.ts
        try:
            analysis = analyze_frame(room, frame, detector, faces, pose, badge, quality)
            sample = analysis.sample
            storage.add_presence(sample)
            if publish is not None:
                publish(room.id, analysis)
            logger.debug(
                "[%s] odamlar: %d, dars zonasida: %d%s%s%s",
                room.id, sample.persons_total, sample.persons_in_zone,
                f", tanildi: {sample.teacher} ({sample.similarity:.2f})" if sample.teacher else "",
                f", holat: {sample.posture}" if sample.posture else "",
                f", bedjik: {'BOR' if analysis.badge.present else 'yoq'} ({analysis.badge.ratio:.3f})"
                if analysis.badge else "",
            )
        except Exception:  # bitta xona xatosi boshqalarni to'xtatmasin
            logger.exception("[%s] kadrni tahlil qilishda xato", room.id)
    return status, processed


def log_status_changes(previous: Mapping[str, bool], current: Mapping[str, bool]) -> None:
    for room_id, online in current.items():
        if previous.get(room_id) != online:
            logger.info("[%s] kamera %s", room_id, "ONLAYN" if online else "OFLAYN")


def run_worker(
    config: AppConfig,
    storage: Storage,
    detector: PersonDetector,
    stop_event: threading.Event,
    reader_factory: Callable[[str, str], FrameReader] | None = None,
    clock: Callable[[], float] = time.time,
    face_engine: FaceRecognizer | None = None,
    pose: PoseEstimator | None = None,
    publish: Publisher | None = None,
    on_readers: Callable[[Mapping[str, FrameReader]], None] | None = None,
    notify: Callable[[str, bytes | None], None] | None = None,
) -> None:
    """`notify` berilsa — kamera 3 daqiqadan ko'p uzilsa va qayta ulansa xabar yuboriladi."""
    from .shop.guard import CameraHealth
    from .shop.sender import AlertSender

    if reader_factory is None:
        # Surat rejimida kamera tahlil oralig'idan tez so'ralmaydi (Wi-Fi'ni band qilmaslik uchun).
        opener = partial(_default_opener, snapshot_interval=config.sample_interval_sec)
        reader_factory = partial(LatestFrameReader, opener=opener)
    readers = {room.id: reader_factory(room.id, room.camera_url) for room in config.rooms}
    if on_readers is not None:
        on_readers(readers)  # jonli ko'rinish xom kadrlarni shu o'quvchilardan oladi
    previous: dict[str, bool] = {}
    last_ts: dict[str, float] = {}
    faces: FaceContext | None = None
    faces_loaded_at = float("-inf")
    health = CameraHealth()
    sender = AlertSender(notify) if notify is not None else None
    try:
        if sender is not None:
            sender.start()
        for reader in readers.values():
            reader.start()
        while not stop_event.is_set():
            started = clock()
            if face_engine is not None and started - faces_loaded_at >= GALLERY_REFRESH_SEC:
                # Yangi ro'yxatdan o'tgan o'qituvchi worker'ni qayta ishga tushirmasdan qo'shiladi.
                faces = FaceContext(face_engine, storage.face_gallery(), config.faces)
                faces_loaded_at = started
            status, last_ts = collect_once(
                config.rooms, readers, detector, storage, started, last_ts, faces, pose, publish,
                config.badge, config.quality,
            )
            log_status_changes(previous, status)
            previous = status
            if sender is not None:
                for room in config.rooms:
                    # Sinfda chiroq o'chishi odatiy (open_now=False) — uzilish, burilish va xiralik tekshiriladi.
                    online = status.get(room.id, False)
                    frame = readers[room.id].latest() if online else None
                    image = frame.image if frame is not None else None
                    for alert in health.observe(room, online, started, image, False):
                        sender.submit(alert)
            stop_event.wait(max(0.0, config.sample_interval_sec - (clock() - started)))
    finally:
        for reader in readers.values():
            reader.stop()
        if sender is not None:
            sender.stop()
