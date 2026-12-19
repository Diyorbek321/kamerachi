"""Aniqlangan odam to'rtburchaklari va zonalar bilan ishlash.

Zona koordinatalari kadrga nisbatan normallashtirilgan (0..1), shuning uchun
kamera ruxsati (substream/mainstream) o'zgarsa ham zona to'g'ri qoladi.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Literal

Point = tuple[float, float]
Anchor = Literal["center", "bottom"]


@dataclass(frozen=True)
class Box:
    x1: float
    y1: float
    x2: float
    y2: float
    score: float


def point_in_polygon(point: Point, polygon: Sequence[Point]) -> bool:
    """Ray casting: nuqta ko'pburchak ichidami."""
    x, y = point
    inside = False
    previous = polygon[-1]
    for current in polygon:
        (xi, yi), (xj, yj) = current, previous
        if (yi > y) != (yj > y):
            x_cross = (xj - xi) * (y - yi) / (yj - yi) + xi
            if x < x_cross:
                inside = not inside
        previous = current
    return inside


def anchor_point(box: Box, frame_w: int, frame_h: int, anchor: Anchor) -> Point:
    """Odamning zonaga tegishliligini tekshiriladigan nuqtasi (normallashtirilgan).

    `center` — gavda markazi (orqa devordagi kamera uchun: oyoqlar ko'pincha
    o'quvchilar ortida qoladi). `bottom` — oyoq nuqtasi (yon/old kamera uchun).
    """
    cx = (box.x1 + box.x2) / 2 / frame_w
    y = (box.y1 + box.y2) / 2 if anchor == "center" else box.y2
    return (cx, y / frame_h)


def count_in_zone(
    boxes: Iterable[Box],
    zone: Sequence[Point],
    frame_w: int,
    frame_h: int,
    anchor: Anchor,
) -> int:
    return sum(
        1 for box in boxes if point_in_polygon(anchor_point(box, frame_w, frame_h, anchor), zone)
    )
