"""O'qituvchini ro'yxatdan o'tkazish: kameradan bir nechta yuz namunasi yig'ish.

Rasm saqlanmaydi — faqat 128 o'lchamli raqamli iz (embedding).
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable, Sequence

import numpy as np

from .faces import FaceBox, FaceRecognizer, normalize

logger = logging.getLogger(__name__)

MIN_CONSISTENCY = 0.5
MIN_SAMPLES = 5


class EnrollError(RuntimeError):
    """Yetarli sifatli yuz namunasi yig'ilmadi."""


def collect_embeddings(
    read_frame: Callable[[], np.ndarray | None],
    engine: FaceRecognizer,
    samples: int,
    timeout_sec: float,
    interval_sec: float = 0.5,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
    min_face_px: float = 0,
) -> tuple[np.ndarray, ...]:
    """Kadrda aynan BITTA yetarlicha katta yuz bo'lgan holatlardan namuna oladi."""
    collected: list[np.ndarray] = []
    deadline = clock() + timeout_sec
    last_hint = ""
    while len(collected) < samples and clock() < deadline:
        frame = read_frame()
        faces = engine.detect(frame) if frame is not None else ()
        if len(faces) == 1 and faces[0].size >= min_face_px:
            collected.append(engine.embed(frame, faces[0]))
            logger.info("Namuna %d/%d", len(collected), samples)
            sleep(interval_sec)
            continue
        hint = _hint(faces, min_face_px)
        if hint != last_hint:
            logger.info(hint)
            last_hint = hint
        sleep(0.1)
    return tuple(collected)


def _hint(faces: Sequence[FaceBox], min_face_px: float) -> str:
    if not faces:
        return "Yuz topilmadi — kameraga to'g'ri qarang, yorug'roq joyga o'ting"
    if len(faces) > 1:
        return "Kadrda bir nechta yuz — yolg'iz turing"
    return f"Yuz juda kichik ({faces[0].size:.0f} px < {min_face_px:.0f}) — kameraga yaqinroq keling"


def filter_consistent(embeddings: Sequence[np.ndarray], min_similarity: float = MIN_CONSISTENCY) -> tuple[np.ndarray, ...]:
    """O'rtacha yuzdan keskin farq qiladigan (xira, boshqa odam) namunalarni chiqarib tashlaydi."""
    if not embeddings:
        return ()
    center = normalize(np.mean(np.stack(embeddings), axis=0))
    return tuple(e for e in embeddings if float(e @ center) >= min_similarity)


def enroll_embeddings(embeddings: Sequence[np.ndarray]) -> tuple[np.ndarray, ...]:
    consistent = filter_consistent(embeddings)
    if len(consistent) < MIN_SAMPLES:
        raise EnrollError(
            f"Sifatli namuna yetarli emas ({len(consistent)}/{MIN_SAMPLES}). "
            "Yorug'roq joyda, kameraga to'g'ri qarab qayta urinib ko'ring."
        )
    return consistent
