"""Bedjik bor-yo'qligi: o'qituvchi ko'kragidagi yorqin rangli lenta/bedjik (rang bo'yicha).

Model kerak emas. Markaz bedjik lentasi uchun kiyimda kam uchraydigan rang tanlaydi
(neon-sariq, to'q sariq, yashil...), tizim gavda (yelka-tos oralig'i) ichida shu rangli
dog'ni qidiradi. Gavda ko'rinmasa — natija None (noma'lum).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .geometry import Box
from .posture import L_HIP, L_SHOULDER, R_HIP, R_SHOULDER

HsvRange = tuple[tuple[int, int, int], tuple[int, int, int]]

# OpenCV HSV: H 0..179, S/V 0..255. Qizil rang H bo'yicha ikki chekkada.
COLOR_PRESETS: dict[str, tuple[HsvRange, ...]] = {
    "yellow": (((20, 100, 100), (35, 255, 255)),),
    "orange": (((8, 120, 120), (20, 255, 255)),),
    "green": (((40, 80, 80), (85, 255, 255)),),
    "blue": (((95, 120, 80), (130, 255, 255)),),
    "pink": (((140, 80, 120), (170, 255, 255)),),
    "red": (((0, 120, 100), (8, 255, 255)), ((170, 120, 100), (179, 255, 255))),
}

MIN_KP_SCORE = 0.3
MIN_REGION_PX = 64


@dataclass(frozen=True)
class BadgeResult:
    present: bool
    ratio: float  # gavdadagi rangli piksellar ulushi
    region: tuple[int, int, int, int]  # x1, y1, x2, y2 — jonli ko'rinish uchun


def torso_region(
    box: Box, keypoints: np.ndarray | None, frame_w: int, frame_h: int
) -> tuple[int, int, int, int] | None:
    """Yelka va tos nuqtalari bo'yicha gavda; ular bo'lmasa — odam ramkasining yuqori-o'rta qismi."""
    torso = (L_SHOULDER, R_SHOULDER, L_HIP, R_HIP)
    if keypoints is not None and all(keypoints[i, 2] >= MIN_KP_SCORE for i in torso):
        xs, ys = keypoints[list(torso), 0], keypoints[list(torso), 1]
        pad = 0.1 * (xs.max() - xs.min())
        x1, y1, x2, y2 = xs.min() - pad, ys.min(), xs.max() + pad, ys.max()
    else:
        w, h = box.x2 - box.x1, box.y2 - box.y1
        x1, y1, x2, y2 = box.x1 + 0.2 * w, box.y1 + 0.2 * h, box.x2 - 0.2 * w, box.y1 + 0.6 * h
    region = (max(0, int(x1)), max(0, int(y1)), min(frame_w, int(x2)), min(frame_h, int(y2)))
    if (region[2] - region[0]) * (region[3] - region[1]) < MIN_REGION_PX:
        return None
    return region


def color_mask(bgr: np.ndarray, ranges: tuple[HsvRange, ...]) -> np.ndarray:
    import cv2

    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    masks = [cv2.inRange(hsv, np.array(low), np.array(high)) for low, high in ranges]
    return np.bitwise_or.reduce(masks) if len(masks) > 1 else masks[0]


def _largest_blob(mask: np.ndarray) -> int:
    import cv2

    count, _, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    return int(stats[1:, cv2.CC_STAT_AREA].max()) if count > 1 else 0


def detect_badge(
    image: np.ndarray,
    box: Box,
    keypoints: np.ndarray | None,
    ranges: tuple[HsvRange, ...],
    min_ratio: float,
    min_blob_px: int,
) -> BadgeResult | None:
    height, width = image.shape[:2]
    region = torso_region(box, keypoints, width, height)
    if region is None:
        return None
    x1, y1, x2, y2 = region
    mask = color_mask(image[y1:y2, x1:x2], ranges)
    ratio = float(np.count_nonzero(mask)) / mask.size
    present = ratio >= min_ratio and _largest_blob(mask) >= min_blob_px
    return BadgeResult(present=present, ratio=round(ratio, 4), region=region)
