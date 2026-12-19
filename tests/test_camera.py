import time

import numpy as np
import pytest

from kamerachi.camera import LatestFrameReader, backoff_delay, is_live_stream, mask_url


def test_mask_url_hides_password() -> None:
    url = "rtsp://admin:S3cr@t!@192.168.1.64:554/Streaming/Channels/102"
    masked = mask_url(url)
    assert "S3cr" not in masked
    assert masked.startswith("rtsp://admin:***@192.168.1.64")
    assert mask_url("demo.mp4") == "demo.mp4"


@pytest.mark.parametrize(("attempt", "delay"), [(0, 1), (1, 2), (3, 8), (10, 60), (-1, 1)])
def test_backoff_delay(attempt: int, delay: float) -> None:
    assert backoff_delay(attempt) == delay


def test_is_live_stream() -> None:
    assert is_live_stream("RTSP://x")
    assert not is_live_stream("/videos/demo.mp4")


class FakeCapture:
    def __init__(self, opened: bool, frames: int) -> None:
        self.opened = opened
        self.frames = frames
        self.released = False

    def isOpened(self) -> bool:
        return self.opened

    def read(self):
        if self.frames <= 0:
            return False, None
        self.frames -= 1
        return True, np.zeros((4, 4, 3), dtype=np.uint8)

    def release(self) -> None:
        self.released = True


def _wait_for(predicate, timeout: float = 2.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return False


def test_reader_reconnects_and_keeps_latest_frame(monkeypatch) -> None:
    monkeypatch.setattr("kamerachi.camera.backoff_delay", lambda attempt: 0.01)
    captures = [FakeCapture(False, 0), FakeCapture(True, 3), FakeCapture(True, 1000)]
    opened: list[FakeCapture] = []

    def opener(url: str) -> FakeCapture:
        capture = captures[min(len(opened), len(captures) - 1)]
        opened.append(capture)
        return capture

    reader = LatestFrameReader("room-101", "rtsp://x", opener=opener, clock=lambda: 42.0)
    assert reader.latest() is None
    reader.start()
    try:
        assert _wait_for(lambda: len(opened) >= 3 and reader.latest() is not None)
        assert reader.latest().ts == 42.0
    finally:
        reader.stop()
    assert captures[0].released and captures[1].released


@pytest.mark.parametrize(
    "url",
    [
        "rtsp://admin:pa/ss@10.0.0.5/stream",
        "rtsp://admin:a@b/c@10.0.0.5:554/Streaming/Channels/102",
        "http://10.0.0.5/snap.jpg?user=admin&password=secret1",
    ],
)
def test_mask_url_hard_cases(url: str) -> None:
    masked = mask_url(url)
    assert "pa/ss" not in masked and "b/c" not in masked and "secret1" not in masked
    assert "10.0.0.5" in masked


def _record_backoff(monkeypatch) -> list[int]:
    calls: list[int] = []

    def fake(attempt: int) -> float:
        calls.append(attempt)
        return 0.001

    monkeypatch.setattr("kamerachi.camera.backoff_delay", fake)
    return calls


def test_opened_stream_without_frames_backs_off(monkeypatch) -> None:
    """Ulanadi, lekin kadr bermaydi — qayta ulanish kutish bilan, attempt o'sib boradi."""
    calls = _record_backoff(monkeypatch)
    reader = LatestFrameReader("r", "rtsp://x", opener=lambda url: FakeCapture(True, 0))
    reader.start()
    try:
        assert _wait_for(lambda: len(calls) >= 3)
    finally:
        reader.stop()
    assert calls[:3] == [0, 1, 2]


def test_reader_thread_survives_exceptions(monkeypatch) -> None:
    calls = _record_backoff(monkeypatch)
    attempts: list[int] = []

    def opener(url: str) -> FakeCapture:
        attempts.append(1)
        if len(attempts) < 3:
            raise RuntimeError("cv2.error")
        return FakeCapture(True, 1000)

    reader = LatestFrameReader("r", "rtsp://x", opener=opener)
    reader.start()
    try:
        assert _wait_for(lambda: reader.latest() is not None)
    finally:
        reader.stop()
    assert calls[:2] == [0, 1]


def test_webcam_index_is_live() -> None:
    """Noutbuk veb-kamerasi: camera_url = "0"."""
    assert is_live_stream("0")
    assert is_live_stream("1")
    assert not is_live_stream("10.mp4")


def test_default_opener_uses_device_index(monkeypatch) -> None:
    import cv2

    from kamerachi import camera

    calls = []
    monkeypatch.setattr(cv2, "VideoCapture", lambda *args: calls.append(args) or "cap")
    assert camera._default_opener("0") == "cap"
    assert calls[0] == (0,)


def test_reader_fills_clip_buffer_and_survives_clip_errors() -> None:
    from kamerachi.camera import ClipBuffer

    ticks = iter(range(10_000))
    clip = ClipBuffer(seconds=5, fps=1)
    reader = LatestFrameReader("r", "rtsp://x", opener=lambda url: FakeCapture(True, 8),
                               clock=lambda: float(next(ticks)), clip=clip)
    reader.start()
    assert _wait_for(lambda: len(clip.frames()) == 5)
    reader.stop()

    class Broken(ClipBuffer):
        def add(self, image, ts):  # noqa: ANN001, ANN201
            raise MemoryError("to'ldi")

    reader = LatestFrameReader("r", "rtsp://x", opener=lambda url: FakeCapture(True, 1000), clip=Broken())
    reader.start()
    assert _wait_for(lambda: reader.latest() is not None)
    reader.stop()
