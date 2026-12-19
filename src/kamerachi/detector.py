"""Odam aniqlash: YOLOX ONNX modeli (Apache-2.0 — tijoratda erkin ishlatiladi).

Model: https://github.com/Megvii-BaseDetection/YOLOX (yolox_s.onnx).
GPU bo'lsa CUDA, bo'lmasa CPU ishlatiladi.
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

import numpy as np

from .config import DetectorConfig
from .geometry import Box

STRIDES = (8, 16, 32)
PAD_VALUE = 114
PERSON_CLASS_INDEX = 0  # COCO: 0 = person


class DetectorError(RuntimeError):
    """Model yuklanmadi yoki ishlamadi."""


class PersonDetector(Protocol):
    def detect(self, frame: np.ndarray) -> tuple[Box, ...]: ...


def preprocess(image: np.ndarray, size: int) -> tuple[np.ndarray, float]:
    """YOLOX formatidagi kirish: letterbox (114 bilan to'ldirish), BGR, 0..255, NCHW."""
    import cv2

    height, width = image.shape[:2]
    ratio = min(size / height, size / width)
    new_w, new_h = int(width * ratio), int(height * ratio)
    resized = cv2.resize(image, (new_w, new_h), interpolation=cv2.INTER_LINEAR)
    padded = np.full((size, size, 3), PAD_VALUE, dtype=np.uint8)
    padded[:new_h, :new_w] = resized
    tensor = np.ascontiguousarray(padded.transpose(2, 0, 1)[None], dtype=np.float32)
    return tensor, ratio


def _grids(size: int) -> tuple[np.ndarray, np.ndarray]:
    grids, strides = [], []
    for stride in STRIDES:
        cells = size // stride
        xv, yv = np.meshgrid(np.arange(cells), np.arange(cells))
        grids.append(np.stack((xv, yv), axis=2).reshape(-1, 2))
        strides.append(np.full((cells * cells, 1), stride))
    return (
        np.concatenate(grids).astype(np.float32),
        np.concatenate(strides).astype(np.float32),
    )


def decode_yolox(raw: np.ndarray, size: int) -> np.ndarray:
    """Model chiqishini (cx, cy, w, h, obj, cls...) piksel koordinatalariga o'giradi."""
    preds = raw[0] if raw.ndim == 3 else raw
    grids, strides = _grids(size)
    if preds.shape[0] != grids.shape[0]:
        raise DetectorError(
            f"Model chiqishi kutilgan o'lchamda emas: {preds.shape[0]} != {grids.shape[0]}"
        )
    xy = (preds[:, :2] + grids) * strides
    wh = np.exp(preds[:, 2:4]) * strides
    return np.concatenate([xy, wh, preds[:, 4:]], axis=1)


def nms(boxes: np.ndarray, scores: np.ndarray, threshold: float) -> list[int]:
    """Bir-birini qoplagan to'rtburchaklardan eng ishonchlisini qoldiradi."""
    areas = (boxes[:, 2] - boxes[:, 0]) * (boxes[:, 3] - boxes[:, 1])
    order = scores.argsort()[::-1]
    keep: list[int] = []
    while order.size:
        best, rest = order[0], order[1:]
        keep.append(int(best))
        xx1 = np.maximum(boxes[best, 0], boxes[rest, 0])
        yy1 = np.maximum(boxes[best, 1], boxes[rest, 1])
        xx2 = np.minimum(boxes[best, 2], boxes[rest, 2])
        yy2 = np.minimum(boxes[best, 3], boxes[rest, 3])
        inter = np.clip(xx2 - xx1, 0, None) * np.clip(yy2 - yy1, 0, None)
        iou = inter / (areas[best] + areas[rest] - inter + 1e-9)
        order = rest[iou <= threshold]
    return keep


def select_persons(
    decoded: np.ndarray,
    ratio: float,
    frame_w: int,
    frame_h: int,
    score_threshold: float,
    nms_threshold: float,
) -> tuple[Box, ...]:
    scores = decoded[:, 4] * decoded[:, 5 + PERSON_CLASS_INDEX]
    mask = scores >= score_threshold
    if not mask.any():
        return ()
    cand, cand_scores = decoded[mask], scores[mask]
    cx, cy, w, h = cand[:, 0], cand[:, 1], cand[:, 2], cand[:, 3]
    xyxy = np.stack([cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2], axis=1) / ratio
    xyxy = np.clip(xyxy, 0, [frame_w, frame_h, frame_w, frame_h])
    keep = nms(xyxy, cand_scores, nms_threshold)
    return tuple(
        Box(*(float(v) for v in xyxy[i]), score=float(cand_scores[i])) for i in keep
    )


class YoloxOnnxDetector:
    def __init__(self, config: DetectorConfig) -> None:
        path = Path(config.model_path)
        if not path.is_file():
            raise DetectorError(
                f"Model fayli topilmadi: {path}. Avval `kamerachi download-model` ni ishga tushiring."
            )
        import onnxruntime as ort

        options = ort.SessionOptions()
        options.intra_op_num_threads = config.threads
        available = ort.get_available_providers()
        providers = [p for p in ("CUDAExecutionProvider", "CPUExecutionProvider") if p in available]
        self._session = ort.InferenceSession(str(path), sess_options=options, providers=providers)
        model_input = self._session.get_inputs()[0]
        self._input_name = model_input.name
        declared = model_input.shape[-1]
        self._size = declared if isinstance(declared, int) else config.input_size
        self._config = config

    def detect(self, frame: np.ndarray, score_threshold: float | None = None) -> tuple[Box, ...]:
        """`score_threshold` — vaqtincha boshqa chegara (masalan yuzni xiralashtirish uchun pastroq)."""
        tensor, ratio = preprocess(frame, self._size)
        raw = self._session.run(None, {self._input_name: tensor})[0]
        decoded = decode_yolox(raw, self._size)
        height, width = frame.shape[:2]
        return select_persons(
            decoded,
            ratio,
            width,
            height,
            self._config.score_threshold if score_threshold is None else score_threshold,
            self._config.nms_threshold,
        )
