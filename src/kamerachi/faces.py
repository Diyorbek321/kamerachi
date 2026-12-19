"""Yuz topish (YuNet) va tanish (SFace) — OpenCV Zoo modellari (MIT / Apache-2.0, tijoratda erkin).

Ikki bosqichli API ataylab: avval faqat yuzlar topiladi (`detect`), so'ng
worker faqat dars zonasidagi yuzlar uchun `embed` chaqiradi. Shunday qilib
o'quvchilarning yuzi hech qachon raqamli izga aylantirilmaydi.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import numpy as np

from .config import FacesConfig

EMBEDDING_SIZE = 128
DETECTOR_URL = (
    "https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/"
    "face_detection_yunet/face_detection_yunet_2023mar.onnx"
)
RECOGNIZER_URL = (
    "https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/"
    "face_recognition_sface/face_recognition_sface_2021dec.onnx"
)


class FaceError(RuntimeError):
    """Yuz modellari yuklanmadi."""


@dataclass(frozen=True)
class FaceBox:
    x: float
    y: float
    w: float
    h: float
    score: float
    raw: tuple[float, ...]  # YuNet qatori (5 ta nuqta bilan) — alignCrop uchun

    @property
    def center(self) -> tuple[float, float]:
        return (self.x + self.w / 2, self.y + self.h / 2)

    @property
    def size(self) -> float:
        return min(self.w, self.h)


@dataclass(frozen=True)
class Match:
    name: str
    similarity: float


class FaceRecognizer(Protocol):
    def detect(self, frame: np.ndarray) -> tuple[FaceBox, ...]: ...
    def embed(self, frame: np.ndarray, face: FaceBox) -> np.ndarray: ...


def normalize(vector: np.ndarray) -> np.ndarray:
    flat = np.asarray(vector, dtype=np.float32).ravel()
    norm = float(np.linalg.norm(flat))
    return flat / norm if norm > 0 else flat


def nearest(embedding: np.ndarray, gallery: Mapping[str, np.ndarray]) -> tuple[str, float] | None:
    """Chegarasiz eng yaqin o'qituvchi — faqat diagnostika uchun (nega tanilmadi?)."""
    vector = normalize(embedding)
    scored = [(float(np.max(samples @ vector)), name) for name, samples in gallery.items() if len(samples)]
    if not scored:
        return None
    similarity, name = max(scored)
    return name, similarity


def best_match(
    embedding: np.ndarray,
    gallery: Mapping[str, np.ndarray],
    threshold: float,
    margin: float,
) -> Match | None:
    """Eng o'xshash o'qituvchi. Ishonchsiz (chegaradan past yoki ikkinchisiga juda yaqin) bo'lsa — None.

    `gallery[name]` — (k, 128) normallashtirilgan namunalar; o'xshashlik — kosinus.
    """
    vector = normalize(embedding)
    scores = sorted(
        ((float(np.max(samples @ vector)), name) for name, samples in gallery.items() if len(samples)),
        reverse=True,
    )
    if not scores:
        return None
    best, name = scores[0]
    second = scores[1][0] if len(scores) > 1 else -1.0
    if best < threshold or best - second < margin:
        return None
    return Match(name=name, similarity=best)


class OpenCvFaceEngine:
    def __init__(self, config: FacesConfig) -> None:
        for path in (config.detector_model, config.recognizer_model):
            if not Path(path).is_file():
                raise FaceError(
                    f"Yuz modeli topilmadi: {path}. Avval `kamerachi download-model` ni ishga tushiring."
                )
        import cv2

        self._detector = cv2.FaceDetectorYN.create(
            str(config.detector_model), "", (320, 320), config.detection_score, 0.3, 50
        )
        self._recognizer = cv2.FaceRecognizerSF.create(str(config.recognizer_model), "")

    def detect(self, frame: np.ndarray) -> tuple[FaceBox, ...]:
        height, width = frame.shape[:2]
        self._detector.setInputSize((width, height))
        _, rows = self._detector.detect(frame)
        if rows is None:
            return ()
        # O'lcham bo'yicha filtr chaqiruvchida — diagnostika uchun kichik yuzlar ham ko'rinsin.
        return tuple(
            FaceBox(float(r[0]), float(r[1]), float(r[2]), float(r[3]), float(r[-1]), tuple(map(float, r)))
            for r in rows
        )

    def embed(self, frame: np.ndarray, face: FaceBox) -> np.ndarray:
        row = np.asarray(face.raw, dtype=np.float32)
        aligned = self._recognizer.alignCrop(frame, row)
        return normalize(self._recognizer.feature(aligned))
