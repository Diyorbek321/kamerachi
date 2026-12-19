"""Tashqariga (Telegram) ketadigan rasmlarda odamlar boshini piksellash.

Yuz detektori keng burchakli kamerada kichik/yon yuzlarni o'tkazib yuboradi, shuning uchun
odam detektori ramkasining yuqori qismi (bosh) xiralashtiriladi — model kerak emas, ishonchliroq.
Asl kadr o'zgarmaydi: yangi nusxa qaytadi.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from .geometry import Box

HEAD_SHARE = 0.3  # odam ramkasi balandligining yuqori qismi
HEAD_MAX_ASPECT = 1.2  # bosh balandligi ramka enining shuncha baravaridan oshmaydi (o'tirgan/kesilgan odam)
PAD = 0.15
BLOCKS = 6  # bosh shuncha katakka piksellanadi — yuz tanib bo'lmaydi
# Xiralashtirish uchun past chegara: real sinf kadrida 0.45 da 13 kishidan 5 tasi, 0.15 da 12 tasi topildi.
# Ortiqcha joy xiralashsa zarari yo'q, ochiq qolgan yuz esa xavfli.
BLUR_SCORE = 0.15


def find_people(detector, image: np.ndarray) -> tuple[Box, ...]:  # noqa: ANN001 — PersonDetector
    try:
        return tuple(detector.detect(image, score_threshold=BLUR_SCORE))
    except TypeError:  # chegarani qabul qilmaydigan detektor (testlardagi soxta)
        return tuple(detector.detect(image))


def head_region(box: Box, width: int, height: int) -> tuple[int, int, int, int]:
    box_w, box_h = box.x2 - box.x1, box.y2 - box.y1
    head_h = min(box_h * HEAD_SHARE, box_w * HEAD_MAX_ASPECT)
    pad_x, pad_y = box_w * PAD, head_h * PAD
    x1 = max(0, int(box.x1 - pad_x))
    x2 = min(width, int(box.x2 + pad_x))
    y1 = max(0, int(box.y1 - pad_y))
    y2 = min(height, int(box.y1 + head_h + pad_y))
    return x1, y1, x2, y2


def blur_heads(image: np.ndarray, boxes: Sequence[Box]) -> np.ndarray:
    import cv2

    result = image.copy()
    height, width = result.shape[:2]
    for box in boxes:
        x1, y1, x2, y2 = head_region(box, width, height)
        if x2 - x1 < 2 or y2 - y1 < 2:
            continue
        patch = result[y1:y2, x1:x2]
        small = cv2.resize(patch, (BLOCKS, max(1, round(BLOCKS * (y2 - y1) / (x2 - x1)))), interpolation=cv2.INTER_AREA)
        result[y1:y2, x1:x2] = cv2.resize(small, (x2 - x1, y2 - y1), interpolation=cv2.INTER_NEAREST)
    return result
