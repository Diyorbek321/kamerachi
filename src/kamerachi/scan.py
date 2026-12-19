"""Hikvision NVR/DVR kanallarini tekshirish: qaysi kanal ishlaydi, o'lchami qancha, qaysi xona.

Har bir ishlaydigan kanaldan surat saqlanadi — suratga qarab kanalni xonaga bog'laysiz.
Kanal raqamlash: oddiy NVR'da 1-kamera = 101 (asosiy oqim), 102 (substream).
Gibrid DVR'da IP kameralar 33 dan boshlanadi: 3301, 3401 ...
"""

from __future__ import annotations

import ipaddress
import logging
import secrets
import socket
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

import numpy as np

logger = logging.getLogger("kamerachi.scan")

IP_CHANNEL_OFFSET = 32
SCAN_TIMEOUT_MS = 5_000
# 2560 px eni (4MP) va 6 mm linza — yuz tanish uchun; kichik o'lcham faqat odam sanashga yetadi.
FACE_READY_WIDTH = 2560

Opener = Callable[[str], Any]


@dataclass(frozen=True)
class ChannelResult:
    channel: int
    stream_id: int  # URL'dagi raqam: 101, 3301 ...
    width: int
    height: int
    image: np.ndarray
    host: str = ""


def stream_url(host: str, user: str, password: str, stream_id: int, port: int = 554) -> str:
    """Parol URL-kodlanadi: "@", "#", "/" kabi belgilar manzilni buzmasin."""
    return (
        f"rtsp://{quote(user, safe='')}:{quote(password, safe='')}@{host}:{port}"
        f"/Streaming/Channels/{stream_id}"
    )


def grab(opener: Opener, url: str) -> np.ndarray | None:
    capture = opener(url)
    try:
        ok, image = capture.read() if capture.isOpened() else (False, None)
    finally:
        capture.release()
    return image if ok and image is not None else None


def scan_channels(
    opener: Opener, host: str, user: str, password: str, channels: Iterable[int], port: int = 554,
) -> tuple[ChannelResult, ...]:
    """1-kanal qaysi raqamlashda ishlasa (101 yoki 3301), qolganlari ham shu bilan tekshiriladi."""
    channels = list(channels)
    offset = 0
    if channels:
        first = channels[0]
        for candidate in (0, IP_CHANNEL_OFFSET):
            if grab(opener, stream_url(host, user, password, (first + candidate) * 100 + 1, port)) is not None:
                offset = candidate
                break
    results = []
    for channel in channels:
        stream_id = (channel + offset) * 100 + 1
        image = grab(opener, stream_url(host, user, password, stream_id, port))
        if image is None:
            logger.info("Kanal %2d: javob yo'q", channel)
            continue
        height, width = image.shape[:2]
        logger.info("Kanal %2d: %dx%d", channel, width, height)
        results.append(ChannelResult(channel, stream_id, width, height, image))
    return tuple(results)


MAX_HOSTS = 1024
PORT_CHECK_TIMEOUT_SEC = 0.7


def host_range(first: str, last: str) -> tuple[str, ...]:
    start, end = ipaddress.IPv4Address(first), ipaddress.IPv4Address(last)
    if end < start or int(end) - int(start) >= MAX_HOSTS:
        raise ValueError(f"IP oralig'i noto'g'ri yoki juda katta (ko'pi bilan {MAX_HOSTS} ta)")
    return tuple(str(ipaddress.IPv4Address(i)) for i in range(int(start), int(end) + 1))


def port_open(host: str, port: int, timeout: float = PORT_CHECK_TIMEOUT_SEC) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def scan_cameras(
    opener: Opener,
    hosts: Iterable[str],
    user: str,
    password: str,
    port: int = 554,
    is_open: Callable[[str, int], bool] = port_open,
) -> tuple[ChannelResult, ...]:
    """Har bir IP'da alohida kamera (1-kanal, asosiy oqim). Avval RTSP port tez tekshiriladi."""
    hosts = list(hosts)
    with ThreadPoolExecutor(max_workers=32) as pool:
        alive = [h for h, ok in zip(hosts, pool.map(lambda h: is_open(h, port), hosts), strict=True) if ok]
    logger.info("RTSP port ochiq qurilmalar: %d / %d", len(alive), len(hosts))
    results = []
    for number, host in enumerate(alive, start=1):
        image = grab(opener, stream_url(host, user, password, 101, port))
        if image is None:
            logger.info("%s: video olinmadi (login/parol yoki kamera emas)", host)
            continue
        height, width = image.shape[:2]
        logger.info("%s: %dx%d", host, width, height)
        results.append(ChannelResult(number, 101, width, height, image, host))
    return tuple(results)


def label_snapshot(result: ChannelResult) -> np.ndarray:
    import cv2

    canvas = result.image.copy()
    where = result.host if result.host else f"Kanal {result.channel}  ({result.stream_id})"
    text = f"{where}  {result.width}x{result.height}"
    scale = max(0.8, result.width / 1600)
    thickness = max(2, int(scale * 2))
    (tw, th), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, scale, thickness)
    cv2.rectangle(canvas, (0, 0), (tw + 20, th + 24), (0, 0, 0), -1)
    cv2.putText(canvas, text, (10, th + 12), cv2.FONT_HERSHEY_SIMPLEX, scale, (0, 255, 255), thickness)
    return canvas


def _template_url(host: str, user: str, port: int, stream_id: int, snapshot: bool) -> str:
    if snapshot:
        return f"http://{user}:${{CAM_PASSWORD}}@{host}/ISAPI/Streaming/channels/{stream_id}/picture"
    return f"rtsp://{user}:${{CAM_PASSWORD}}@{host}:{port}/Streaming/Channels/{stream_id}"


def rooms_yaml(
    results: Iterable[ChannelResult], host: str, user: str, port: int = 554, snapshot: bool = False
) -> str:
    """config.yaml dagi `rooms:` bo'limi uchun tayyor shablon. Parol o'rniga ${CAM_PASSWORD}.

    `snapshot` — video o'rniga surat (ISAPI): Wi-Fi yoki sekin tarmoq uchun.
    Har xonaga sinf kompyuteri agenti uchun tasodifiy token yoziladi.
    """
    lines = [
        "# Har bir kamera suratini (data/scan papkasida) ochib, qaysi xona ekanini aniqlang.",
        "# id: lotin harf/raqam/chiziq (masalan f2-201), name: hisobotda ko'rinadigan nom.",
        "# Kerak bo'lmagan kamerani (koridor, ko'cha) butunlay o'chiring.",
        "rooms:",
    ]
    for r in results:
        note = "" if r.width >= FACE_READY_WIDTH else "  # o'lcham kichik — yuz tanish qiyin"
        lines += [
            f"  - id: room-{r.channel:02d}",
            f'    name: "{r.host or f"Kanal {r.channel}"}"',
            f'    camera_url: "{_template_url(r.host or host, user, port, r.stream_id, snapshot)}"{note}',
            "    teacher_zone: [[0.1, 0.1], [0.9, 0.1], [0.9, 0.6], [0.1, 0.6]]   # kamerani tekshirib aniqlang",
            f'    agent_token: "{secrets.token_urlsafe(18)}"',
            "",
        ]
    return "\n".join(lines)
