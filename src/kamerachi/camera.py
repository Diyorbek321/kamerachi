"""Kameradan kadr olish: alohida oqimda doim eng so'nggi kadrni ushlab turadi.

RTSP oqimini sekin o'qisak, bufer to'lib, eski kadrlar keladi. Shuning uchun
oqim uzluksiz o'qiladi va tahlilchi faqat eng oxirgisini oladi.
Uzilish bo'lsa — eksponensial kutish bilan qayta ulanadi.
"""

from __future__ import annotations

import logging
import os
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import numpy as np

# Hikvision RTSP UDP orqali kadr yo'qotadi — TCP barqarorroq.
os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp")

logger = logging.getLogger(__name__)

_LIVE_PREFIXES = ("rtsp://", "rtsps://", "http://", "https://")
FILE_PLAYBACK_FPS = 10.0
# Yarim uzilgan TCP ulanishda read() abadiy osilib qolmasin.
OPEN_TIMEOUT_MS = 10_000
READ_TIMEOUT_MS = 10_000


@dataclass(frozen=True)
class Frame:
    image: np.ndarray
    ts: float


def mask_url(url: str) -> str:
    """Logga yozish uchun parolni yashiradi.

    Parolda "@" yoki "/" bo'lishi mumkin, shuning uchun oxirgi "@" gacha bo'lgan
    hamma narsa foydalanuvchi ma'lumoti hisoblanadi. Query (?password=...) ham yashiriladi.
    """
    scheme, sep, rest = url.partition("://")
    if not sep:
        return url
    userinfo, at, host_part = rest.rpartition("@")
    if at:
        rest = f"{userinfo.split(':', 1)[0]}:***@{host_part}"
    base, query_sep, _ = rest.partition("?")
    return f"{scheme}://{base}" + ("?***" if query_sep else "")


def is_webcam(url: str) -> bool:
    """"0", "1" ... — kompyuterga ulangan veb-kamera raqami (sinov uchun)."""
    return url.isdigit()


def is_live_stream(url: str) -> bool:
    return is_webcam(url) or url.lower().startswith(_LIVE_PREFIXES)


def backoff_delay(attempt: int, base: float = 1.0, cap: float = 60.0) -> float:
    return min(cap, base * (2 ** max(0, attempt)))


DEFAULT_SNAPSHOT_INTERVAL_SEC = 1.0


def _default_opener(
    url: str, timeout_ms: int = OPEN_TIMEOUT_MS, snapshot_interval: float = DEFAULT_SNAPSHOT_INTERVAL_SEC
) -> Any:
    import cv2

    from .snapshot import SnapshotCapture, is_snapshot_url

    if is_snapshot_url(url):
        return SnapshotCapture(url, snapshot_interval, timeout=timeout_ms / 1000)
    if url.startswith("demo://"):
        from .demo.scene import DemoCapture, layout_of

        layout = layout_of(url)
        if layout is not None:
            return DemoCapture(layout)
    if is_webcam(url):
        return cv2.VideoCapture(int(url))
    params = [
        cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, timeout_ms,
        cv2.CAP_PROP_READ_TIMEOUT_MSEC, max(timeout_ms, READ_TIMEOUT_MS),
    ]
    return cv2.VideoCapture(url, cv2.CAP_FFMPEG, params)


def _safe_release(capture: Any) -> None:
    try:
        capture.release()
    except Exception:  # release xatosi qayta ulanishga to'sqinlik qilmasin
        logger.debug("capture.release() xatosi", exc_info=True)


class ClipBuffer:
    """Oxirgi `seconds` soniya kichraytirilgan kadrlar (ogohlantirish klipi uchun). Thread-safe."""

    def __init__(self, seconds: float = 10.0, fps: float = 3.0, width: int = 480) -> None:
        from collections import deque

        self._interval = 1.0 / fps
        self._width = width
        self._frames: deque[Frame] = deque(maxlen=max(1, int(seconds * fps)))
        self._lock = threading.Lock()
        self._last_ts = float("-inf")

    def add(self, image: Any, ts: float) -> None:
        if ts - self._last_ts < self._interval:
            return
        import cv2

        height, width = image.shape[:2]
        if width > self._width:
            image = cv2.resize(image, (self._width, round(height * self._width / width)), interpolation=cv2.INTER_AREA)
        else:
            image = image.copy()
        with self._lock:
            self._frames.append(Frame(image=image, ts=ts))
            self._last_ts = ts

    def frames(self) -> tuple[Frame, ...]:
        with self._lock:
            return tuple(self._frames)


class LatestFrameReader:
    def __init__(
        self,
        room_id: str,
        url: str,
        opener: Callable[[str], Any] = _default_opener,
        clock: Callable[[], float] = time.time,
        clip: ClipBuffer | None = None,
    ) -> None:
        self.room_id = room_id
        self._url = url
        self._opener = opener
        self._clock = clock
        self._clip = clip
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._latest: Frame | None = None
        self._thread: threading.Thread | None = None
        # Video fayl (demo) real vaqt tezligida o'qiladi, aks holda bir zumda tugaydi.
        self._pacing = 0.0 if is_live_stream(url) else 1.0 / FILE_PLAYBACK_FPS

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name=f"cam-{self.room_id}", daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 5.0) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout)

    def latest(self) -> Frame | None:
        with self._lock:
            return self._latest

    def _run(self) -> None:
        attempt = 0
        while not self._stop.is_set():
            got_frames = self._connect_once()
            if self._stop.is_set():
                return
            # Kadr kelgan bo'lsa — tez qayta ulanish; kelmagan bo'lsa — kutish o'sib boradi.
            # (Ulanib, lekin kadr bermaydigan kamera "qaynoq sikl"ga tushirmasin.)
            attempt = 0 if got_frames else attempt
            delay = backoff_delay(attempt)
            attempt = attempt if got_frames else attempt + 1
            logger.warning(
                "[%s] %s, %.0f s dan keyin qayta ulanish",
                self.room_id, mask_url(self._url), delay,
            )
            self._stop.wait(delay)

    def _connect_once(self) -> bool:
        """Bitta ulanish sessiyasi. Qaytaradi: kamida bitta kadr olindimi."""
        capture = None
        try:
            capture = self._opener(self._url)
            if not capture.isOpened():
                logger.warning("[%s] kameraga ulanib bo'lmadi", self.room_id)
                return False
            logger.info("[%s] kameraga ulandi", self.room_id)
            return self._read_loop(capture)
        except Exception:  # cv2/FFmpeg xatosi oqimni butunlay o'ldirmasin
            logger.exception("[%s] kamera oqimida kutilmagan xato", self.room_id)
            return False
        finally:
            if capture is not None:
                _safe_release(capture)

    def _read_loop(self, capture: Any) -> bool:
        got_frames = False
        while not self._stop.is_set():
            ok, image = capture.read()
            if not ok or image is None:
                logger.warning("[%s] oqim uzildi", self.room_id)
                return got_frames
            got_frames = True
            frame = Frame(image=image, ts=self._clock())
            with self._lock:
                self._latest = frame
            if self._clip is not None:
                try:
                    self._clip.add(image, frame.ts)
                except Exception:  # klip — qo'shimcha; asosiy kadr oqimini to'xtatmasin
                    logger.exception("[%s] klip buferiga yozib bo'lmadi", self.room_id)
                    self._clip = None
            if self._pacing:
                self._stop.wait(self._pacing)
        return got_frames
