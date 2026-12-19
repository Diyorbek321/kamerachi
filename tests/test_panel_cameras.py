from pathlib import Path

import numpy as np

from kamerachi.panel.cameras import ScanJob, grab_frame, live_status, scan_work, to_jpeg
from kamerachi.panel.main import build_context
from kamerachi.panel.service import SubprocessController

from .panel_fixtures import FakeOpener


class Seq:
    def __init__(self, frames):  # noqa: ANN001
        self.frames = list(frames)

    def isOpened(self) -> bool:  # noqa: N802
        return True

    def read(self):  # noqa: ANN201
        frame = self.frames.pop(0) if self.frames else None
        return (frame is not None, frame)

    def release(self) -> None: ...


def test_grab_frame_takes_last_good_frame() -> None:
    frames = [np.full((4, 4, 3), i, dtype=np.uint8) for i in range(20)]
    image = grab_frame(lambda url: Seq(frames), "rtsp://x")
    assert image is not None and image[0, 0, 0] == 11  # 12 ta kadr o'tkazildi


def test_grab_frame_failures() -> None:
    assert grab_frame(FakeOpener(image=None), "rtsp://x") is None
    assert grab_frame(lambda url: Seq([]), "rtsp://x") is None
    one = grab_frame(lambda url: Seq([np.zeros((4, 4, 3), np.uint8)]),
                     "http://h/ISAPI/Streaming/channels/101/picture")
    assert one is not None


def test_to_jpeg_resizes() -> None:
    data = to_jpeg(np.zeros((1440, 2560, 3), dtype=np.uint8), max_width=640)
    assert data[:2] == b"\xff\xd8"


def test_scan_work_nvr() -> None:
    image = np.zeros((360, 640, 3), dtype=np.uint8)
    nvr = scan_work(FakeOpener(image=image), "nvr", "admin", "pw", host="10.0.0.9", channels="1-2")()
    assert [c.host for c in nvr] == ["10.0.0.9", "10.0.0.9"] and nvr[0].width == 640


def test_scan_job_rejects_parallel_runs() -> None:
    import threading

    gate = threading.Event()
    job = ScanJob()
    assert job.start(lambda: gate.wait(2) and (), "admin")
    assert not job.start(lambda: (), "admin")
    gate.set()


def test_live_status_handles_errors() -> None:
    import httpx

    def broken(*a, **k):  # noqa: ANN002, ANN003, ANN202
        raise httpx.ConnectError("x")

    assert live_status("0.0.0.0", 8090, None, broken) == []


def test_build_context(tmp_path: Path) -> None:
    ctx = build_context(tmp_path / "config.yaml")
    assert isinstance(ctx.service, SubprocessController)
    assert ctx.log_path == tmp_path / "data" / "kamerachi.log"
    assert not ctx.passwords.is_set()
