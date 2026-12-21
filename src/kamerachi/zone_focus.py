"""Aniq zona tahlili: dars zonasini asl o'lchamda kesib, detektorga alohida beradi.

Detektor kadrni 640 px ga kichraytiradi — 2560 px kadrda uzoqdagi odam 4 marta
kichrayib, ko'rinmay qoladi. Zona kadrning bir qismi bo'lsa, uni kesib berish
o'sha joydagi odamni 2–3 marta kattaroq ko'rsatadi. Butun kadr ham tahlil
qilinadi (umumiy odamlar soni uchun), keyin ikkala natija birlashtiriladi.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from .detector import PersonDetector, nms
from .geometry import Box, Point

Rect = tuple[int, int, int, int]

MERGE_IOU = 0.45
EDGE_PX = 2  # bo'lak chetiga shuncha yaqin quti — odam kesilgan deb hisoblanadi
CONTAIN_RATIO = 0.7  # kichik qutining shuncha qismi kattasi ichida — bitta odam
MIN_SIDE_PX = 32  # bundan tor bo'lak detektorga yaroqsiz
MAX_ASPECT = 20


def zone_rect(zone: Sequence[Point], width: int, height: int, margin: float, max_area: float) -> Rect | None:
    """Zona atrofidagi to'rtburchak (piksel). Zona kadrning `max_area` ulushidan katta bo'lsa — None (foydasi yo'q)."""
    xs = [x for x, _ in zone]
    ys = [y for _, y in zone]
    left, right, top, bottom = min(xs), max(xs), min(ys), max(ys)
    pad_x, pad_y = (right - left) * margin, (bottom - top) * margin
    x1 = max(0, round((left - pad_x) * width))
    y1 = max(0, round((top - pad_y) * height))
    x2 = min(width, round((right + pad_x) * width))
    y2 = min(height, round((bottom + pad_y) * height))
    side_w, side_h = x2 - x1, y2 - y1
    if min(side_w, side_h) < MIN_SIDE_PX or max(side_w, side_h) > MAX_ASPECT * min(side_w, side_h):
        return None
    if (x2 - x1) * (y2 - y1) > max_area * width * height:
        return None
    return (x1, y1, x2, y2)


def _cut_by_edge(box: Box, rect: Rect, width: int, height: int) -> bool:
    """Quti bo'lakning ichki chetiga tegsa (kadr cheti emas) — odamning faqat bir qismi ko'ringan."""
    x1, y1, x2, y2 = rect
    return (
        (x1 > 0 and box.x1 - x1 <= EDGE_PX)
        or (y1 > 0 and box.y1 - y1 <= EDGE_PX)
        or (x2 < width and x2 - box.x2 <= EDGE_PX)
        or (y2 < height and y2 - box.y2 <= EDGE_PX)
    )


def _contained(a: Box, b: Box) -> bool:
    """Kichikroq qutining katta qismi ikkinchisi ichida (IoU past bo'lsa ham — bitta odam)."""
    width = min(a.x2, b.x2) - max(a.x1, b.x1)
    height = min(a.y2, b.y2) - max(a.y1, b.y1)
    if width <= 0 or height <= 0:
        return False
    smaller = min((a.x2 - a.x1) * (a.y2 - a.y1), (b.x2 - b.x1) * (b.y2 - b.y1))
    return smaller > 0 and width * height / smaller >= CONTAIN_RATIO


def merge_boxes(
    full: Sequence[Box], crop: Sequence[Box], rect: Rect, width: int, height: int
) -> tuple[Box, ...]:
    """Ikkala natijani birlashtiradi: bir odam ikki marta sanalmaydi, ishonchliroq quti qoladi."""
    whole = [box for box in crop if not _cut_by_edge(box, rect, width, height)]
    # Bir odamning keng (butun kadr) va tor (bo'lak) qutisi — ishonchlirog'i qoladi.
    kept_full = [f for f in full if not any(_contained(f, c) and c.score >= f.score for c in whole)]
    kept_crop = [c for c in whole if not any(_contained(c, f) and f.score > c.score for f in kept_full)]
    boxes = [*kept_full, *kept_crop]
    if not boxes:
        return ()
    coords = np.array([[b.x1, b.y1, b.x2, b.y2] for b in boxes], dtype=np.float32)
    scores = np.array([b.score for b in boxes], dtype=np.float32)
    return tuple(boxes[i] for i in nms(coords, scores, MERGE_IOU))


def detect_focused(
    detector: PersonDetector, image: np.ndarray, zone: Sequence[Point], margin: float, max_area: float
) -> tuple[Box, ...]:
    full = tuple(detector.detect(image))
    height, width = image.shape[:2]
    rect = zone_rect(zone, width, height, margin, max_area)
    if rect is None:
        return full
    x1, y1, x2, y2 = rect
    crop = detector.detect(np.ascontiguousarray(image[y1:y2, x1:x2]))
    shifted = tuple(Box(b.x1 + x1, b.y1 + y1, b.x2 + x1, b.y2 + y1, b.score) for b in crop)
    return merge_boxes(full, shifted, rect, width, height)
