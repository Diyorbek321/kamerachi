from pathlib import Path

import numpy as np
import pytest

from kamerachi.geometry import Box
from kamerachi.posture import (
    INPUT_H,
    INPUT_W,
    PoseError,
    RtmPoseEstimator,
    classify_posture,
    crop_transform,
    decode_simcc,
)


def skeleton(points: dict[int, tuple[float, float]], score: float = 0.9) -> np.ndarray:
    kps = np.zeros((17, 3), dtype=np.float32)
    for index, (x, y) in points.items():
        kps[index] = (x, y, score)
    return kps


def both_sides(shoulder, hip, knee, ankle=None, dx: float = 20) -> dict[int, tuple[float, float]]:
    """Chap va o'ng tomonni bir xil qilib yasaydi (o'ng tomon dx ga surilgan)."""
    points = {5: shoulder, 11: hip, 13: knee, 6: (shoulder[0] + dx, shoulder[1]),
              12: (hip[0] + dx, hip[1]), 14: (knee[0] + dx, knee[1])}
    if ankle:
        points.update({15: ankle, 16: (ankle[0] + dx, ankle[1])})
    return points


STANDING = both_sides(shoulder=(100, 100), hip=(100, 200), knee=(102, 290), ankle=(103, 380))
SITTING_SIDE = both_sides(shoulder=(100, 100), hip=(100, 200), knee=(185, 210), ankle=(190, 300))
SITTING_FRONT = both_sides(shoulder=(100, 100), hip=(100, 200), knee=(100, 230), ankle=(100, 320))


def test_standing() -> None:
    assert classify_posture(skeleton(STANDING)) == "standing"


def test_standing_without_ankles() -> None:
    points = {k: v for k, v in STANDING.items() if k not in (15, 16)}
    assert classify_posture(skeleton(points)) == "standing"


def test_sitting_side_view() -> None:
    """Yon tomondan: son gorizontal."""
    assert classify_posture(skeleton(SITTING_SIDE)) == "sitting"


def test_sitting_front_view() -> None:
    """Old tomondan: son kameraga qaragan — qisqa ko'rinadi."""
    assert classify_posture(skeleton(SITTING_FRONT)) == "sitting"


def test_bent_knee_is_sitting() -> None:
    points = both_sides(shoulder=(100, 100), hip=(100, 200), knee=(110, 280), ankle=(40, 300))
    assert classify_posture(skeleton(points)) == "sitting"


def test_legs_hidden_is_unknown() -> None:
    """Parta ortida — tizzalar ko'rinmaydi: taxmin qilinmaydi."""
    kps = skeleton(STANDING)
    kps[[13, 14, 15, 16], 2] = 0.05
    assert classify_posture(kps) is None


def test_conflicting_sides_is_unknown() -> None:
    kps = skeleton(STANDING)
    kps[14] = (185, 210, 0.9)  # o'ng tizza gorizontal
    kps[16] = (190, 300, 0.9)
    assert classify_posture(kps) is None


def test_ambiguous_is_unknown() -> None:
    """Son 45° — na aniq tik, na aniq o'tirgan."""
    points = both_sides(shoulder=(100, 100), hip=(100, 200), knee=(160, 260))
    assert classify_posture(skeleton(points)) is None


def test_crop_transform_maps_box_center_to_input_center() -> None:
    box = Box(100, 50, 200, 450, 0.9)
    matrix, center, scale = crop_transform(box)
    mapped = matrix @ np.array([center[0], center[1], 1.0])
    assert mapped == pytest.approx([INPUT_W / 2, INPUT_H / 2])
    assert scale[0] / scale[1] == pytest.approx(INPUT_W / INPUT_H)


def test_decode_simcc_inverts_crop() -> None:
    box = Box(100, 50, 200, 450, 0.9)
    _, center, scale = crop_transform(box)
    simcc_x = np.zeros((1, 17, INPUT_W * 2), dtype=np.float32)
    simcc_y = np.zeros((1, 17, INPUT_H * 2), dtype=np.float32)
    simcc_x[0, :, INPUT_W] = 0.8      # kirish markazi (x = 96)
    simcc_y[0, :, INPUT_H] = 0.6      # kirish markazi (y = 128)
    kps = decode_simcc(simcc_x, simcc_y, center, scale)
    assert kps.shape == (17, 3)
    assert kps[0, :2] == pytest.approx(center)
    assert kps[0, 2] == pytest.approx(0.6)


def test_missing_model(tmp_path: Path) -> None:
    with pytest.raises(PoseError, match="download-model"):
        RtmPoseEstimator(tmp_path / "x.onnx")
