"""Ogohlantirish rasmi: kadr + zona chegarasi + odamlar. Faqat Telegram'ga ketadi, diskka yozilmaydi."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from ..geometry import Box
from .config import ShopZone

PHOTO_MAX_WIDTH = 1280
_ZONE = (0, 200, 255)  # BGR: sariq-to'q sariq
_PERSON = (80, 220, 80)


def _label(canvas: np.ndarray, text: str, points: np.ndarray, thick: int) -> None:
    """Zona nomi (lotin). Kirill/emoji Hershey shriftida chiqmaydi — `?` bilan almashadi."""
    import cv2

    safe = "".join(ch if 32 <= ord(ch) < 127 else "?" for ch in text)
    x, y = int(points[:, 0].min()) + 6, int(points[:, 1].min()) + 6
    scale = max(0.6, thick * 0.35)
    (w, h), _ = cv2.getTextSize(safe, cv2.FONT_HERSHEY_SIMPLEX, scale, thick)
    cv2.rectangle(canvas, (x - 3, y - 3), (x + w + 3, y + h + 6), (0, 0, 0), -1)
    cv2.putText(canvas, safe, (x, y + h), cv2.FONT_HERSHEY_SIMPLEX, scale, _ZONE, thick, cv2.LINE_AA)


def render_alert_photo(
    image: np.ndarray, zone: ShopZone | None, boxes: Sequence[Box], extra_zones: Sequence[ShopZone] = (),
    blur: bool = False,
) -> bytes:
    import cv2

    from ..privacy import blur_heads

    canvas = blur_heads(image, boxes) if blur else image.copy()
    height, width = canvas.shape[:2]
    thick = max(2, width // 400)
    for box in boxes:
        cv2.rectangle(canvas, (int(box.x1), int(box.y1)), (int(box.x2), int(box.y2)), _PERSON, thick)
    for item in (*extra_zones, *([zone] if zone is not None else [])):
        points = np.array([[round(x * width), round(y * height)] for x, y in item.polygon], dtype=np.int32)
        cv2.polylines(canvas, [points], isClosed=True, color=_ZONE, thickness=thick + 1)
        _label(canvas, item.name, points, thick)
    if width > PHOTO_MAX_WIDTH:
        canvas = cv2.resize(canvas, (PHOTO_MAX_WIDTH, round(height * PHOTO_MAX_WIDTH / width)), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", canvas, [cv2.IMWRITE_JPEG_QUALITY, 80])
    if not ok:
        raise ValueError("JPEG kodlab bo'lmadi")
    return buf.tobytes()
