from datetime import datetime
from zoneinfo import ZoneInfo

from kamerachi.shop.watch import ShopWatcher, is_open
from tests.shop_fixtures import shop_config

TZ = ZoneInfo("Asia/Tashkent")
# 2026-11-12 payshanba, 10:00 — do'kon ochiq
T0 = datetime(2026, 11, 12, 10, 0, tzinfo=TZ).timestamp()
MIN = 60.0


def make_watcher(**overrides) -> ShopWatcher:
    config = shop_config(**overrides)
    return ShopWatcher(config.shop, config.tz)


def feed(watcher: ShopWatcher, start: float, minutes: float, kassa: int, navbat: int = 0, step: float = 5.0):
    """`minutes` davomida har `step` soniyada bir xil sanoq — qaytaradi: barcha xabarlar."""
    alerts = []
    ts = start
    while ts < start + minutes * MIN:
        alerts.extend(watcher.observe("kassa-cam", {"kassa": kassa, "navbat": navbat}, ts))
        ts += step
    return alerts, ts


def test_is_open_hours_and_days() -> None:
    shop = shop_config(closed_weekdays=[7]).shop
    assert is_open(datetime(2026, 11, 12, 9, 0, tzinfo=TZ), shop)
    assert not is_open(datetime(2026, 11, 12, 8, 59, tzinfo=TZ), shop)
    assert not is_open(datetime(2026, 11, 12, 21, 0, tzinfo=TZ), shop)
    assert not is_open(datetime(2026, 11, 15, 12, 0, tzinfo=TZ), shop)  # yakshanba — dam olish


def test_staffed_post_never_alerts() -> None:
    alerts, _ = feed(make_watcher(), T0, 30, kassa=1)
    assert alerts == []


def test_empty_post_alerts_once_after_limit_then_resolves() -> None:
    watcher = make_watcher()
    before, ts = feed(watcher, T0, 4.9, kassa=0)
    assert before == []
    after, ts = feed(watcher, ts, 5, kassa=0)
    assert len(after) == 1
    assert after[0].kind == "post_empty"
    assert "Kassa" in after[0].text and "5 daqiqa" in after[0].text

    back, _ = feed(watcher, ts, 1, kassa=1)
    assert [a.kind for a in back] == ["post_back"]
    assert "qaytdi" in back[0].text


def test_single_false_detection_does_not_close_incident() -> None:
    watcher = make_watcher()
    alerts, ts = feed(watcher, T0, 6, kassa=0)
    assert [a.kind for a in alerts] == ["post_empty"]
    # Bir lahzalik soxta "odam" — hali qaytdi deb hisoblanmaydi
    assert watcher.observe("kassa-cam", {"kassa": 1, "navbat": 0}, ts) == ()
    more, _ = feed(watcher, ts + 5, 3, kassa=0)
    assert more == []


def test_no_alerts_when_closed() -> None:
    watcher = make_watcher()
    night = datetime(2026, 11, 12, 22, 0, tzinfo=TZ).timestamp()
    alerts, _ = feed(watcher, night, 60, kassa=0, navbat=10)
    assert alerts == []


def test_camera_gap_restarts_timer() -> None:
    watcher = make_watcher()
    feed(watcher, T0, 1, kassa=0)
    # Kamera 20 daqiqa o'chiq bo'ldi, keyin bo'sh kassa ko'rindi — darhol xabar bermaydi
    alerts, _ = feed(watcher, T0 + 21 * MIN, 1, kassa=0)
    assert alerts == []


def test_long_queue_alerts_with_cooldown() -> None:
    watcher = make_watcher(queue_alert_after_min=2, alert_cooldown_min=15)
    short, ts = feed(watcher, T0, 1.5, kassa=1, navbat=5)
    assert short == []
    first, ts = feed(watcher, ts, 1, kassa=1, navbat=5)
    assert [a.kind for a in first] == ["queue"]
    assert "5 kishi" in first[0].text
    repeat, ts = feed(watcher, ts, 10, kassa=1, navbat=5)
    assert repeat == []  # cooldown ichida
    later, _ = feed(watcher, ts, 6, kassa=1, navbat=5)
    assert [a.kind for a in later] == ["queue"]


def test_queue_below_limit_resets() -> None:
    watcher = make_watcher(queue_alert_after_min=2)
    feed(watcher, T0, 1.5, kassa=1, navbat=4)
    _, ts = feed(watcher, T0 + 1.5 * MIN, 0.2, kassa=1, navbat=1)
    alerts, _ = feed(watcher, ts, 1.5, kassa=1, navbat=4)
    assert alerts == []


def test_unknown_camera_or_zone_is_ignored() -> None:
    watcher = make_watcher()
    assert watcher.observe("boshqa", {"kassa": 0}, T0) == ()
    assert watcher.observe("kassa-cam", {"yoq": 0}, T0) == ()
