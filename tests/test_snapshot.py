import cv2
import httpx
import numpy as np

from kamerachi.camera import _default_opener
from kamerachi.scan import ChannelResult, rooms_yaml
from kamerachi.snapshot import SnapshotCapture, is_snapshot_url, snapshot_url, split_credentials

URL = "http://kamerachi:p%40ss@10.0.0.7/ISAPI/Streaming/channels/101/picture"
JPEG = cv2.imencode(".jpg", np.full((40, 60, 3), 128, np.uint8))[1].tobytes()


def digest_camera(requests: list[httpx.Request], status: int = 200, body: bytes = JPEG):
    """Hikvision kabi: avval 401 + Digest challenge, keyin to'g'ri Authorization bilan JPEG."""
    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        auth = request.headers.get("authorization", "")
        if not auth.startswith("Digest ") or 'username="kamerachi"' not in auth:
            return httpx.Response(401, headers={
                "WWW-Authenticate": 'Digest realm="IP Camera", nonce="abc", qop="auth"'})
        return httpx.Response(status, content=body)
    return handler


class Clock:
    def __init__(self) -> None:
        self.now = 0.0
        self.slept: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds


def capture(handler, clock: Clock, interval: float = 5.0) -> SnapshotCapture:
    clean, user, password = split_credentials(URL)
    client = httpx.Client(auth=httpx.DigestAuth(user, password), transport=httpx.MockTransport(handler))
    return SnapshotCapture(URL, interval, client=client, clock=clock, sleep=clock.sleep)


def test_url_helpers() -> None:
    assert is_snapshot_url(URL) and not is_snapshot_url("rtsp://a@b/Streaming/Channels/101")
    assert split_credentials(URL) == ("http://10.0.0.7/ISAPI/Streaming/channels/101/picture", "kamerachi", "p@ss")
    assert split_credentials("http://10.0.0.7:8000/ISAPI/Streaming/channels/1/picture")[1:] == ("", "")
    assert snapshot_url("10.0.0.7", "kamerachi", "p@ss", 101) == URL


def test_digest_auth_and_paced_reads() -> None:
    requests: list[httpx.Request] = []
    clock = Clock()
    cap = capture(digest_camera(requests), clock)
    assert cap.isOpened()
    ok, image = cap.read()  # isOpened paytida olingan surat — kutmaydi
    assert ok and image.shape == (40, 60, 3) and clock.slept == []
    ok, _ = cap.read()  # keyingisi — interval o'tgach
    assert ok and clock.slept == [5.0]
    assert all("p@ss" not in str(r.url) and "kamerachi" not in str(r.url) for r in requests)
    cap.release()


def test_wrong_password_and_bad_body() -> None:
    clock = Clock()
    assert not capture(lambda r: httpx.Response(401), clock).isOpened()
    assert not capture(digest_camera([], body=b"not jpeg"), clock).isOpened()
    assert not capture(digest_camera([], status=503), clock).isOpened()


def test_network_error_is_failed_read() -> None:
    def offline(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no route")

    cap = capture(offline, Clock())
    assert not cap.isOpened()
    assert cap.isOpened()  # ikkinchi chaqiruv — read() xatoni qaytaradi
    assert cap.read() == (False, None)


def test_default_opener_picks_snapshot() -> None:
    cap = _default_opener(URL, snapshot_interval=3.0)
    assert isinstance(cap, SnapshotCapture)
    cap.release()


def test_template_snapshot_urls() -> None:
    result = ChannelResult(1, 101, 2560, 1440, np.zeros((1, 1, 3), np.uint8), "10.0.0.7")
    text = rooms_yaml([result], "", "kamerachi", snapshot=True)
    assert "http://kamerachi:${CAM_PASSWORD}@10.0.0.7/ISAPI/Streaming/channels/101/picture" in text
