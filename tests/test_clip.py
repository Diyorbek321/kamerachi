import logging
from zoneinfo import ZoneInfo

import cv2
import httpx
import numpy as np
import pytest

from kamerachi.camera import ClipBuffer, Frame
from kamerachi.geometry import Box
from kamerachi.shop.clip import MIN_FRAMES, build_clip
from kamerachi.shop.runner import _with_clip, make_guards
from kamerachi.shop.sender import deliver
from kamerachi.shop.watch import Alert
from kamerachi.telegram import TelegramError, send_animation
from tests.shop_fixtures import shop_config

TZ = ZoneInfo("Asia/Tashkent")
RNG = np.random.default_rng(5)


def _frames(n: int, width: int = 160) -> tuple[Frame, ...]:
    return tuple(Frame(RNG.integers(0, 255, (90, width, 3)).astype(np.uint8), 1000.0 + i / 3) for i in range(n))


class Det:
    def __init__(self) -> None:
        self.calls = 0

    def detect(self, image, score_threshold=None):  # noqa: ANN001, ANN201
        self.calls += 1
        return (Box(10, 5, 40, 80, 0.3),)


def test_clip_buffer_throttles_downscales_and_caps() -> None:
    buf = ClipBuffer(seconds=2, fps=2, width=100)
    big = np.zeros((300, 400, 3), np.uint8)
    for i in range(20):
        buf.add(big, i * 0.25)  # 4 fps keladi — 2 fps saqlanadi
    frames = buf.frames()
    assert len(frames) == 4 and [f.ts for f in frames] == [3.0, 3.5, 4.0, 4.5]
    assert frames[0].image.shape == (75, 100, 3)
    small = np.ones((50, 60, 3), np.uint8)
    buf.add(small, 10.0)
    assert buf.frames()[-1].image is not small  # nusxa


def test_build_clip_gif_with_blur() -> None:
    det = Det()
    gif = build_clip(_frames(6), TZ, det, blur=True)
    assert gif is not None and gif[:6] == b"GIF89a"
    ok, anim = cv2.imdecodeanimation(np.frombuffer(gif, np.uint8))
    assert ok and len(anim.frames) == 6 and anim.durations[0] == 330  # GIF: santisekund
    assert det.calls == 3  # har 2-kadrda


def test_build_clip_refuses_unsafe_or_short() -> None:
    assert build_clip(_frames(6), TZ, None, blur=True) is None  # xiralashtirib bo'lmaydi
    assert build_clip(_frames(MIN_FRAMES - 1), TZ, Det(), blur=True) is None
    assert build_clip(_frames(4), TZ, None, blur=False)[:6] == b"GIF89a"


def test_build_clip_too_big(monkeypatch: pytest.MonkeyPatch, caplog) -> None:
    monkeypatch.setattr("kamerachi.shop.clip.MAX_GIF_BYTES", 10)
    with caplog.at_level(logging.WARNING):
        assert build_clip(_frames(4), TZ, None, blur=False) is None
    assert "juda katta" in caplog.text


def test_with_clip_only_for_after_hours() -> None:
    config = shop_config()
    buf = ClipBuffer()
    for frame in _frames(5):
        buf.add(frame.image, frame.ts)
    guards = make_guards(config, {"kassa-cam": buf})
    night = Alert("kassa-cam", "", "after_hours", "🚨", 1.0)
    assert _with_clip(Alert("kassa-cam", "kassa", "post_empty", "x", 1.0), guards, Det()).clip is None
    assert _with_clip(Alert("zal-cam", "", "after_hours", "x", 1.0), guards, Det()).clip is None  # bufer yo'q
    clip = _with_clip(night, guards, Det()).clip
    assert clip is not None and clip()[:6] == b"GIF89a"


def test_deliver_prefers_clip_then_falls_back() -> None:
    sent = []

    def notify(text, photo, clip=None):  # noqa: ANN001, ANN202
        if clip is not None and "fail" in text:
            raise RuntimeError("katta")
        sent.append((text, photo, clip))

    deliver(notify, Alert("c", "", "after_hours", "ok", 0.0, b"jpg", clip=lambda: b"gif"))
    deliver(notify, Alert("c", "", "after_hours", "fail", 0.0, b"jpg", clip=lambda: b"gif"))
    deliver(notify, Alert("c", "", "after_hours", "none", 0.0, b"jpg", clip=lambda: None))

    def broken() -> bytes:
        raise ValueError("cv2")

    deliver(notify, Alert("c", "", "after_hours", "err", 0.0, None, clip=broken))
    assert sent == [("ok", b"jpg", b"gif"), ("fail", b"jpg", None), ("none", b"jpg", None), ("err", None, None)]


def test_send_animation() -> None:
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"], seen["body"] = str(request.url), request.content
        return httpx.Response(200, json={"ok": True})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        send_animation("TOKEN", "1", b"GIF89a..", "🚨", client=client)
    assert seen["url"].endswith("/sendAnimation") and b'name="animation"' in seen["body"]
    bad = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(413, json={"ok": False, "description": "too big"})))
    with bad, pytest.raises(TelegramError, match="too big"):
        send_animation("T", "1", b"x", "c", client=bad)
