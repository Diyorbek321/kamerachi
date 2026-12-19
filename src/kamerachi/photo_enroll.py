"""Fotodan o'qituvchi yuzini enroll qilish (panel va tools/enroll_photos.py uchun umumiy).

Har rasmdan eng katta yuz olinadi, 128 o'lchamli iz hisoblanadi. Rasm saqlanmaydi.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable
from dataclasses import dataclass

import numpy as np

from .enroll import filter_consistent
from .faces import FaceBox, FaceRecognizer

logger = logging.getLogger(__name__)

# YuNet juda katta rasmda yomon ishlaydi — uzun tomonni shu qiymatga kichraytiramiz.
MAX_SIDE = 800
# Enroll uchun past chegara: fotolar qo'lda tanlangan, 3/4 burchak/hijob yuzlar ~0.7 ishonch beradi.
ENROLL_DETECTION_SCORE = 0.6
MIN_PHOTO_SAMPLES = 3


@dataclass(frozen=True)
class PhotoResult:
    label: str
    ok: bool
    note: str


def prepare(image: np.ndarray) -> np.ndarray:
    import cv2

    height, width = image.shape[:2]
    longest = max(height, width)
    if longest <= MAX_SIDE:
        return image
    scale = MAX_SIDE / longest
    return cv2.resize(image, (round(width * scale), round(height * scale)), interpolation=cv2.INTER_AREA)


MAX_PIXELS = 50_000_000  # ~50 MP: telefon fotosi sig'adi, "siqilgan bomba" sig'maydi


def declared_size(data: bytes) -> tuple[int, int] | None:
    """PNG/JPEG sarlavhasidagi o'lcham (dekodlashdan oldin). Noma'lum format — None."""
    import struct

    if data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) >= 24:
        return struct.unpack(">II", data[16:24])
    if data[:2] != b"\xff\xd8":
        return None
    i = 2
    while i + 9 < len(data):
        if data[i] != 0xFF:
            return None
        marker = data[i + 1]
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            i += 2
            continue
        seg = struct.unpack(">H", data[i + 2:i + 4])[0]
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            height, width = struct.unpack(">HH", data[i + 5:i + 9])
            return width, height
        i += 2 + seg
    return None


def decode_image(data: bytes) -> np.ndarray | None:
    import cv2

    if not data:
        return None
    size = declared_size(data)
    if size is not None and size[0] * size[1] > MAX_PIXELS:
        return None
    try:
        return cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
    except cv2.error:  # buzuq yoki juda katta (OPENCV_IO_MAX_IMAGE_PIXELS) rasm
        return None


def _largest(faces: tuple[FaceBox, ...]) -> FaceBox | None:
    return max(faces, key=lambda f: f.size) if faces else None


def embeddings_from_images(
    engine: FaceRecognizer, images: Iterable[tuple[str, np.ndarray | None]], min_face_px: float
) -> tuple[list[np.ndarray], list[PhotoResult]]:
    collected: list[np.ndarray] = []
    results: list[PhotoResult] = []
    for label, raw in images:
        if raw is None:
            results.append(PhotoResult(label, False, "rasmni o'qib bo'lmadi"))
            continue
        image = prepare(raw)  # detect va embed BIR xil (kichraytirilgan) rasmda bo'lishi shart
        face = _largest(engine.detect(image))
        if face is None:
            results.append(PhotoResult(label, False, "yuz topilmadi"))
            continue
        if face.size < min_face_px:
            results.append(PhotoResult(label, False, f"yuz kichik ({face.size:.0f} px)"))
            continue
        collected.append(engine.embed(image, face))
        results.append(PhotoResult(label, True, f"yuz {face.size:.0f} px"))
    return collected, results


def consistent_or_none(embeddings: list[np.ndarray], min_samples: int = MIN_PHOTO_SAMPLES) -> tuple[np.ndarray, ...] | None:
    """Xira / boshqa odam namunalarini chiqaradi; yetarli bo'lmasa None."""
    consistent = filter_consistent(embeddings)
    return consistent if len(consistent) >= min_samples else None
