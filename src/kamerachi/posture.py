"""Tik turish / o'tirishni aniqlash.

Tana nuqtalari: RTMPose-s (OpenMMLab, Apache-2.0 — tijoratda erkin), COCO 17 nuqta.
Holat — oddiy geometriya: son (tos→tizza) yo'nalishi, tizza burchagi va son uzunligining
gavdaga nisbati. Oyoqlar ko'rinmasa — taxmin qilinmaydi (None): parta ortidagi
o'qituvchini "o'tirib" deb noto'g'ri yozgandan ko'ra "noma'lum" deyish to'g'riroq.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Literal, Protocol

import numpy as np

from .geometry import Box

Posture = Literal["standing", "sitting"]

POSTURE_LABELS: dict[str, str] = {"standing": "TIK TURIBDI", "sitting": "O'TIRIBDI"}

# COCO nuqtalari
L_SHOULDER, R_SHOULDER, L_HIP, R_HIP, L_KNEE, R_KNEE, L_ANKLE, R_ANKLE = 5, 6, 11, 12, 13, 14, 15, 16
SKELETON = (
    (5, 6), (5, 7), (7, 9), (6, 8), (8, 10), (5, 11), (6, 12), (11, 12),
    (11, 13), (13, 15), (12, 14), (14, 16), (0, 5), (0, 6),
)

MIN_KEYPOINT_SCORE = 0.3
STANDING_MAX_THIGH_ANGLE = 35.0   # son vertikaldan og'ishi (daraja)
SITTING_MIN_THIGH_ANGLE = 55.0
STANDING_MIN_THIGH_RATIO = 0.6    # son uzunligi / gavda uzunligi
SITTING_MAX_THIGH_RATIO = 0.4     # old tomondan o'tirgan: son qisqa ko'rinadi
SITTING_MAX_KNEE_ANGLE = 120.0
STANDING_MIN_KNEE_ANGLE = 150.0

INPUT_W, INPUT_H = 192, 256
BOX_PADDING = 1.25
SIMCC_SPLIT = 2.0
MEAN = np.array([123.675, 116.28, 103.53], dtype=np.float32)
STD = np.array([58.395, 57.12, 57.375], dtype=np.float32)

MODEL_URL = (
    "https://download.openmmlab.com/mmpose/v1/projects/rtmposev1/onnx_sdk/"
    "rtmpose-s_simcc-body7_pt-body7_420e-256x192-acd4a1ef_20230504.zip"
)


class PoseError(RuntimeError):
    """Pose modeli yuklanmadi."""


class PoseEstimator(Protocol):
    def estimate(self, image: np.ndarray, box: Box) -> np.ndarray:
        """(17, 3) massiv: x, y (kadr pikselida), ishonch."""
        ...


# --- holatni aniqlash (sof funksiyalar) -------------------------------------

def _visible(kps: np.ndarray, *indices: int) -> bool:
    return all(kps[i, 2] >= MIN_KEYPOINT_SCORE for i in indices)


def _angle_from_vertical(top: np.ndarray, bottom: np.ndarray) -> float:
    dx, dy = bottom[0] - top[0], bottom[1] - top[1]
    return math.degrees(math.atan2(abs(dx), max(dy, 1e-6))) if dy > 0 else 90.0


def _joint_angle(a: np.ndarray, b: np.ndarray, c: np.ndarray) -> float:
    """b nuqtadagi burchak (a-b-c), daraja."""
    v1, v2 = a[:2] - b[:2], c[:2] - b[:2]
    denom = float(np.linalg.norm(v1) * np.linalg.norm(v2))
    if denom == 0:
        return 180.0
    return math.degrees(math.acos(float(np.clip(v1 @ v2 / denom, -1.0, 1.0))))


def _side_posture(kps: np.ndarray, shoulder: int, hip: int, knee: int, ankle: int) -> Posture | None:
    if not _visible(kps, shoulder, hip, knee):
        return None
    torso = float(np.linalg.norm(kps[shoulder, :2] - kps[hip, :2]))
    thigh = float(np.linalg.norm(kps[hip, :2] - kps[knee, :2]))
    if torso <= 0:
        return None
    ratio = thigh / torso
    thigh_angle = _angle_from_vertical(kps[hip], kps[knee])
    knee_angle = _joint_angle(kps[hip], kps[knee], kps[ankle]) if _visible(kps, ankle) else None

    if ratio <= SITTING_MAX_THIGH_RATIO or thigh_angle >= SITTING_MIN_THIGH_ANGLE:
        return "sitting"
    if knee_angle is not None and knee_angle <= SITTING_MAX_KNEE_ANGLE:
        return "sitting"
    straight_leg = knee_angle is None or knee_angle >= STANDING_MIN_KNEE_ANGLE
    if ratio >= STANDING_MIN_THIGH_RATIO and thigh_angle <= STANDING_MAX_THIGH_ANGLE and straight_leg:
        return "standing"
    return None


def classify_posture(kps: np.ndarray) -> Posture | None:
    """Ikkala oyoq bo'yicha ovoz; ziddiyat yoki ma'lumot yetmasa — None."""
    votes = {
        _side_posture(kps, L_SHOULDER, L_HIP, L_KNEE, L_ANKLE),
        _side_posture(kps, R_SHOULDER, R_HIP, R_KNEE, R_ANKLE),
    } - {None}
    return votes.pop() if len(votes) == 1 else None


# --- RTMPose ONNX ----------------------------------------------------------

def crop_transform(box: Box) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Odam to'rtburchagini model kirishiga (192x256) o'tkazuvchi affin matritsa, markaz va masshtab."""
    center = np.array([(box.x1 + box.x2) / 2, (box.y1 + box.y2) / 2], dtype=np.float32)
    w, h = (box.x2 - box.x1) * BOX_PADDING, (box.y2 - box.y1) * BOX_PADDING
    aspect = INPUT_W / INPUT_H
    w, h = (w, w / aspect) if w > h * aspect else (h * aspect, h)
    scale = np.array([w, h], dtype=np.float32)
    s = INPUT_W / w
    matrix = np.array(
        [[s, 0, INPUT_W / 2 - s * center[0]], [0, s, INPUT_H / 2 - s * center[1]]], dtype=np.float32
    )
    return matrix, center, scale


def decode_simcc(
    simcc_x: np.ndarray, simcc_y: np.ndarray, center: np.ndarray, scale: np.ndarray
) -> np.ndarray:
    """SimCC chiqishini (1, 17, W*2), (1, 17, H*2) kadr koordinatalariga o'giradi."""
    sx, sy = simcc_x[0], simcc_y[0]
    x = sx.argmax(axis=1) / SIMCC_SPLIT
    y = sy.argmax(axis=1) / SIMCC_SPLIT
    score = np.minimum(sx.max(axis=1), sy.max(axis=1))
    xy = np.stack([x, y], axis=1) / np.array([INPUT_W, INPUT_H]) * scale + center - scale / 2
    return np.concatenate([xy, score[:, None]], axis=1).astype(np.float32)


class RtmPoseEstimator:
    def __init__(self, model_path: Path, threads: int = 2) -> None:
        if not Path(model_path).is_file():
            raise PoseError(
                f"Pose modeli topilmadi: {model_path}. Avval `kamerachi download-model` ni ishga tushiring."
            )
        import onnxruntime as ort

        options = ort.SessionOptions()
        options.intra_op_num_threads = threads
        self._session = ort.InferenceSession(
            str(model_path), sess_options=options, providers=["CPUExecutionProvider"]
        )
        self._input_name = self._session.get_inputs()[0].name

    def estimate(self, image: np.ndarray, box: Box) -> np.ndarray:
        import cv2

        matrix, center, scale = crop_transform(box)
        crop = cv2.warpAffine(image, matrix, (INPUT_W, INPUT_H), flags=cv2.INTER_LINEAR)
        rgb = crop[:, :, ::-1].astype(np.float32)
        tensor = ((rgb - MEAN) / STD).transpose(2, 0, 1)[None]
        simcc_x, simcc_y = self._session.run(None, {self._input_name: np.ascontiguousarray(tensor)})[:2]
        return decode_simcc(simcc_x, simcc_y, center, scale)
