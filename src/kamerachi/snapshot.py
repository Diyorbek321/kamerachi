"""Hikvision ISAPI surat rejimi: video oqimi o'rniga har N soniyada bitta JPEG.

Wi-Fi yoki sekin tarmoq uchun: 4MP asosiy oqim ~4–8 Mbit/s doimiy, surat esa 5 soniyada
bir marta ~0.3–0.8 MB (~0.5–1 Mbit/s). O'lcham to'liq (yuz tanish uchun yetadi), kamera
videosi doimiy dekodlanmaydi — monoblok CPU'si ham tejaladi.

Manzil: http://LOGIN:PAROL@IP/ISAPI/Streaming/channels/101/picture  (kamera yoki NVR kanali)
Kirish — HTTP Digest (Hikvision standarti).
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from typing import Any
from urllib.parse import unquote, urlsplit, urlunsplit

import httpx
import numpy as np

logger = logging.getLogger(__name__)

SNAPSHOT_PATH_MARK = "/isapi/streaming/channels/"


def is_snapshot_url(url: str) -> bool:
    lower = url.lower()
    return lower.startswith(("http://", "https://")) and SNAPSHOT_PATH_MARK in lower and lower.endswith("/picture")


def split_credentials(url: str) -> tuple[str, str, str]:
    """URL'dan login/parolni ajratadi: (toza URL, login, parol). Parol URL-kodlangan bo'lishi mumkin."""
    parts = urlsplit(url)
    host = parts.hostname or ""
    netloc = f"[{host}]" if ":" in host else host
    if parts.port:
        netloc += f":{parts.port}"
    clean = urlunsplit((parts.scheme, netloc, parts.path, parts.query, ""))
    return clean, unquote(parts.username or ""), unquote(parts.password or "")


def snapshot_url(host: str, user: str, password: str, stream_id: int) -> str:
    from urllib.parse import quote

    return f"http://{quote(user, safe='')}:{quote(password, safe='')}@{host}/ISAPI/Streaming/channels/{stream_id}/picture"


class SnapshotCapture:
    """`cv2.VideoCapture` ga o'xshash: isOpened / read / release. read() `interval` dan tez so'ramaydi."""

    def __init__(
        self,
        url: str,
        interval: float,
        timeout: float = 10.0,
        client: httpx.Client | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._url, user, password = split_credentials(url)
        self._client = client or httpx.Client(
            auth=httpx.DigestAuth(user, password) if user else None, timeout=timeout
        )
        self._interval = interval
        self._clock = clock
        self._sleep = sleep
        self._pending: np.ndarray | None = None
        self._probed = False
        self._last = float("-inf")

    def _fetch(self) -> np.ndarray | None:
        import cv2

        try:
            response = self._client.get(self._url)
        except httpx.HTTPError as exc:
            logger.warning("Surat olinmadi (%s): %s", self._url, type(exc).__name__)
            return None
        finally:
            self._last = self._clock()
        if response.status_code == 401:
            logger.warning("Surat: login/parol noto'g'ri (%s)", self._url)
            return None
        if response.status_code != 200:
            logger.warning("Surat: HTTP %d (%s)", response.status_code, self._url)
            return None
        image = cv2.imdecode(np.frombuffer(response.content, np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            logger.warning("Surat: JPEG emas (%s)", self._url)
        return image

    def isOpened(self) -> bool:  # noqa: N802 — cv2 bilan bir xil nom
        if not self._probed:
            self._probed = True
            self._pending = self._fetch()
            return self._pending is not None
        return True

    def read(self) -> tuple[bool, Any]:
        if self._pending is not None:
            image, self._pending = self._pending, None
            return True, image
        wait = self._interval - (self._clock() - self._last)
        if wait > 0:
            self._sleep(wait)
        image = self._fetch()
        return image is not None, image

    def release(self) -> None:
        self._client.close()
