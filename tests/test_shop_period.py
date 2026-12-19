from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from kamerachi.autoreport import due_jobs, job_text, previous_month, run_due
from kamerachi.config import AppConfig, AutoReportConfig
from kamerachi.shop.period import compute_period, format_period
from kamerachi.storage import Sighting, Storage
from tests.shop_fixtures import KASSA, NAVBAT, shop_config

TZ = ZoneInfo("Asia/Tashkent")


def staff_config():  # noqa: ANN201
    return shop_config(closed_weekdays=[7], cameras=[{
        "id": "kassa-cam", "name": "Kassa kamerasi", "camera_url": "0",
        "zones": [
            {"id": "kassa", "name": "Kassa", "kind": "post", "polygon": KASSA, "max_empty_min": 5, "identify": True},
            {"id": "navbat", "name": "Navbat", "kind": "queue", "polygon": NAVBAT, "max_people": 3},
        ],
    }])


def _fill_day(storage: Storage, day: date, staffed_minutes: int, queue: int, late_min: int | None) -> None:
    """09:00 dan boshlab 60 daqiqa ma'lumot: birinchi `staffed_minutes` daqiqada kassada odam."""
    start = datetime(day.year, day.month, day.day, 9, 0, tzinfo=TZ).timestamp()
    for minute in range(60):
        ts = start + minute * 60 + 5
        storage.add_zone_counts("kassa-cam", ts, {"kassa": int(minute < staffed_minutes), "navbat": queue})
    if late_min is not None:
        storage.add_sightings([Sighting("kassa-cam", "kassa", start + late_min * 60 + 10, "Dilnoza", 0.8)])


def test_week_compares_with_previous_and_ranks_staff() -> None:
    config = staff_config()
    with Storage(":memory:") as storage:
        storage.add_teacher_faces("Dilnoza", [[0.0] * 128], 0.0)
        storage.add_teacher_faces("Anvar", [[0.0] * 128], 0.0)
        for i in range(7):  # o'tgan hafta: 02.11–08.11 — yomon
            _fill_day(storage, date(2026, 11, 2) + timedelta(days=i), 30, 0, None)
        for i in range(7):  # bu hafta: 09.11–15.11 — yaxshi, 11.11 eng yomon
            day = date(2026, 11, 9) + timedelta(days=i)
            _fill_day(storage, day, 20 if day.day == 11 else 55, 4 if day.day == 12 else 0, 12 if day.day == 10 else 0)
        report = compute_period(config, storage, date(2026, 11, 9), date(2026, 11, 15))
        text = format_period(config, report, "haftalik hisobot")
    assert report.open_days == 6  # yakshanba — dam olish
    kassa, navbat = report.zones
    assert kassa.days_with_data == 6 and kassa.worst_day == date(2026, 11, 11)
    assert navbat.long_queue_minutes == 60 and navbat.worst_day == date(2026, 11, 12)
    assert "🟢 ↑" in text and "Eng yomon kun: 11.11 (Ch)" in text and "Eng og'ir kun: 12.11 (Pa)" in text
    assert "🥇 Dilnoza: 6/6 kun, kechikdi 1 marta (o'rtacha 12 daq)" in text
    assert "Anvar: 0/6 kun" in text
    assert "Solishtirish: 02.11–08.11" in text


def test_empty_period_and_no_previous() -> None:
    config = shop_config()
    with Storage(":memory:") as storage:
        report = compute_period(config, storage, date(2026, 11, 9), date(2026, 11, 10), with_previous=False)
        text = format_period(config, report, "oylik hisobot")
    assert "ma'lumot yo'q" in text and "Solishtirish" not in text and report.staff == ()


def test_previous_month_and_monthly_job(monkeypatch) -> None:
    monkeypatch.setattr("kamerachi.autoreport.load_lessons", lambda config: ())
    assert previous_month(date(2026, 12, 1)) == (date(2026, 11, 1), date(2026, 11, 30))
    assert previous_month(date(2026, 3, 1)) == (date(2026, 2, 1), date(2026, 2, 28))
    cfg = AutoReportConfig()
    jobs = due_jobs(datetime(2026, 12, 1, 22, 0, tzinfo=TZ), cfg, lambda k, d: False, date(2026, 11, 1))
    assert ("monthly", date(2026, 12, 1)) in jobs
    off = AutoReportConfig(monthly=False)
    assert all(k != "monthly" for k, _ in due_jobs(datetime(2026, 12, 1, 22, 0, tzinfo=TZ), off, lambda k, d: False, None))
    with Storage(":memory:") as storage:
        text = job_text(shop_config(), storage, "monthly", date(2026, 12, 1))
        assert "oylik hisobot · 01.11–30.11.2026" in text and "Solishtirish: 01.10–31.10" in text
        edu = AppConfig.model_validate({"rooms": [{"id": "r1", "name": "101", "camera_url": "0",
                                                   "teacher_zone": [[0, 0], [1, 0], [1, 1]]}]})
        assert job_text(edu, storage, "monthly", date(2026, 12, 1)).startswith("📅 Oylik\n🏆")
        sent = []
        storage.mark_sent("init", "2026-11-01", 0)
        run_due(shop_config(), storage, datetime(2026, 12, 1, 22, 0, tzinfo=TZ), sent.append)
    assert any("oylik" in s for s in sent)
