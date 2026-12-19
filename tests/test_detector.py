from pathlib import Path

import numpy as np
import pytest

from kamerachi.config import DetectorConfig
from kamerachi.detector import (
    DetectorError,
    YoloxOnnxDetector,
    _grids,
    decode_yolox,
    nms,
    preprocess,
    select_persons,
)

SIZE = 64  # 8x8 + 4x4 + 2x2 = 84 ta katak


def _raw_with(index: int, values: list[float]) -> np.ndarray:
    raw = np.zeros((1, 84, 85), dtype=np.float32)
    raw[0, index, : len(values)] = values
    return raw


def test_preprocess_letterbox() -> None:
    image = np.full((100, 200, 3), 50, dtype=np.uint8)
    tensor, ratio = preprocess(image, 64)
    assert tensor.shape == (1, 3, 64, 64)
    assert ratio == pytest.approx(0.32)
    assert tensor[0, 0, 0, 0] == 50  # rasm qismi
    assert tensor[0, 0, 63, 0] == 114  # to'ldirilgan qism


def test_grids_cover_all_strides() -> None:
    grids, strides = _grids(SIZE)
    assert grids.shape == (84, 2)
    assert set(strides.ravel().tolist()) == {8, 16, 32}


def test_decode_yolox_converts_to_pixels() -> None:
    # 9-katak: stride 8 to'rida (x=1, y=1)
    raw = _raw_with(9, [0.5, 0.5, np.log(2), np.log(4), 0.9, 0.8])
    decoded = decode_yolox(raw, SIZE)
    cx, cy, w, h = decoded[9, :4]
    assert (cx, cy) == pytest.approx((12.0, 12.0))
    assert (w, h) == pytest.approx((16.0, 32.0))
    assert raw[0, 9, 0] == pytest.approx(0.5)  # kirish o'zgarmagan


def test_decode_yolox_shape_mismatch() -> None:
    with pytest.raises(DetectorError):
        decode_yolox(np.zeros((1, 10, 85), dtype=np.float32), SIZE)


def test_nms_suppresses_overlaps() -> None:
    boxes = np.array([[0, 0, 10, 10], [1, 1, 10, 10], [50, 50, 60, 60]], dtype=np.float32)
    scores = np.array([0.9, 0.8, 0.7], dtype=np.float32)
    assert nms(boxes, scores, 0.5) == [0, 2]


def test_select_persons_filters_scales_and_clips() -> None:
    decoded = np.zeros((3, 85), dtype=np.float32)
    decoded[0, :6] = [20, 20, 10, 20, 0.9, 0.9]  # odam
    decoded[1, :6] = [30, 30, 10, 10, 0.2, 0.9]  # past ishonch
    decoded[2, :5] = [40, 40, 10, 10, 0.9]
    decoded[2, 6] = 0.95  # boshqa sinf (velosiped)
    boxes = select_persons(decoded, ratio=0.5, frame_w=100, frame_h=100, score_threshold=0.5, nms_threshold=0.45)
    assert len(boxes) == 1
    box = boxes[0]
    assert (box.x1, box.y1, box.x2, box.y2) == pytest.approx((30, 20, 50, 60))
    assert box.score == pytest.approx(0.81)


def test_select_persons_empty() -> None:
    assert select_persons(np.zeros((5, 85), dtype=np.float32), 1.0, 10, 10, 0.5, 0.5) == ()


def test_detector_missing_model(tmp_path: Path) -> None:
    with pytest.raises(DetectorError, match="download-model"):
        YoloxOnnxDetector(DetectorConfig(model_path=tmp_path / "none.onnx"))
