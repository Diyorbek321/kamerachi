"""Xabarlarni alohida oqimda yuborish: Telegram sekin bo'lsa ham kadr tahlili to'xtamaydi."""

from __future__ import annotations

import logging
import queue
import threading
from collections.abc import Callable

from .watch import Alert

logger = logging.getLogger("kamerachi.shop")

# notify(matn, rasm) yoki notify(matn, rasm, klip) — klip faqat bo'lsa uzatiladi.
Notify = Callable[..., None]
QUEUE_LIMIT = 50


def _clip_bytes(alert: Alert) -> bytes | None:
    if alert.clip is None:
        return None
    try:
        return alert.clip()
    except Exception:
        logger.exception("Ogohlantirish klipini tayyorlab bo'lmadi")
        return None


def deliver(notify: Notify, alert: Alert) -> None:
    """Klip → rasm → matn: biri o'tmasa keyingisi (xabar yo'qolmasin)."""
    clip = _clip_bytes(alert)
    if clip is not None:
        try:
            notify(alert.text, alert.photo, clip)  # type: ignore[call-arg]
            return
        except Exception:
            logger.warning("Klipli xabar o'tmadi, rasm bilan yuborilmoqda", exc_info=True)
    try:
        notify(alert.text, alert.photo)
        return
    except Exception:  # Telegram/tarmoq xatosi kuzatuvni to'xtatmasin
        if alert.photo is None:
            logger.exception("Ogohlantirishni yuborib bo'lmadi")
            return
        logger.warning("Rasmli xabar o'tmadi, matn yuborilmoqda", exc_info=True)
    try:
        notify(alert.text, None)
    except Exception:
        logger.exception("Ogohlantirishni yuborib bo'lmadi")


class AlertSender:
    def __init__(self, notify: Notify) -> None:
        self._notify = notify
        self._queue: queue.Queue[Alert | None] = queue.Queue(QUEUE_LIMIT)
        self._thread = threading.Thread(target=self._loop, name="kamerachi-alerts", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def submit(self, alert: Alert) -> None:
        logger.info("[%s/%s] %s", alert.camera_id, alert.zone_id or "-", alert.text)
        try:
            self._queue.put_nowait(alert)
        except queue.Full:
            logger.warning("Xabarlar navbati to'ldi — xabar tashlab yuborildi")

    def stop(self, timeout: float = 10.0) -> None:
        """Navbatdagi xabarlarni yuborib bo'lgach to'xtaydi."""
        if not self._thread.is_alive():
            return
        self._queue.put(None)
        self._thread.join(timeout)

    def _loop(self) -> None:
        while (alert := self._queue.get()) is not None:
            deliver(self._notify, alert)
