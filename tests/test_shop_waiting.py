"""Kassa bo'sh, mijoz kutyapti: post zonasi bo'sh + bog'langan navbatda odam bor."""

from datetime import date, datetime

import pytest
from pydantic import ValidationError

from kamerachi.config import AppConfig
from kamerachi.modules import MODULES
from kamerachi.shop.config import served_queues
from kamerachi.shop.report import compute_shop_day, format_shop_report
from kamerachi.storage import Storage
from tests.shop_fixtures import KASSA, NAVBAT, shop_config, shop_dict
from tests.test_shop_watch import MIN, T0, TZ, feed, make_watcher


def _waiting(alerts) -> list:
    return [a for a in alerts if a.kind == "customer_waiting"]


def test_empty_post_with_customer_alerts_after_a_minute() -> None:
    watcher = make_watcher()
    early, ts = feed(watcher, T0, 0.9, kassa=0, navbat=2)
    assert _waiting(early) == []
    alerts, _ = feed(watcher, ts, 0.5, kassa=0, navbat=2)
    found = _waiting(alerts)
    assert len(found) == 1
    assert found[0].zone_id == "kassa" and "kassir" in found[0].text and "2 kishi" in found[0].text


def test_no_customer_or_staffed_post_is_silent() -> None:
    nobody, _ = feed(make_watcher(), T0, 3, kassa=0, navbat=0)
    staffed, _ = feed(make_watcher(), T0, 1.5, kassa=1, navbat=3)
    assert _waiting(nobody) == [] and _waiting(staffed) == []


def test_brief_return_resets_the_timer() -> None:
    watcher = make_watcher()
    alerts = []
    ts = T0
    for _ in range(4):  # 40 s kutish, 10 s kassir qaytdi — hech qachon 60 s ketma-ket emas
        part, ts = feed(watcher, ts, 40 / MIN, kassa=0, navbat=1)
        alerts += part
        part, ts = feed(watcher, ts, 10 / MIN, kassa=1, navbat=1)
        alerts += part
    assert _waiting(alerts) == []


def test_cooldown_then_alerts_again() -> None:
    watcher = make_watcher(alert_cooldown_min=15)
    first, ts = feed(watcher, T0, 1.5, kassa=0, navbat=1)
    _, ts = feed(watcher, ts, 1, kassa=1, navbat=0)
    soon, ts = feed(watcher, ts, 2, kassa=0, navbat=1)
    assert len(_waiting(first)) == 1 and _waiting(soon) == []
    _, ts = feed(watcher, ts, 12, kassa=1, navbat=0)
    later, _ = feed(watcher, ts, 1.5, kassa=0, navbat=1)
    assert len(_waiting(later)) == 1


def test_disabled_and_closed_hours() -> None:
    off, _ = feed(make_watcher(waiting_alert=False), T0, 3, kassa=0, navbat=2)
    night = datetime(2026, 11, 12, 22, 0, tzinfo=TZ).timestamp()
    closed, _ = feed(make_watcher(), night, 3, kassa=0, navbat=2)
    assert _waiting(off) == [] and _waiting(closed) == []


def test_waiting_threshold_is_configurable() -> None:
    alerts, _ = feed(make_watcher(waiting_alert_sec=30), T0, 0.7, kassa=0, navbat=1)
    assert len(_waiting(alerts)) == 1


def _two_posts(**kassa_extra) -> AppConfig:
    raw = shop_dict()
    raw["shop"]["cameras"][0]["zones"] = [
        {"id": "kassa", "name": "Kassa", "kind": "post", "polygon": KASSA, "max_empty_min": 5, **kassa_extra},
        {"id": "tarqatish", "name": "Tarqatish", "kind": "post", "polygon": KASSA, "max_empty_min": 5},
        {"id": "navbat", "name": "Navbat", "kind": "queue", "polygon": NAVBAT, "max_people": 3},
    ]
    return AppConfig.model_validate(raw)


def test_linking_auto_explicit_and_invalid() -> None:
    camera = shop_config().shop.cameras[0]
    assert served_queues(camera, camera.zones[0]) == ("navbat",)  # bitta post — avtomatik
    ambiguous = _two_posts().shop.cameras[0]
    assert served_queues(ambiguous, ambiguous.zones[0]) == ()  # ikki post — qaysi ekanini bilmaymiz
    explicit = _two_posts(serves=["navbat"]).shop.cameras[0]
    assert served_queues(explicit, explicit.zones[0]) == ("navbat",)
    assert served_queues(explicit, explicit.zones[1]) == ()
    with pytest.raises(ValidationError, match="serves"):
        _two_posts(serves=["yoq"])


def test_waiting_is_a_shop_module() -> None:
    module = next(m for m in MODULES if m.id == "waiting")
    assert module.path == ("shop", "waiting_alert") and module.default and module.businesses == ("shop",)


def test_daily_report_counts_waiting_minutes() -> None:
    config = shop_config()
    day = date(2026, 11, 12)
    with Storage(":memory:") as storage:
        for minute in range(10):  # 10:00–10:10: 3 daqiqa kassa bo'sh + mijoz, qolgani kassir bor
            ts = T0 + minute * MIN
            empty = minute < 3
            for second in range(0, 60, 10):
                storage.add_zone_counts("kassa-cam", ts + second, {"kassa": 0 if empty else 1, "navbat": 1})
        report = compute_shop_day(config, storage, day)
    kassa = next(z for z in report.zones if z.zone.id == "kassa")
    assert kassa.waiting_minutes == 3
    assert "Mijoz kassirsiz kutdi: 3 daqiqa" in format_shop_report(config, report)


def test_serves_only_on_post_zones() -> None:
    raw = shop_dict()
    raw["shop"]["cameras"][0]["zones"][1]["serves"] = ["navbat"]
    with pytest.raises(ValidationError, match="faqat post"):
        AppConfig.model_validate(raw)


def test_panel_keeps_and_validates_serves() -> None:
    from kamerachi.panel.business import set_business, set_zones, upsert_camera
    from kamerachi.panel.rooms import RoomError

    rect = [[0, 0], [1, 0], [1, 1], [0, 1]]
    raw = upsert_camera(set_business({}, "restaurant"), "c1", "Kassa", "0")
    zones = [
        {"id": "z1", "name": "Kassa", "kind": "post", "polygon": rect, "serves": ["z3"]},
        {"id": "z2", "name": "Tarqatish", "kind": "post", "polygon": rect},
        {"id": "z3", "name": "Navbat", "kind": "queue", "polygon": rect},
    ]
    saved = set_zones(raw, "c1", zones)["shop"]["cameras"][0]["zones"]
    assert saved[0]["serves"] == ["z3"] and "serves" not in saved[1]
    with pytest.raises(RoomError):
        set_zones(raw, "c1", [{**zones[0], "serves": "z3"}, zones[2]])


def test_waiting_alert_comes_with_photo() -> None:
    from kamerachi.camera import Frame
    from kamerachi.geometry import Box
    from kamerachi.shop.runner import make_guards, shop_collect_once
    from kamerachi.shop.watch import ShopWatcher
    from tests.test_shop_guard import SCENE
    from tests.test_worker import FakeDetector, FakeReader

    config = shop_config()
    guards = make_guards(config)
    watcher = ShopWatcher(config.shop, TZ)
    customer = Box(140, 50, 160, 95, 0.9)  # o'ng-past chorak — navbat zonasi, kassa bo'sh
    found, last = [], {}
    with Storage(":memory:") as storage:
        for step in range(15):
            ts = T0 + step * 5
            readers = {c.id: FakeReader(c.id, "", Frame(SCENE, ts)) for c in config.shop.cameras}
            _, last, alerts = shop_collect_once(
                config.shop.cameras, readers, FakeDetector((customer,)), storage, watcher, ts, last, None, guards)
            found += _waiting(alerts)
    assert len(found) == 1 and found[0].photo and found[0].photo[:2] == b"\xff\xd8"


def test_panel_drops_link_to_deleted_queue() -> None:
    from kamerachi.panel.business import set_business, set_zones, upsert_camera

    rect = [[0, 0], [1, 0], [1, 1], [0, 1]]
    raw = upsert_camera(set_business({}, "restaurant"), "c1", "Kassa", "0")
    zones = [
        {"id": "z1", "name": "Kassa", "kind": "post", "polygon": rect, "serves": ["z3", "z2"]},
        {"id": "z2", "name": "Tarqatish", "kind": "post", "polygon": rect},
    ]
    saved = set_zones(raw, "c1", zones)["shop"]["cameras"][0]["zones"]
    assert "serves" not in saved[0]  # z3 o'chirilgan, z2 navbat emas — config buzilmasin


def test_panel_api_saves_serves(tmp_path) -> None:
    from tests.panel_fixtures import ROOM, H, logged_in, make_ctx

    ctx = make_ctx(tmp_path)
    client = logged_in(ctx)
    assert client.put("/api/business", json={"business": "restaurant"}, headers=H).status_code == 200
    assert client.post("/api/shop/cameras", json={**ROOM, "id": "c1", "name": "Kassa"}, headers=H).status_code == 200
    rect = [[0, 0], [1, 0], [1, 1], [0, 1]]
    body = {"zones": [
        {"id": "z1", "name": "Kassa", "kind": "post", "polygon": rect, "serves": ["z3"]},
        {"id": "z2", "name": "Tarqatish", "kind": "post", "polygon": rect},
        {"id": "z3", "name": "Navbat", "kind": "queue", "polygon": rect},
    ]}
    response = client.put("/api/shop/cameras/c1/zones", json=body, headers=H)
    assert response.status_code == 200, response.text
    config = ctx.config_file.load()
    camera = config.shop.cameras[0]
    assert served_queues(camera, camera.zones[0]) == ("z3",)


def test_camera_gap_keeps_cooldown() -> None:
    watcher = make_watcher(alert_cooldown_min=15)
    first, ts = feed(watcher, T0, 1.5, kassa=0, navbat=1)
    # kamera 3 daqiqa uzildi, keyin yana bo'sh kassa + mijoz — sovish muddati hali tugamagan
    again, _ = feed(watcher, ts + 3 * MIN, 2, kassa=0, navbat=1)
    assert len(_waiting(first)) == 1 and _waiting(again) == []


def test_report_without_queue_data_makes_no_claim() -> None:
    config = shop_config()
    with Storage(":memory:") as storage:
        for second in range(0, 600, 10):
            storage.add_zone_counts("kassa-cam", T0 + second, {"kassa": 1})  # navbat sanog'i yo'q
        text = format_shop_report(config, compute_shop_day(config, storage, date(2026, 11, 12)))
    assert "kutmadi" not in text and "kutdi" not in text
