import json
import urllib.error
import urllib.request
from datetime import datetime

import numpy as np
import pytest

from kamerachi.camera import Frame
from kamerachi.config import AppConfig, LiveConfig
from kamerachi.faces import FaceBox
from kamerachi.frame_analysis import FaceView, FrameAnalysis
from kamerachi.geometry import Box
from kamerachi.live import LiveHub, draw_live
from kamerachi.live_server import LiveServer, render_page
from kamerachi.storage import PresenceSample

from .test_posture import STANDING, skeleton

IMAGE = np.zeros((120, 160, 3), dtype=np.uint8)


class StaticReader:
    def __init__(self, frame: Frame | None) -> None:
        self.frame = frame

    def latest(self) -> Frame | None:
        return self.frame


def analysis(teacher: str | None = "Aliyev", posture: str | None = "standing") -> FrameAnalysis:
    box = Box(10, 10, 60, 110, 0.9)
    return FrameAnalysis(
        sample=PresenceSample("room-101", 100.0, 2, 1, teacher, 0.81 if teacher else None, posture),
        boxes=(box, Box(100, 60, 150, 110, 0.8)),
        in_zone=(True, False),
        faces=(FaceView(FaceBox(20, 12, 20, 20, 0.9, ()), teacher, 0.81 if teacher else None),),
        teacher_box=box,
        keypoints=skeleton(STANDING) * np.array([0.2, 0.2, 1], dtype=np.float32),
    )


@pytest.fixture
def hub(app_config: AppConfig) -> LiveHub:
    live = LiveHub(app_config.rooms, clock=lambda: 102.0)
    live.attach_readers({"room-101": StaticReader(Frame(IMAGE, 101.0)), "room-102": StaticReader(None)})
    live.publish("room-101", analysis())
    return live


def test_draw_live_does_not_mutate(app_config: AppConfig) -> None:
    out = draw_live(IMAGE, app_config.rooms[0], analysis(), datetime(2026, 11, 8, 22, 30))
    assert out.shape == IMAGE.shape and out.any()
    assert not IMAGE.any()


def test_draw_live_without_analysis_and_unknown_face(app_config: AppConfig) -> None:
    assert draw_live(IMAGE, app_config.rooms[0], None, datetime(2026, 1, 1)).any()
    assert draw_live(IMAGE, app_config.rooms[0], analysis(None, None), datetime(2026, 1, 1)).any()


def test_hub_frame_and_status(hub: LiveHub) -> None:
    jpeg = hub.frame_jpeg("room-101")
    assert jpeg is not None and jpeg[:2] == b"\xff\xd8"
    assert hub.frame_jpeg("room-102") is None  # kamera kadri yo'q
    assert hub.frame_jpeg("room-999") is None
    first, second = hub.status()
    assert (first.online, first.teacher, first.posture, first.analyzed_ago_sec) == (True, "Aliyev", "standing", 2.0)
    assert second.online is False and second.teacher is None


def test_page_escapes_room_names(hub: LiveHub, app_config: AppConfig) -> None:
    rooms = [app_config.rooms[0].model_copy(update={"name": "<script>x</script>"})]
    page = render_page(LiveHub(rooms))
    assert "<script>x</script>" not in page
    assert "&lt;script&gt;" in page


def _get(url: str) -> tuple[int, bytes, str]:
    try:
        with urllib.request.urlopen(url, timeout=5) as response:
            return response.status, response.read(4096), response.headers.get("Content-Type", "")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read(), ""


@pytest.fixture
def server(hub: LiveHub):
    live = LiveServer(hub, LiveConfig(port=0, token="t" * 16, fps=20))
    live.start()
    yield f"http://127.0.0.1:{live.port}"
    live.stop()


def test_server_requires_token(server: str) -> None:
    assert _get(server + "/")[0] == 401
    assert _get(server + "/status.json?token=wrong")[0] == 401


def test_server_page_and_status(server: str) -> None:
    status, body, content_type = _get(server + "/?token=" + "t" * 16)
    assert status == 200 and "text/html" in content_type and b"101-xona" in body
    status, body, _ = _get(server + "/status.json?token=" + "t" * 16)
    assert status == 200 and json.loads(body)[0]["teacher"] == "Aliyev"


def test_server_stream_sends_jpeg(server: str) -> None:
    status, body, content_type = _get(server + "/stream/room-101?token=" + "t" * 16)
    assert status == 200 and "multipart/x-mixed-replace" in content_type
    assert b"--kamerachiframe" in body and b"\xff\xd8" in body


def test_server_unknown_room(server: str) -> None:
    assert _get(server + "/stream/../../etc/passwd?token=" + "t" * 16)[0] == 404
