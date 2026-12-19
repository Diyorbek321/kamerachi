import threading
from datetime import date, datetime
from zoneinfo import ZoneInfo

import numpy as np

from kamerachi.bot_status import ReaderBox, shop_now
from kamerachi.camera import Frame
from kamerachi.geometry import Box
from kamerachi.panel.business import set_business, set_zones, upsert_camera
from kamerachi.shop.config import ShopZone
from kamerachi.shop.doors import DoorCounter, side, step
from kamerachi.shop.period import compute_period, format_period
from kamerachi.shop.report import compute_shop_day, format_shop_report
from kamerachi.shop.runner import door_pass, run_shop_worker
from kamerachi.storage import Storage
from tests.shop_fixtures import shop_config
from tests.test_worker import FakeReader

TZ = ZoneInfo("Asia/Tashkent")
T0 = datetime(2026, 11, 12, 10, 0, tzinfo=TZ).timestamp()
W, H = 200, 100
DOOR = [[0.2, 0.2], [0.8, 0.2], [0.8, 0.8], [0.2, 0.8]]  # markaz chizig'i y = 0.5


def door_config(inward: str = "down"):  # noqa: ANN201
    return shop_config(cameras=[{
        "id": "eshik", "name": "Eshik kamerasi", "camera_url": "0",
        "zones": [{"id": "kirish", "name": "Kirish", "kind": "door", "polygon": DOOR, "inward": inward}],
    }])


def person(x: float, foot_y: float) -> Box:
    """Oyoq nuqtasi (x, foot_y) normallashtirilgan; ramka balandligi 30 px."""
    return Box(x * W - 8, foot_y * H - 30, x * W + 8, foot_y * H, 0.9)


def walk(counter: DoorCounter, ys: list[float], x: float = 0.5, t0: float = T0) -> list:
    events = []
    for i, y in enumerate(ys):
        events += counter.update([person(x, y)], W, H, t0 + i * 0.25)
    return events


def test_side_hysteresis_and_step() -> None:
    zone = ShopZone(id="k", name="K", kind="door", polygon=tuple(map(tuple, DOOR)), inward="down")
    assert [side(zone, (0.5, y)) for y in (0.3, 0.45, 0.55, 0.7)] == [-1, 0, 0, 1]  # oraliq ±0.09
    assert step(zone, -1, (0.5, 0.4), (0.5, 0.65)) == (1, "in")
    assert step(zone, 1, (0.5, 0.65), (0.5, 0.35)) == (-1, "out")
    assert step(zone, -1, (0.5, 0.3), (0.5, 0.52)) == (-1, None)  # oraliqda — tomon o'zgarmaydi
    assert step(zone, None, (0.5, 0.5), (0.5, 0.7)) == (1, None)  # birinchi ko'rinish — sanalmaydi
    assert step(zone, -1, (0.95, 0.3), (0.95, 0.7)) == (1, None)  # eshikdan tashqarida o'tdi
    left = ShopZone(id="k", name="K", kind="door", polygon=tuple(map(tuple, DOOR)), inward="left")
    assert step(left, -1, (0.65, 0.5), (0.35, 0.5)) == (1, "in")


def test_walk_in_then_out_and_jitter_counted_once() -> None:
    camera = door_config().shop.cameras[0]
    counter = DoorCounter(camera)
    events = walk(counter, [0.3, 0.4, 0.48, 0.52, 0.49, 0.53, 0.6, 0.7])  # chiziq ustida tebrandi
    assert [e.direction for e in events] == ["in"]
    back = walk(counter, [0.6, 0.5, 0.45, 0.3], t0=T0 + 2.5)
    assert [e.direction for e in back] == ["out"]


def test_two_people_cross_in_opposite_directions_and_tracks_expire() -> None:
    counter = DoorCounter(door_config().shop.cameras[0])
    events = []
    for i, (a, b) in enumerate([(0.35, 0.65), (0.45, 0.55), (0.55, 0.45), (0.65, 0.35)]):
        events += counter.update([person(0.3, a), person(0.7, b)], W, H, T0 + i * 0.25)
    assert sorted(e.direction for e in events) == ["in", "out"]
    # uzoq vaqt ko'rinmagan kuzatuv o'chadi — yangi odam yangi kuzatuv
    assert counter.update([person(0.5, 0.45)], W, H, T0 + 10) == ()
    assert counter.update([], W, H, T0 + 10.2) == ()


def test_teleport_is_not_a_crossing() -> None:
    counter = DoorCounter(door_config().shop.cameras[0])
    counter.update([person(0.25, 0.3)], W, H, T0)
    assert counter.update([person(0.75, 0.7)], W, H, T0 + 0.25) == ()  # boshqa odam (juda uzoq sakrash)


def test_camera_without_door_zone_is_noop() -> None:
    assert DoorCounter(shop_config().shop.cameras[0]).update([person(0.5, 0.5)], W, H, T0) == ()


class SeqDetector:
    def __init__(self, ys: list[float]) -> None:
        self.ys = ys
        self.i = 0

    def detect(self, image, score_threshold=None):  # noqa: ANN001, ANN201
        y = self.ys[min(self.i, len(self.ys) - 1)]
        self.i += 1
        return (person(0.5, y),)


def test_door_pass_counts_and_stores() -> None:
    config = door_config()
    detector = SeqDetector([0.3, 0.45, 0.55, 0.7])
    doors = {"eshik": DoorCounter(config.shop.cameras[0])}
    image = np.zeros((H, W, 3), np.uint8)
    last: dict[str, float] = {}
    with Storage(":memory:") as storage:
        for i in range(4):
            readers = {"eshik": FakeReader("eshik", "", Frame(image, T0 + i * 0.25))}
            last = door_pass(config.shop.cameras, readers, detector, storage, doors, T0 + i * 0.25 + 0.1, last)
        last = door_pass(config.shop.cameras, readers, detector, storage, doors, T0 + 2, last)  # o'sha kadr
        assert detector.i == 4
        assert storage.door_between("eshik", "kirish", 0, T0 + 10) == ((T0 + 0.75, "in"),)  # chiziqdan to'liq o'tgan kadr


def test_worker_runs_door_camera_faster() -> None:
    config = door_config()
    now = [T0]
    stop = threading.Event()
    detector = SeqDetector([0.3 + 0.02 * i for i in range(40)])

    def clock() -> float:
        now[0] += 0.125
        if now[0] > T0 + 8:
            stop.set()
        return now[0]

    class Live(FakeReader):
        def latest(self):  # noqa: ANN201
            return Frame(np.zeros((H, W, 3), np.uint8), now[0])

    with Storage(":memory:") as storage:
        run_shop_worker(config, storage, detector, stop, notify=lambda *a: None,
                        reader_factory=lambda cid, url: Live(cid, url, None), clock=clock, wait=lambda _: None)
        assert [d for _, d in storage.door_between("eshik", "kirish", 0, T0 + 100)] == ["in"]
        zone_rows = storage.zone_between("eshik", "kirish", 0, T0 + 100)
    assert detector.i > 3 * len(zone_rows)  # eshik tez tahlil qilinadi, zona sanog'i esa sekin yoziladi


def test_reports_show_doors() -> None:
    config = door_config()
    day = date(2026, 11, 12)
    with Storage(":memory:") as storage:
        storage.add_door_events([("eshik", "kirish", T0 + i * 60, "in") for i in range(30)]
                                + [("eshik", "kirish", T0 + 3600 * 2, "in"), ("eshik", "kirish", T0 + 100, "out")])
        text = format_shop_report(config, compute_shop_day(config, storage, day))
        period = format_period(config, compute_period(config, storage, date(2026, 11, 9), day), "haftalik hisobot")
        box = ReaderBox()
        box.attach({"eshik": FakeReader("eshik", "", Frame(np.zeros((H, W, 3), np.uint8), T0 + 3600 * 3 - 1))})
        box.detector = SeqDetector([0.1])
        now_text = shop_now(config, storage, box, T0 + 3600 * 3)[0].text
    assert "🚪 Eshik kamerasi · Kirish" in text and "Kirdi: 31 kishi, chiqdi: 1" in text
    assert "Eng ko'p kirilgan soat: 10:00–11:00 (30 kishi)" in text
    assert "Kirdi: 31 kishi (kuniga o'rtacha 31)" in period and "Eng ko'p kelgan kun: 12.11 (Pa)" in period
    assert "Kirish — bugun 31 kishi kirdi" in now_text


def test_panel_door_zone() -> None:
    raw = upsert_camera(set_business({}, "shop"), "c1", "Eshik", "0")
    zones = [{"name": "Kirish", "kind": "door", "polygon": DOOR, "inward": "up"}]
    assert set_zones(raw, "c1", zones)["shop"]["cameras"][0]["zones"][0]["inward"] == "up"
    import pytest

    from kamerachi.panel.rooms import RoomError

    with pytest.raises(RoomError):
        set_zones(raw, "c1", [{**zones[0], "inward": "diagonal"}])
