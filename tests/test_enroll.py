import numpy as np
import pytest

from kamerachi.enroll import EnrollError, collect_embeddings, enroll_embeddings, filter_consistent
from kamerachi.faces import FaceBox, normalize


def unit(*values: float) -> np.ndarray:
    vector = np.zeros(128, dtype=np.float32)
    vector[: len(values)] = values
    return normalize(vector)


class SeqEngine:
    """Har chaqiruvda navbatdagi yuzlar sonini qaytaradi."""

    def __init__(self, counts: list[int]) -> None:
        self.counts = counts
        self.i = 0

    def detect(self, frame):
        n = self.counts[min(self.i, len(self.counts) - 1)]
        self.i += 1
        return tuple(FaceBox(0, 0, 50, 50, 0.9, ()) for _ in range(n))

    def embed(self, frame, face):
        return unit(1, 0.01 * self.i)


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds


def test_collect_only_single_face_frames() -> None:
    clock = FakeClock()
    engine = SeqEngine([0, 2, 1, 1, 2, 1])
    result = collect_embeddings(lambda: np.zeros((4, 4, 3)), engine, samples=3, timeout_sec=60,
                                clock=clock, sleep=clock.sleep)
    assert len(result) == 3


def test_collect_stops_on_timeout() -> None:
    clock = FakeClock()
    result = collect_embeddings(lambda: None, SeqEngine([1]), samples=5, timeout_sec=2,
                                clock=clock, sleep=clock.sleep)
    assert result == ()


def test_filter_consistent_drops_outlier() -> None:
    same = [unit(1, 0.05 * i) for i in range(6)]
    outlier = unit(0, 0, 1)
    kept = filter_consistent([*same, outlier])
    assert len(kept) == 6
    assert filter_consistent([]) == ()


def test_enroll_requires_enough_samples() -> None:
    with pytest.raises(EnrollError, match="yetarli emas"):
        enroll_embeddings([unit(1)] * 3)
    assert len(enroll_embeddings([unit(1)] * 6)) == 6


def test_collect_ignores_small_faces() -> None:
    class SmallFace:
        def detect(self, frame):
            return (FaceBox(0, 0, 20, 20, 0.9, ()),)

        def embed(self, frame, face):
            raise AssertionError("kichik yuz qayta ishlanmasligi kerak")

    clock = FakeClock()
    result = collect_embeddings(lambda: np.zeros((4, 4, 3)), SmallFace(), samples=2, timeout_sec=1,
                                clock=clock, sleep=clock.sleep, min_face_px=40)
    assert result == ()
