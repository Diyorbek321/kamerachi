import logging
import threading
from datetime import datetime
from zoneinfo import ZoneInfo

from kamerachi.camera import Frame
from kamerachi.geometry import Box
from kamerachi.shop.runner import count_zones, run_shop_worker, shop_collect_once
from kamerachi.shop.watch import ShopWatcher
from kamerachi.storage import Storage
from tests.shop_fixtures import shop_config
from tests.test_worker import IMAGE, BrokenDetector, FakeDetector, FakeReader

TZ = ZoneInfo("Asia/Tashkent")
T0 = datetime(2026, 11, 12, 10, 0, tzinfo=TZ).timestamp()

# Kadr 200x100. Kassa — chap yarm, navbat — o'ng-past chorak (oyoq nuqtasi bo'yicha).
CASHIER = Box(10, 5, 30, 40, 0.9)
IN_QUEUE = Box(150, 60, 170, 95, 0.9)


def test_count_zones_uses_foot_point() -> None:
    camera = shop_config().shop.camera("kassa-cam")
    counts = count_zones(camera, (CASHIER, IN_QUEUE, IN_QUEUE), 200, 100)
    assert counts == {"kassa": 1, "navbat": 2}


def test_collect_once_stores_counts_and_skips_stale() -> None:
    config = shop_config()
    readers = {
        "kassa-cam": FakeReader("kassa-cam", "", Frame(IMAGE, T0)),
        "zal-cam": FakeReader("zal-cam", "", Frame(IMAGE, T0 - 60)),  # eskirgan kadr
    }
    detector = FakeDetector((CASHIER,))
    watcher = ShopWatcher(config.shop, config.tz)
    with Storage(":memory:") as storage:
        status, last_ts, alerts = shop_collect_once(
            config.shop.cameras, readers, detector, storage, watcher, T0 + 1, {}
        )
        assert status == {"kassa-cam": True, "zal-cam": False}
        assert last_ts == {"kassa-cam": T0}
        assert alerts == ()
        assert [s.persons for s in storage.zone_between("kassa-cam", "kassa", 0, T0 + 10)] == [1]
        assert [s.persons for s in storage.zone_between("kassa-cam", "navbat", 0, T0 + 10)] == [0]

        # Bir xil kadr ikkinchi marta yozilmaydi
        _, _, _ = shop_collect_once(config.shop.cameras, readers, detector, storage, watcher, T0 + 2, last_ts)
        assert detector.calls == 1


def test_collect_once_survives_detector_error(caplog) -> None:
    config = shop_config()
    readers = {c.id: FakeReader(c.id, "", Frame(IMAGE, T0)) for c in config.shop.cameras}
    watcher = ShopWatcher(config.shop, config.tz)
    with Storage(":memory:") as storage, caplog.at_level(logging.ERROR):
        status, _, _ = shop_collect_once(config.shop.cameras, readers, BrokenDetector(), storage, watcher, T0, {})
    assert status == {"kassa-cam": True, "zal-cam": True}
    assert "kadrni tahlil qilishda xato" in caplog.text


class ScriptedReader(FakeReader):
    """Har chaqiruvda soat bilan birga yangi kadr beradi."""

    def __init__(self, room_id: str, url: str, clock) -> None:
        super().__init__(room_id, url)
        self.clock = clock

    def latest(self):
        return Frame(IMAGE, self.clock())


def test_run_shop_worker_sends_empty_post_alert() -> None:
    config = shop_config()
    now = [T0]
    stop = threading.Event()
    sent: list[tuple[str, bytes | None]] = []
    readers: list[ScriptedReader] = []

    def factory(camera_id: str, url: str) -> ScriptedReader:
        reader = ScriptedReader(camera_id, url, lambda: now[0])
        readers.append(reader)
        return reader

    def clock() -> float:
        now[0] += 10.0  # har aylanish 10 soniya
        if now[0] > T0 + 6 * 60:
            stop.set()
        return now[0]

    with Storage(":memory:") as storage:
        run_shop_worker(
            config, storage, FakeDetector(()), stop, notify=lambda text, photo: sent.append((text, photo)),
            reader_factory=factory, clock=clock, wait=lambda _: None,
        )
        assert storage.zone_between("zal-cam", "zal", 0, T0 + 3600)
    empty = [item for item in sent if "hech kim yo'q" in item[0]]
    assert len(empty) == 1 and "Kassa" in empty[0][0]
    assert empty[0][1] is not None and empty[0][1][:2] == b"\xff\xd8"  # JPEG rasm bilan
    assert any("qop-qora" in text for text, _ in sent)  # test kadri qora — kamera nazorati ham ishladi
    assert all(r.started and r.stopped for r in readers)


def test_notify_failure_does_not_stop_worker(caplog) -> None:
    config = shop_config()
    now = [T0]
    stop = threading.Event()
    calls = []

    def boom(text: str, photo: bytes | None) -> None:
        calls.append((text, photo))
        raise RuntimeError("telegram yo'q")

    def clock() -> float:
        now[0] += 10.0
        if now[0] > T0 + 7 * 60:
            stop.set()
        return now[0]

    with Storage(":memory:") as storage, caplog.at_level(logging.ERROR):
        run_shop_worker(
            config, storage, FakeDetector(()), stop, notify=boom,
            reader_factory=lambda cid, url: ScriptedReader(cid, url, lambda: now[0]),
            clock=clock, wait=lambda _: None,
        )
    empty = [photo is None for text, photo in calls if "hech kim yo'q" in text]
    assert empty == [False, True]  # rasm o'tmadi → matn bilan qayta urinish
    assert "Ogohlantirishni yuborib bo'lmadi" in caplog.text
