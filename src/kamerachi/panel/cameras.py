"""Kameradan bitta toza kadr olish, tarmoqdan qidirish (fon vazifasi) va jonli holatni so'rash."""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Any

import numpy as np

logger = logging.getLogger("kamerachi.panel")

Opener = Callable[[str], Any]

# H.265 oqimining birinchi kadrlari keyframe'gacha buzuq bo'lishi mumkin — bir necha kadr o'tkazamiz.
WARMUP_FRAMES = 12
WARMUP_SEC = 3.0
PREVIEW_MAX_WIDTH = 1280
THUMB_WIDTH = 480


def default_opener(url: str) -> Any:
    from ..camera import _default_opener
    from ..scan import SCAN_TIMEOUT_MS

    return _default_opener(url, timeout_ms=SCAN_TIMEOUT_MS)


def grab_frame(
    opener: Opener, url: str, clock: Callable[[], float] = time.monotonic
) -> np.ndarray | None:
    from ..snapshot import is_snapshot_url

    capture = opener(url)
    try:
        if not capture.isOpened():
            return None
        frames = 1 if is_snapshot_url(url) else WARMUP_FRAMES
        deadline = clock() + WARMUP_SEC
        image = None
        for _ in range(frames):
            ok, frame = capture.read()
            if ok and frame is not None:
                image = frame
            elif image is None:
                return None
            if clock() > deadline:
                break
        return image
    finally:
        capture.release()


def to_jpeg(image: np.ndarray, max_width: int = PREVIEW_MAX_WIDTH, quality: int = 80) -> bytes:
    import cv2

    height, width = image.shape[:2]
    if width > max_width:
        image = cv2.resize(image, (max_width, round(height * max_width / width)), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, quality])
    if not ok:
        raise ValueError("JPEG kodlab bo'lmadi")
    return buf.tobytes()


@dataclass(frozen=True)
class FoundCamera:
    host: str
    stream_id: int
    width: int
    height: int
    jpeg: bytes = field(repr=False)


@dataclass
class ScanJob:
    """Bitta vaqtda bitta qidiruv. Natija xotirada (suratlar diskka yozilmaydi)."""

    state: str = "idle"  # idle | running | done | error
    message: str = ""
    found: tuple[FoundCamera, ...] = ()
    user: str = ""
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "state": self.state,
                "message": self.message,
                "user": self.user,
                "found": [
                    {"index": i, "host": c.host, "stream_id": c.stream_id, "width": c.width, "height": c.height}
                    for i, c in enumerate(self.found)
                ],
            }

    def image(self, index: int) -> bytes | None:
        with self._lock:
            return self.found[index].jpeg if 0 <= index < len(self.found) else None

    def start(self, work: Callable[[], tuple[FoundCamera, ...]], user: str) -> bool:
        with self._lock:
            if self.state == "running":
                return False
            self.state, self.message, self.found, self.user = "running", "Qidirilmoqda...", (), user
        threading.Thread(target=self._run, args=(work,), name="panel-scan", daemon=True).start()
        return True

    def _run(self, work: Callable[[], tuple[FoundCamera, ...]]) -> None:
        try:
            found = work()
            state = "done"
            message = f"Topildi: {len(found)} ta kamera" if found else (
                "Hech narsa topilmadi. IP oralig'i, login/parol va RTSP yoqilganini tekshiring."
            )
        except ValueError as exc:
            found, state, message = (), "error", str(exc)
        except Exception:  # noqa: BLE001 — fon oqimi yiqilmasin, xabar foydalanuvchiga
            logger.exception("Qidiruvda xato")
            found, state, message = (), "error", "Qidiruvda kutilmagan xato (logga qarang)"
        with self._lock:
            self.found, self.state, self.message = found, state, message


def scan_work(
    opener: Opener, mode: str, user: str, password: str, *, ip_from: str = "", ip_to: str = "",
    host: str = "", channels: str = "1-16", port: int = 554,
) -> Callable[[], tuple[FoundCamera, ...]]:
    from ..scan import host_range, scan_cameras, scan_channels

    def work() -> tuple[FoundCamera, ...]:
        if mode == "nvr":
            first, _, last = channels.partition("-")
            start, end = int(first), int(last or first)
            if not 1 <= start <= end <= 256:
                raise ValueError("Kanallar: masalan 1-16")
            results = scan_channels(opener, host, user, password, range(start, end + 1), port)
            results = tuple(replace(r, host=host) for r in results)
        else:
            results = scan_cameras(opener, host_range(ip_from, ip_to), user, password, port)
        return tuple(
            FoundCamera(r.host, r.stream_id, r.width, r.height, to_jpeg(r.image, THUMB_WIDTH, 75)) for r in results
        )

    return work


def live_status(host: str, port: int, token: str | None, get: Callable[..., Any] | None = None) -> list[dict]:
    """Ishlayotgan xizmatning jonli holati (kamera onlaynmi, o'qituvchi). Xizmat o'chiq bo'lsa — []."""
    import httpx

    target = "127.0.0.1" if host in ("0.0.0.0", "::", "") else host
    params = {"token": token} if token else {}
    try:
        response = (get or httpx.get)(f"http://{target}:{port}/status.json", params=params, timeout=1.5)
        response.raise_for_status()
        data = response.json()
    except (httpx.HTTPError, ValueError):
        return []
    return data if isinstance(data, list) else []
