from datetime import date, datetime
from zoneinfo import ZoneInfo

from kamerachi.autoreport import run_due
from kamerachi.shop.report import compute_shop_day, format_shop_report, minute_values, runs_of_empty, shop_daily_text
from kamerachi.storage import Storage, ZoneSample
from tests.shop_fixtures import shop_config

TZ = ZoneInfo("Asia/Tashkent")
DAY = date(2026, 11, 12)  # payshanba


def at(hour: int, minute: int, second: int = 0) -> float:
    return datetime(DAY.year, DAY.month, DAY.day, hour, minute, second, tzinfo=TZ).timestamp()


def fill(storage: Storage, camera: str, zone: str, start: float, minutes: int, persons: int) -> None:
    for m in range(minutes):
        for s in (0, 20, 40):
            storage.add_zone_counts(camera, start + m * 60 + s, {zone: persons})


def test_minute_values_and_runs() -> None:
    samples = [ZoneSample("c", "z", 0, 1), ZoneSample("c", "z", 30, 0), ZoneSample("c", "z", 125, 3)]
    assert minute_values(samples, 0, 4, max) == (1, None, 3, None)
    states = (True, False, False, None, False, False, False, True)
    assert runs_of_empty(states) == (2, 3)


def test_compute_day_post_queue_traffic() -> None:
    config = shop_config()
    with Storage(":memory:") as storage:
        # Kassa: 10:00–11:00 band, 11:00–11:12 bo'sh (12 daq), 11:12–12:00 band
        fill(storage, "kassa-cam", "kassa", at(10, 0), 60, 1)
        fill(storage, "kassa-cam", "kassa", at(11, 0), 12, 0)
        fill(storage, "kassa-cam", "kassa", at(11, 12), 48, 1)
        # Navbat: 18:00 da 15 daqiqa 5 kishi
        fill(storage, "kassa-cam", "navbat", at(18, 0), 15, 5)
        fill(storage, "kassa-cam", "navbat", at(18, 15), 10, 1)
        # Zal: 10–11 da 2 kishi, 18–19 da 9 kishi
        fill(storage, "zal-cam", "zal", at(10, 0), 60, 2)
        fill(storage, "zal-cam", "zal", at(18, 0), 60, 9)
        # Ish vaqtidan tashqari yozuv hisobga olinmaydi
        fill(storage, "kassa-cam", "kassa", at(22, 0), 30, 0)

        report = compute_shop_day(config, storage, DAY)

    stats = {s.zone.id: s for s in report.zones}
    kassa = stats["kassa"]
    assert kassa.data_minutes == 120 and kassa.staffed_minutes == 108
    assert kassa.coverage_pct == 90.0
    assert kassa.empty_incidents == 1 and kassa.longest_empty_min == 12

    navbat = stats["navbat"]
    assert navbat.long_queue_minutes == 15 and navbat.peak == 5

    zal = stats["zal"]
    assert zal.peak == 9
    assert zal.busiest_hour == 18 and zal.busiest_avg == 9.0


def test_format_report_reads_well() -> None:
    config = shop_config()
    with Storage(":memory:") as storage:
        fill(storage, "kassa-cam", "kassa", at(10, 0), 30, 1)
        fill(storage, "kassa-cam", "kassa", at(10, 30), 8, 0)
        fill(storage, "zal-cam", "zal", at(18, 0), 60, 9)
        text = format_shop_report(config, compute_shop_day(config, storage, DAY))
    assert "Baraka market" in text and "12.11.2026" in text
    assert "Kassa" in text and "79%" in text
    assert "1 marta" in text and "8 daqiqa" in text
    assert "18:00–19:00" in text
    assert "Navbat" in text and "ma'lumot yo'q" in text  # navbat kamerasidan sanoq yo'q


def test_closed_day_and_no_data() -> None:
    config = shop_config(closed_weekdays=[4])  # payshanba — dam olish
    with Storage(":memory:") as storage:
        assert "dam olish kuni" in shop_daily_text(config, storage, DAY)
    with Storage(":memory:") as storage:
        text = shop_daily_text(shop_config(), storage, DAY)
    assert text.count("ma'lumot yo'q") == 3


def test_autoreport_sends_shop_daily_and_weekly() -> None:
    config = shop_config()
    sent: list[str] = []
    monday_night = datetime(2026, 11, 16, 21, 30, tzinfo=TZ)  # dushanba — haftalik hisobot kuni
    with Storage(":memory:") as storage:
        storage.mark_sent("init", "2026-11-16", 0)
        assert run_due(config, storage, monday_night, sent.append) == 2
    assert "kunlik hisobot" in sent[0] and "haftalik hisobot · 10.11–16.11.2026" in sent[1]
    assert "O'qituvchilar" not in sent[1]
