"""Snapshot ustiga zona va aniqlangan odamlarni chizish (zonani sozlash uchun)."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from .geometry import Anchor, Box, Point, anchor_point, point_in_polygon

ZONE_COLOR = (0, 215, 255)  # sariq (BGR)
IN_ZONE_COLOR = (0, 200, 0)
OUT_ZONE_COLOR = (255, 140, 0)


def draw_overlay(
    image: np.ndarray, zone: Sequence[Point], boxes: Sequence[Box], anchor: Anchor
) -> np.ndarray:
    """Yangi rasm qaytaradi; asl rasm o'zgarmaydi."""
    import cv2

    canvas = image.copy()
    height, width = canvas.shape[:2]
    _draw_grid(canvas, width, height)
    polygon = np.array([[int(x * width), int(y * height)] for x, y in zone], dtype=np.int32)
    cv2.polylines(canvas, [polygon], isClosed=True, color=ZONE_COLOR, thickness=3)
    for box in boxes:
        inside = point_in_polygon(anchor_point(box, width, height, anchor), zone)
        color = IN_ZONE_COLOR if inside else OUT_ZONE_COLOR
        cv2.rectangle(canvas, (int(box.x1), int(box.y1)), (int(box.x2), int(box.y2)), color, 2)
        cv2.putText(canvas, f"{box.score:.2f}", (int(box.x1), max(12, int(box.y1) - 4)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1)
    return canvas


ZONE_KIND_COLORS = {"post": (0, 215, 255), "queue": (255, 0, 255), "traffic": (255, 200, 0)}


def draw_named_zones(
    image: np.ndarray,
    zones: Sequence[tuple[str, str, Sequence[Point], Anchor]],
    boxes: Sequence[Box],
) -> np.ndarray:
    """Do'kon rejimi: bir nechta zona (nom, tur, polygon, anchor) va odamlar. Asl rasm o'zgarmaydi.

    Odam biror zonaga tushsa yashil, hech qaysi zonaga tushmasa — ko'k.
    """
    import cv2

    canvas = image.copy()
    height, width = canvas.shape[:2]
    _draw_grid(canvas, width, height)
    placed: list[tuple[int, int]] = []
    for name, kind, polygon, _ in zones:
        color = ZONE_KIND_COLORS.get(kind, ZONE_COLOR)
        points = np.array([[int(x * width), int(y * height)] for x, y in polygon], dtype=np.int32)
        cv2.polylines(canvas, [points], isClosed=True, color=color, thickness=3)
        position = _label_position(points, placed)
        placed.append(position)
        # Qora kontur — har qanday fonda o'qiladi
        cv2.putText(canvas, name, position, cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 0), 5)
        cv2.putText(canvas, name, position, cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2)
    for box in boxes:
        inside = any(
            point_in_polygon(anchor_point(box, width, height, anchor), polygon) for _, _, polygon, anchor in zones
        )
        color = IN_ZONE_COLOR if inside else OUT_ZONE_COLOR
        cv2.rectangle(canvas, (int(box.x1), int(box.y1)), (int(box.x2), int(box.y2)), color, 2)
    return canvas


LABEL_STEP_PX = 26


def _label_position(points: np.ndarray, placed: Sequence[tuple[int, int]]) -> tuple[int, int]:
    """Zona nomi uning chap-yuqori burchagiga; boshqa nom bilan ustma-ust tushsa — pastroqqa."""
    x = int(points[:, 0].min()) + 8
    y = int(points[:, 1].min()) + 40  # to'r raqamlari qatoridan pastda
    while any(abs(x - px) < 120 and abs(y - py) < LABEL_STEP_PX for px, py in placed):
        y += LABEL_STEP_PX
    return x, y


def _draw_grid(canvas: np.ndarray, width: int, height: int) -> None:
    """0.1 qadamli to'r — zona koordinatalarini ko'z bilan aniqlash uchun."""
    import cv2

    for step in range(1, 10):
        x, y = int(width * step / 10), int(height * step / 10)
        cv2.line(canvas, (x, 0), (x, height), (200, 200, 200), 1)
        cv2.line(canvas, (0, y), (width, y), (200, 200, 200), 1)
        cv2.putText(canvas, f"{step / 10:.1f}", (x + 2, 14), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (255, 255, 255), 1)
        cv2.putText(canvas, f"{step / 10:.1f}", (2, y - 2), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (255, 255, 255), 1)
