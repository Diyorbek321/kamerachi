from dataclasses import dataclass

import cv2
import numpy as np
import pytest

from kamerachi.view_guard import (
    BLUR_CONFIRM_SEC,
    CHECK_EVERY_SEC,
    MOVED_CONFIRM_SEC,
    RELEARN_SEC,
    ViewWatch,
    fingerprint,
    is_infrared,
    sharpness,
    similarity,
)


@dataclass(frozen=True)
class Cam:
    id: str = "c1"
    name: str = "Kassa"


CAM = Cam()


def _scene(seed: int) -> np.ndarray:
    """Xona o'xshash sahna: katta bloklar (mebel, devor) — 360x640 rangli kadr."""
    blocks = np.random.default_rng(seed).integers(30, 230, (9, 16, 3)).astype(np.uint8)
    return cv2.resize(blocks, (640, 360), interpolation=cv2.INTER_NEAREST)


def _turned(image: np.ndarray, angle: float = 20.0, zoom: float = 1.2) -> np.ndarray:
    matrix = cv2.getRotationMatrix2D((320, 180), angle, zoom)
    return cv2.warpAffine(image, matrix, (640, 360), borderMode=cv2.BORDER_REFLECT)


SCENE = _scene(1)
OTHER = _turned(SCENE)  # kamera boshqa tomonga burilgan
BLURRED = cv2.GaussianBlur(SCENE, (0, 0), 12)


def _feed(watch: ViewWatch, image: np.ndarray, start: float, seconds: float) -> list:
    alerts = []
    t = start
    while t <= start + seconds:
        alerts.extend(watch.observe(CAM, t, image))
        t += CHECK_EVERY_SEC
    return alerts


def test_same_scene_is_similar_other_is_not() -> None:
    ref = fingerprint(SCENE)
    assert similarity(ref, fingerprint(SCENE)) > 0.95
    assert similarity(ref, fingerprint(OTHER)) < 0.35


def test_lighting_change_keeps_view_similar() -> None:
    darker = (SCENE * 0.6).astype(np.uint8)
    assert similarity(fingerprint(SCENE), fingerprint(darker)) > 0.9
    # Kontrastdan qat'i nazar: xira emas
    assert sharpness(darker) > 0.7 * sharpness(SCENE)


def test_person_in_front_is_not_a_moved_view() -> None:
    person = SCENE.copy()
    person[60:360, 250:400] = (90, 60, 40)
    assert similarity(fingerprint(SCENE), fingerprint(person)) > 0.6


def test_blur_lowers_sharpness() -> None:
    assert sharpness(BLURRED) < 0.35 * sharpness(SCENE)


def test_infrared_frame_detected() -> None:
    gray = cv2.cvtColor(cv2.cvtColor(SCENE, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)
    assert is_infrared(gray) and not is_infrared(SCENE)


def test_moved_camera_alert_once_then_back() -> None:
    watch = ViewWatch()
    assert _feed(watch, SCENE, 0, 120) == []
    alerts = _feed(watch, OTHER, 200, MOVED_CONFIRM_SEC + CHECK_EVERY_SEC)
    assert [a.kind for a in alerts] == ["camera_moved"]
    assert "Kassa" in alerts[0].text and alerts[0].camera_id == "c1"
    back = _feed(watch, SCENE, 1000, 60)
    assert [a.kind for a in back] == ["camera_view_ok"]


def test_short_occlusion_is_silent() -> None:
    watch = ViewWatch()
    _feed(watch, SCENE, 0, 60)
    assert _feed(watch, OTHER, 100, MOVED_CONFIRM_SEC / 2) == []
    assert _feed(watch, SCENE, 400, 60) == []


def test_blurry_camera_alert_then_sharp() -> None:
    watch = ViewWatch()
    _feed(watch, SCENE, 0, 60)
    alerts = _feed(watch, BLURRED, 100, BLUR_CONFIRM_SEC + CHECK_EVERY_SEC)
    assert [a.kind for a in alerts] == ["camera_blurry"]
    assert [a.kind for a in _feed(watch, SCENE, 2000, 60)] == ["camera_sharp"]


def test_new_view_is_relearned_silently() -> None:
    watch = ViewWatch()
    _feed(watch, SCENE, 0, 60)
    _feed(watch, OTHER, 100, MOVED_CONFIRM_SEC + CHECK_EVERY_SEC)
    start = 100 + MOVED_CONFIRM_SEC + 2 * CHECK_EVERY_SEC
    assert _feed(watch, OTHER, start, RELEARN_SEC + CHECK_EVERY_SEC) == []
    # Yangi ko'rinish asos bo'ldi — endi eski ko'rinish "burilgan" hisoblanadi
    later = start + RELEARN_SEC + 2 * CHECK_EVERY_SEC
    assert [a.kind for a in _feed(watch, SCENE, later, MOVED_CONFIRM_SEC + CHECK_EVERY_SEC)] == ["camera_moved"]


@pytest.mark.parametrize("frame", [
    np.zeros((360, 640, 3), dtype=np.uint8),  # qorong'i
    cv2.cvtColor(cv2.cvtColor(OTHER, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR),  # tungi IK rejim
])
def test_dark_and_infrared_frames_are_skipped(frame: np.ndarray) -> None:
    watch = ViewWatch()
    _feed(watch, SCENE, 0, 60)
    assert _feed(watch, frame, 100, MOVED_CONFIRM_SEC * 2) == []


def test_checks_are_throttled() -> None:
    watch = ViewWatch()
    watch.observe(CAM, 0, SCENE)
    # Oraliqdagi kadrlar tahlil qilinmaydi — hatto boshqa sahna bo'lsa ham hisob boshlanmaydi
    for t in range(1, int(CHECK_EVERY_SEC)):
        assert watch.observe(CAM, t, OTHER) == ()


def test_camera_health_reports_moved_view_even_when_closed() -> None:
    from kamerachi.shop.guard import CameraHealth

    health = CameraHealth()
    alerts = []
    t = 0.0
    for image, seconds in ((SCENE, 60), (OTHER, MOVED_CONFIRM_SEC + CHECK_EVERY_SEC)):
        end = t + seconds
        while t <= end:
            alerts.extend(health.observe(CAM, True, t, image, False))
            t += CHECK_EVERY_SEC
    assert [a.kind for a in alerts] == ["camera_moved"]


def test_education_worker_reports_moved_camera() -> None:
    import threading

    from kamerachi.camera import Frame
    from kamerachi.config import AppConfig
    from kamerachi.storage import Storage
    from kamerachi.worker import run_worker
    from tests.test_worker import FakeDetector, FakeReader

    config = AppConfig.model_validate({"rooms": [{"id": "r1", "name": "101-xona", "camera_url": "0",
                                                   "teacher_zone": [[0, 0], [1, 0], [1, 1]]}]})
    now = [0.0]
    stop = threading.Event()
    sent = []

    def clock() -> float:
        now[0] += CHECK_EVERY_SEC
        if now[0] > 120 + MOVED_CONFIRM_SEC + 2 * CHECK_EVERY_SEC:
            stop.set()
        return now[0]

    class TurningReader(FakeReader):
        def latest(self):
            return Frame(SCENE if now[0] < 120 else OTHER, now[0])

    with Storage(":memory:") as storage:
        run_worker(config, storage, FakeDetector(()), stop,
                   reader_factory=lambda rid, url: TurningReader(rid, url, None), clock=clock,
                   notify=lambda text, photo: sent.append(text))
    assert len(sent) == 1 and "101-xona" in sent[0] and "burilgan" in sent[0]


def test_shop_moved_alert_has_photo() -> None:
    from kamerachi.camera import Frame
    from kamerachi.shop.runner import make_guards, shop_collect_once
    from kamerachi.shop.watch import ShopWatcher
    from kamerachi.storage import Storage
    from tests.shop_fixtures import shop_config
    from tests.test_shop_guard import DAY, TZ
    from tests.test_worker import FakeDetector, FakeReader

    config = shop_config()
    guards = make_guards(config)
    watcher = ShopWatcher(config.shop, TZ)
    found, last = [], {}
    with Storage(":memory:") as storage:
        step = 0
        while step * CHECK_EVERY_SEC <= 60 + MOVED_CONFIRM_SEC + CHECK_EVERY_SEC:
            ts = DAY + step * CHECK_EVERY_SEC
            image = SCENE if step * CHECK_EVERY_SEC < 60 else OTHER
            readers = {c.id: FakeReader(c.id, "", Frame(image, ts)) for c in config.shop.cameras}
            _, last, alerts = shop_collect_once(
                config.shop.cameras, readers, FakeDetector(()), storage, watcher, ts, last, None, guards)
            found += [a for a in alerts if a.kind == "camera_moved"]
            step += 1
    assert len(found) == len(config.shop.cameras)
    assert all(a.photo and a.photo[:2] == b"\xff\xd8" for a in found)


def test_turned_and_blurry_reports_moved_not_blur() -> None:
    watch = ViewWatch()
    _feed(watch, SCENE, 0, 60)
    turned_blurry = cv2.GaussianBlur(OTHER, (0, 0), 12)
    alerts = _feed(watch, turned_blurry, 100, BLUR_CONFIRM_SEC + CHECK_EVERY_SEC)
    assert [a.kind for a in alerts] == ["camera_moved"]


def test_isolated_low_samples_do_not_add_up() -> None:
    watch = ViewWatch()
    _feed(watch, SCENE, 0, 60)
    alerts = []
    for i in range(40):  # olomon har zamonda kadrni to'sadi — ketma-ket emas
        image = OTHER if i % 2 == 0 else SCENE
        alerts.extend(watch.observe(CAM, 100 + i * CHECK_EVERY_SEC, image))
    assert alerts == []


def test_gap_resets_moved_timer() -> None:
    watch = ViewWatch()
    _feed(watch, SCENE, 0, 60)
    watch.observe(CAM, 100, OTHER)
    # kamera uzildi (observe chaqirilmadi), keyin bitta past namuna — hisob boshidan
    assert watch.observe(CAM, 100 + MOVED_CONFIRM_SEC + 60, OTHER) == ()


def test_lasting_blur_is_relearned_silently() -> None:
    watch = ViewWatch()
    _feed(watch, SCENE, 0, 60)
    _feed(watch, BLURRED, 100, BLUR_CONFIRM_SEC + CHECK_EVERY_SEC)
    start = 100 + BLUR_CONFIRM_SEC + 2 * CHECK_EVERY_SEC
    assert _feed(watch, BLURRED, start, RELEARN_SEC + CHECK_EVERY_SEC) == []
    # Xira ko'rinish asos bo'ldi — tozalangandan keyin ortiqcha "tiniq" xabari yo'q
    assert _feed(watch, SCENE, start + RELEARN_SEC + 2 * CHECK_EVERY_SEC, 60) == []


def test_shop_moved_alert_survives_person_finder_error(monkeypatch) -> None:
    from kamerachi.camera import Frame
    from kamerachi.shop import runner
    from kamerachi.shop.watch import ShopWatcher
    from kamerachi.storage import Storage
    from tests.shop_fixtures import shop_config
    from tests.test_shop_guard import DAY, TZ
    from tests.test_worker import FakeDetector, FakeReader

    def broken(*args, **kwargs):
        raise RuntimeError("detector")

    monkeypatch.setattr(runner, "find_people", broken)
    config = shop_config()
    guards = runner.make_guards(config)
    assert guards.blur  # yuzlarni xiralashtirish yoqilgan bo'lsa — rasmsiz, faqat matn
    watcher = ShopWatcher(config.shop, TZ)
    found, last = [], {}
    with Storage(":memory:") as storage:
        step = 0
        while step * CHECK_EVERY_SEC <= 60 + MOVED_CONFIRM_SEC + CHECK_EVERY_SEC:
            ts = DAY + step * CHECK_EVERY_SEC
            image = SCENE if step * CHECK_EVERY_SEC < 60 else OTHER
            readers = {c.id: FakeReader(c.id, "", Frame(image, ts)) for c in config.shop.cameras}
            _, last, alerts = runner.shop_collect_once(
                config.shop.cameras, readers, FakeDetector(()), storage, watcher, ts, last, None, guards)
            found += [a for a in alerts if a.kind == "camera_moved"]
            step += 1
    assert len(found) == len(config.shop.cameras) and all(a.photo is None for a in found)
