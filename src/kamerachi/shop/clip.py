"""Ogohlantirish klipi: oxirgi ~10 soniya → animatsiyali GIF (Telegram uni videoga aylantiradi).

OpenCV pip paketida H.264 yozuvchi yo'q; GIF esa qo'shimcha kutubxonasiz yoziladi (OpenCV ≥ 4.12).
Klip faqat Telegram'ga ketadi, diskka yozilmaydi.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from datetime import datetime
from zoneinfo import ZoneInfo

from ..camera import Frame
from ..privacy import blur_heads, find_people

logger = logging.getLogger("kamerachi.shop")

MIN_FRAMES = 3
DETECT_EVERY = 2  # xiralashtirish uchun har 2-kadrda aniqlash; oradagisi qo'shnining ramkasini oladi
MAX_GIF_BYTES = 15 * 1024 * 1024


def build_clip(frames: Sequence[Frame], tz: ZoneInfo, detector=None, blur: bool = True) -> bytes | None:  # noqa: ANN001
    """GIF baytlari yoki None (kadr kam / xiralashtirib bo'lmadi / OpenCV GIF bilmaydi)."""
    import cv2

    if len(frames) < MIN_FRAMES:
        return None
    if blur and detector is None:
        return None  # xiralashtirilmagan klip yuborilmaydi
    if not hasattr(cv2, "imencodeanimation"):
        logger.warning("OpenCV versiyasi GIF yozolmaydi — klip o'rniga rasm yuboriladi")
        return None
    images = []
    boxes: tuple = ()
    for index, frame in enumerate(frames):
        image = frame.image
        if blur:
            if index % DETECT_EVERY == 0:
                boxes = find_people(detector, image)
            image = blur_heads(image, boxes)
        else:
            image = image.copy()
        stamp = f"{datetime.fromtimestamp(frame.ts, tz):%H:%M:%S}"
        cv2.putText(image, stamp, (8, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 0), 4, cv2.LINE_AA)
        cv2.putText(image, stamp, (8, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2, cv2.LINE_AA)
        images.append(image)
    durations = [
        max(100, min(2000, int((b.ts - a.ts) * 1000))) for a, b in zip(frames, frames[1:], strict=False)
    ]
    animation = cv2.Animation()
    animation.frames = images
    animation.durations = [*durations, durations[-1] if durations else 300]
    animation.loop_count = 0
    ok, buf = cv2.imencodeanimation(".gif", animation)
    if not ok:
        logger.warning("Klipni GIF qilib bo'lmadi")
        return None
    data = buf.tobytes()
    if len(data) > MAX_GIF_BYTES:
        logger.warning("Klip juda katta (%.1f MB) — rasm yuboriladi", len(data) / 1e6)
        return None
    return data
