import logging
from datetime import datetime
from zoneinfo import ZoneInfo

import httpx
import numpy as np
import pytest

from kamerachi.camera import Frame
from kamerachi.geometry import Box
from kamerachi.shop.alert_photo import render_alert_photo
from kamerachi.shop.guard import (
    AFTER_HOURS_CONFIRM_SEC,
    DARK_ALERT_SEC,
    OFFLINE_ALERT_SEC,
    AfterHoursGuard,
    CameraHealth,
    in_quiet_hours,
    is_blind,
)
from kamerachi.shop.runner import make_guards, shop_collect_once
from kamerachi.shop.sender import AlertSender, deliver
from kamerachi.shop.watch import Alert, ShopWatcher
from kamerachi.storage import Storage
from kamerachi.telegram import TelegramError, send_photo
from tests.shop_fixtures import shop_config
from tests.test_worker import FakeDetector, FakeReader

TZ = ZoneInfo("Asia/Tashkent")
NIGHT = datetime(2026, 11, 12, 2, 0, tzinfo=TZ).timestamp()  # payshanba 02:00
DAY = datetime(2026, 11, 12, 12, 0, tzinfo=TZ).timestamp()
SCENE = (np.random.default_rng(1).integers(40, 220, (100, 200, 3))).astype(np.uint8)
BLACK = np.zeros((100, 200, 3), dtype=np.uint8)
PERSON = Box(10, 5, 30, 40, 0.9)


def _at(hour: int, minute: int = 0, day: int = 12) -> datetime:
    return datetime(2026, 11, day, hour, minute, tzinfo=TZ)


# ---------- yopiq vaqt ----------

@pytest.mark.parametrize(("moment", "quiet"), [
    (_at(2), True), (_at(8, 29), True), (_at(8, 31), False), (_at(12), False),
    (_at(21, 29), False), (_at(21, 30), True), (_at(12, day=15), True),  # 15-noyabr — yakshanba
])
def test_quiet_hours_with_grace(moment: datetime, quiet: bool) -> None:
    shop = shop_config(closed_weekdays=[7]).shop  # 09:00–21:00, tinch oraliq 30 daq
    assert in_quiet_hours(moment, shop) is quiet


def test_after_hours_needs_confirmation_and_cooldown() -> None:
    config = shop_config()
    camera = config.shop.cameras[0]
    guard = AfterHoursGuard(config.shop, TZ)
    assert guard.observe(camera, 1, NIGHT) is None
    alert = guard.observe(camera, 2, NIGHT + AFTER_HOURS_CONFIRM_SEC)
    assert alert is not None and alert.kind == "after_hours" and "2 kishi" in alert.text and "02:00" in alert.text
    assert guard.observe(camera, 1, NIGHT + 120) is None  # cooldown
    assert guard.observe(camera, 1, NIGHT + 16 * 60) is not None
    assert guard.observe(camera, 1, DAY) is None and guard.observe(camera, 1, DAY + 60) is None


def test_after_hours_flicker_resets_and_can_be_disabled() -> None:
    config = shop_config()
    camera = config.shop.cameras[0]
    guard = AfterHoursGuard(config.shop, TZ)
    guard.observe(camera, 1, NIGHT)
    guard.observe(camera, 0, NIGHT + 10)
    assert guard.observe(camera, 1, NIGHT + 25) is None  # soya / bir lahza — qayta sanaladi
    off = shop_config(after_hours_alert=False)
    assert AfterHoursGuard(off.shop, TZ).observe(camera, 3, NIGHT) is None
    assert AfterHoursGuard(off.shop, TZ).observe(camera, 3, NIGHT + 60) is None


# ---------- kamera holati ----------

def test_offline_alert_once_and_back() -> None:
    camera = shop_config().shop.cameras[0]
    health = CameraHealth()
    assert health.observe(camera, False, DAY, None, True) == ()
    (down,) = health.observe(camera, False, DAY + OFFLINE_ALERT_SEC, None, True)
    assert down.kind == "camera_offline" and "3 daqiqadan beri uzilgan" in down.text
    assert health.observe(camera, False, DAY + 600, None, True) == ()
    (up,) = health.observe(camera, True, DAY + 660, SCENE, True)
    assert up.kind == "camera_back" and "11 daqiqa" in up.text
    assert health.observe(camera, True, DAY + 700, SCENE, True) == ()


def test_short_outage_is_silent() -> None:
    camera = shop_config().shop.cameras[0]
    health = CameraHealth()
    health.observe(camera, False, DAY, None, True)
    assert health.observe(camera, True, DAY + 60, SCENE, True) == ()


def test_blind_camera_only_when_open() -> None:
    camera = shop_config().shop.cameras[0]
    assert is_blind(BLACK) and is_blind(np.full((100, 200, 3), 128, np.uint8)) and not is_blind(SCENE)
    health = CameraHealth()
    assert health.observe(camera, True, DAY, BLACK, True) == ()
    (dark,) = health.observe(camera, True, DAY + DARK_ALERT_SEC, BLACK, True)
    assert dark.kind == "camera_dark"
    assert health.observe(camera, True, DAY + 300, BLACK, True) == ()
    assert health.observe(camera, True, DAY + 310, None, True) == ()  # yangi kadr yo'q — holat o'zgarmaydi
    (light,) = health.observe(camera, True, DAY + 320, SCENE, True)
    assert light.kind == "camera_light"
    night = CameraHealth()
    assert night.observe(camera, True, NIGHT, BLACK, False) == ()
    assert night.observe(camera, True, NIGHT + 600, BLACK, False) == ()  # kechasi chiroq o'chishi normal


# ---------- runner: yopiq vaqt signali rasm bilan ----------

def test_collect_once_after_hours_alert_with_photo() -> None:
    config = shop_config()
    guards = make_guards(config)
    watcher = ShopWatcher(config.shop, TZ)
    detector = FakeDetector((PERSON,))
    found = []
    last: dict[str, float] = {}
    with Storage(":memory:") as storage:
        for step in range(4):
            ts = NIGHT + step * 10
            readers = {c.id: FakeReader(c.id, "", Frame(SCENE, ts)) for c in config.shop.cameras}
            _, last, alerts = shop_collect_once(config.shop.cameras, readers, detector, storage, watcher, ts, last, None, guards)
            found += alerts
    kinds = sorted(a.kind for a in found)
    assert kinds == ["after_hours", "after_hours"]  # ikkala kamera
    assert all(a.photo and a.photo[:2] == b"\xff\xd8" for a in found)


def test_photos_can_be_disabled() -> None:
    config = shop_config(alert_photos=False)
    guards = make_guards(config)
    watcher = ShopWatcher(config.shop, TZ)
    found, last = [], {}
    with Storage(":memory:") as storage:
        for step in range(4):
            ts = NIGHT + step * 10
            readers = {c.id: FakeReader(c.id, "", Frame(SCENE, ts)) for c in config.shop.cameras}
            _, last, alerts = shop_collect_once(config.shop.cameras, readers, FakeDetector((PERSON,)), storage, watcher, ts, last, None, guards)
            found += alerts
    assert found and all(a.photo is None for a in found)


def test_render_alert_photo_downscales() -> None:
    zone = shop_config().shop.cameras[0].zones[0]
    big = np.full((1440, 2560, 3), 90, np.uint8)
    import cv2

    decoded = cv2.imdecode(np.frombuffer(render_alert_photo(big, zone, [PERSON]), np.uint8), cv2.IMREAD_COLOR)
    assert decoded.shape[1] == 1280


# ---------- yuborish ----------

def test_sender_thread_delivers_in_order() -> None:
    got = []
    sender = AlertSender(lambda text, photo: got.append((text, photo)))
    sender.start()
    for i in range(3):
        sender.submit(Alert("c", "z", "queue", f"x{i}", float(i), b"jpg" if i == 1 else None))
    sender.stop()
    assert got == [("x0", None), ("x1", b"jpg"), ("x2", None)]


def test_deliver_logs_when_text_fails(caplog) -> None:
    def boom(text: str, photo: bytes | None) -> None:
        raise RuntimeError("yo'q")

    with caplog.at_level(logging.ERROR):
        deliver(boom, Alert("c", "z", "queue", "x", 0.0))
    assert "Ogohlantirishni yuborib bo'lmadi" in caplog.text


def test_send_photo_multipart_and_errors() -> None:
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["body"] = request.content
        return httpx.Response(200, json={"ok": True})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        send_photo("TOKEN", "42", b"\xff\xd8jpeg", "salom " * 300, client=client)
    assert seen["url"].endswith("/botTOKEN/sendPhoto") and b"\xff\xd8jpeg" in seen["body"]
    assert seen["body"].count(b"salom") <= 1024 // 6 + 1  # caption qisqartirildi

    failing = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(400, json={"ok": False, "description": "bad"})))
    with failing, pytest.raises(TelegramError, match="bad"):
        send_photo("T", "1", b"x", "c", client=failing)

    def offline(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no route to TOKEN")

    broken = httpx.Client(transport=httpx.MockTransport(offline))
    with broken, pytest.raises(TelegramError) as info:
        send_photo("TOKEN", "1", b"x", "c", client=broken)
    assert "TOKEN" not in str(info.value)


def test_education_worker_reports_offline_camera() -> None:
    import threading

    from kamerachi.config import AppConfig
    from kamerachi.worker import run_worker

    config = AppConfig.model_validate({"rooms": [{"id": "r1", "name": "101-xona", "camera_url": "0",
                                                   "teacher_zone": [[0, 0], [1, 0], [1, 1]]}]})
    now = [DAY]
    stop = threading.Event()
    sent = []

    def clock() -> float:
        now[0] += 30.0
        if now[0] > DAY + 5 * 60:
            stop.set()
        return now[0]

    class DeadReader(FakeReader):
        def latest(self):  # noqa: ANN201
            return None

    with Storage(":memory:") as storage:
        run_worker(config, storage, FakeDetector(()), stop,
                   reader_factory=lambda rid, url: DeadReader(rid, url, None), clock=clock,
                   notify=lambda text, photo: sent.append(text))
    assert len(sent) == 1 and "101-xona" in sent[0] and "uzilgan" in sent[0]


class LooseDetector:
    """Odatiy chegarada 1 kishi, past chegarada (xiralashtirish) 2 kishi."""

    def __init__(self) -> None:
        self.thresholds = []

    def detect(self, image, score_threshold=None):  # noqa: ANN001, ANN201
        self.thresholds.append(score_threshold)
        return (PERSON,) if score_threshold is None else (PERSON, Box(120, 5, 140, 60, 0.2))


def test_alert_photo_is_blurred_with_loose_detection() -> None:
    import cv2

    from kamerachi.privacy import BLUR_SCORE

    found = {}
    for blur in (True, False):
        config = AppConfig_with_blur(blur)
        guards = make_guards(config)
        watcher = ShopWatcher(config.shop, TZ)
        detector = LooseDetector()
        last, alerts = {}, []
        with Storage(":memory:") as storage:
            for step in range(4):
                ts = NIGHT + step * 10
                readers = {c.id: FakeReader(c.id, "", Frame(SCENE, ts)) for c in config.shop.cameras}
                _, last, got = shop_collect_once(config.shop.cameras, readers, detector, storage, watcher, ts, last, None, guards)
                alerts += got
        found[blur] = cv2.imdecode(np.frombuffer(alerts[0].photo, np.uint8), cv2.IMREAD_COLOR)
        assert (BLUR_SCORE in detector.thresholds) is blur
    # ikkinchi (faqat past chegarada topilgan) odam boshi xiralashgan — rasmlar farq qiladi
    head = (slice(8, 20), slice(122, 138))
    assert not np.array_equal(found[True][head], found[False][head])


def AppConfig_with_blur(blur: bool):  # noqa: ANN201, N802
    from kamerachi.config import AppConfig

    return AppConfig.model_validate({**shop_config().model_dump(mode="json"), "privacy": {"blur_faces": blur}})
