from datetime import date, datetime
from zoneinfo import ZoneInfo

import numpy as np

from kamerachi.camera import Frame
from kamerachi.config import FacesConfig
from kamerachi.faces import FaceBox
from kamerachi.geometry import Box
from kamerachi.shop.identify import StaffFaces, identify_staff
from kamerachi.shop.report import compute_shop_day, format_shop_report
from kamerachi.shop.runner import shop_collect_once
from kamerachi.shop.staff_report import attribute_minutes, compute_staff_day
from kamerachi.shop.watch import ShopWatcher
from kamerachi.storage import Sighting, Storage
from tests.shop_fixtures import KASSA, NAVBAT, shop_config
from tests.test_worker import FakeDetector, FakeReader

TZ = ZoneInfo("Asia/Tashkent")
DAY = date(2026, 11, 12)
OPEN = datetime(2026, 11, 12, 9, 0, tzinfo=TZ).timestamp()
IMAGE = np.zeros((100, 200, 3), dtype=np.uint8)  # 200x100: kassa — chap yarm
CASHIER = Box(10, 5, 30, 40, 0.9)


def _vec(seed: int) -> np.ndarray:
    v = np.zeros(128, dtype=np.float32)
    v[seed] = 1.0
    return v


class FakeFaces:
    """Yuzlar oldindan berilgan: (x, y, o'lcham, embedding)."""

    def __init__(self, faces: list[tuple[float, float, float, np.ndarray]]) -> None:
        self.faces = faces
        self.detect_calls = 0

    def detect(self, frame: np.ndarray) -> tuple[FaceBox, ...]:
        self.detect_calls += 1
        return tuple(FaceBox(x, y, s, s, 0.9, (i,)) for i, (x, y, s, _) in enumerate(self.faces))

    def embed(self, frame: np.ndarray, face: FaceBox) -> np.ndarray:
        return self.faces[int(face.raw[0])][3]


GALLERY = {"Dilnoza": np.stack([_vec(1)]), "Anvar": np.stack([_vec(2)])}
FACES = FacesConfig(enabled=True, min_face_px=20)


def staff_config(identify: bool = True):  # noqa: ANN201
    return shop_config(cameras=[{
        "id": "kassa-cam", "name": "Kassa kamerasi", "camera_url": "0",
        "zones": [
            {"id": "kassa", "name": "Kassa", "kind": "post", "polygon": KASSA, "max_empty_min": 5, "identify": identify},
            {"id": "navbat", "name": "Navbat", "kind": "queue", "polygon": NAVBAT, "max_people": 3},
        ],
    }])


# ---------- identify_staff ----------

def test_identifies_only_faces_inside_identify_zone() -> None:
    camera = staff_config().shop.camera("kassa-cam")
    faces = FakeFaces([(10, 10, 30, _vec(1)), (150, 60, 30, _vec(2))])  # Dilnoza kassada, Anvar navbatda
    result = identify_staff(camera, IMAGE, {"kassa": 1, "navbat": 1}, StaffFaces(faces, GALLERY, FACES), 5.0)
    assert [(s.zone_id, s.name) for s in result] == [("kassa", "Dilnoza")]


def test_no_face_work_when_zone_empty_or_disabled() -> None:
    faces = FakeFaces([(10, 10, 30, _vec(1))])
    camera = staff_config().shop.camera("kassa-cam")
    assert identify_staff(camera, IMAGE, {"kassa": 0}, StaffFaces(faces, GALLERY, FACES), 1.0) == ()
    off = staff_config(identify=False).shop.camera("kassa-cam")
    assert identify_staff(off, IMAGE, {"kassa": 1}, StaffFaces(faces, GALLERY, FACES), 1.0) == ()
    assert faces.detect_calls == 0  # mijozlar yuzi umuman tekshirilmadi


def test_small_or_unknown_faces_ignored() -> None:
    camera = staff_config().shop.camera("kassa-cam")
    staff = StaffFaces(FakeFaces([(10, 10, 10, _vec(1)), (20, 20, 30, _vec(9))]), GALLERY, FACES)
    assert identify_staff(camera, IMAGE, {"kassa": 1}, staff, 1.0) == ()


# ---------- ogohlantirish matni ismi bilan ----------

def test_alerts_use_recognized_name() -> None:
    config = staff_config()
    watcher = ShopWatcher(config.shop, TZ)
    t = OPEN + 3600
    watcher.observe("kassa-cam", {"kassa": 1, "navbat": 0}, t, {"kassa": "Dilnoza"})
    alerts = ()
    for minute in range(1, 7):
        alerts += watcher.observe("kassa-cam", {"kassa": 0, "navbat": 0}, t + minute * 60)
    assert any("Dilnoza 5 daqiqadan beri joyida yo'q" in a.text for a in alerts)
    back = ()
    for sec in (400, 420, 440):
        back += watcher.observe("kassa-cam", {"kassa": 1, "navbat": 0}, t + sec, {"kassa": "Dilnoza"})
    assert any("Dilnoza joyiga qaytdi" in a.text for a in back)


# ---------- runner ----------

def test_collect_once_stores_sightings() -> None:
    config = staff_config()
    readers = {"kassa-cam": FakeReader("kassa-cam", "", Frame(IMAGE, OPEN + 60))}
    staff = StaffFaces(FakeFaces([(10, 10, 30, _vec(1))]), GALLERY, FACES)
    with Storage(":memory:") as storage:
        shop_collect_once(config.shop.cameras, readers, FakeDetector((CASHIER,)), storage,
                          ShopWatcher(config.shop, TZ), OPEN + 61, {}, staff)
        assert [(s.name, s.zone_id) for s in storage.sightings_between(0, OPEN + 100)] == [("Dilnoza", "kassa")]


# ---------- hisobot ----------

def test_attribute_minutes_to_nearest_sighting() -> None:
    sightings = [Sighting("c", "z", 30.0, "A", 0.8), Sighting("c", "z", 600.0, "B", 0.8)]
    staffed = [1.0] * 12 + [None, 0.0]
    assert attribute_minutes(staffed, sightings, 0.0, window_min=5) == {"A": 5, "B": 7}
    assert attribute_minutes([1.0], [], 0.0, 5) == {}


def test_staff_day_report() -> None:
    config = staff_config()
    with Storage(":memory:") as storage:
        storage.add_teacher_faces("Dilnoza", [_vec(1)], 0.0)
        storage.add_teacher_faces("Anvar", [_vec(2)], 0.0)
        for minute in range(20, 80):  # 09:20–10:20 kassada
            ts = OPEN + minute * 60 + 10
            storage.add_zone_counts("kassa-cam", ts, {"kassa": 1, "navbat": 0})
            if minute % 4 == 0:
                storage.add_sightings([Sighting("kassa-cam", "kassa", ts, "Dilnoza", 0.8)])
        staff, absent = compute_staff_day(config, storage, DAY)
        assert absent == ("Anvar",)
        (dilnoza,) = staff
        assert dilnoza.late_min == 20 and dict(dilnoza.zone_minutes)["Kassa"] >= 55
        text = format_shop_report(config, compute_shop_day(config, storage, DAY))
    assert "👤 Xodimlar" in text and "Dilnoza: 09:20–10:16 ⚠️ kechikdi ~20 daq" in text
    assert "Kassa: " in text and "Bugun tanilmadi: Anvar" in text


def test_report_without_identify_has_no_staff_section() -> None:
    config = staff_config(identify=False)
    with Storage(":memory:") as storage:
        storage.add_teacher_faces("Anvar", [_vec(2)], 0.0)
        assert "Xodimlar" not in format_shop_report(config, compute_shop_day(config, storage, DAY))
