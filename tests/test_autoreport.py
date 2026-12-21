import threading
from datetime import date, datetime, time
from pathlib import Path

import yaml

from kamerachi.autoreport import due_jobs, run_due, run_scheduler
from kamerachi.config import AppConfig, AutoReportConfig
from kamerachi.storage import Storage

from .conftest import config_dict

MON = date(2026, 11, 9)  # dushanba
CFG = AutoReportConfig()


def never(kind: str, day: date) -> bool:
    return False


def test_nothing_before_time() -> None:
    assert due_jobs(datetime(2026, 11, 10, 20, 59), CFG, never, None) == ()


def test_daily_after_time_and_weekly_on_monday() -> None:
    assert due_jobs(datetime(2026, 11, 10, 21, 0), CFG, never, None) == (("daily", date(2026, 11, 10)),)
    assert due_jobs(datetime(2026, 11, 9, 22, 0), CFG, never, None) == (("daily", MON), ("weekly", MON))


def test_catch_up_yesterday_when_pc_was_off() -> None:
    """Monoblok 20:30 da o'chirildi — ertasi kuni ertalab kechagi hisobot (va reyting) yuboriladi."""
    jobs = due_jobs(datetime(2026, 11, 10, 8, 0), CFG, never, since=MON)
    assert jobs == (("daily", MON), ("weekly", MON))
    # tizim bugun o'rnatilgan bo'lsa — kecha hisobga olinmaydi
    assert due_jobs(datetime(2026, 11, 10, 8, 0), CFG, never, since=date(2026, 11, 10)) == ()


def test_already_sent_and_weekly_disabled() -> None:
    sent = {("daily", MON), ("weekly", MON)}
    assert due_jobs(datetime(2026, 11, 9, 22, 0), CFG, lambda k, d: (k, d) in sent, None) == ()
    off = AutoReportConfig(weekly_rating_weekday=None)
    assert due_jobs(datetime(2026, 11, 9, 22, 0), off, never, None) == (("daily", MON),)


def test_yaml_time_without_quotes() -> None:
    cfg = AutoReportConfig.model_validate(yaml.safe_load("daily_at: 20:30"))
    assert cfg.daily_at == time(20, 30)


def make_config(tmp_path: Path) -> AppConfig:
    schedule = tmp_path / "s.csv"
    schedule.write_text("room_id,weekday,start,end,teacher,group\nroom-101,du,14:00,15:00,Aliyev,G\n")
    return AppConfig.model_validate(config_dict(schedule_file=str(schedule)))


def test_run_due_sends_once(tmp_path: Path) -> None:
    config = make_config(tmp_path)
    sent: list[str] = []
    now = datetime(2026, 11, 9, 21, 30, tzinfo=config.tz)
    with Storage(":memory:") as storage:
        assert run_due(config, storage, now, sent.append) == 2
        assert run_due(config, storage, now, sent.append) == 0  # qayta ishga tushirish takrorlamaydi
        assert storage.was_sent("daily", "2026-11-09")
        # ertasi kuni ertalab: kechagisi allaqachon yuborilgan, bugungisi hali vaqti emas
        assert run_due(config, storage, datetime(2026, 11, 10, 8, 0, tzinfo=config.tz), sent.append) == 0
    assert "darslar hisoboti" in sent[0] and "Aliyev" in sent[0]
    assert "reytingi" in sent[1]


def test_first_run_does_not_send_old_days_but_catches_up_later(tmp_path: Path) -> None:
    config = make_config(tmp_path)
    sent: list[str] = []
    with Storage(":memory:") as storage:
        run_due(config, storage, datetime(2026, 11, 9, 10, 0, tzinfo=config.tz), sent.append)
        assert sent == []  # o'rnatilgan kun ertalab: kechagi kun yuborilmaydi
        # monoblok 20:30 da o'chirildi, ertasi kuni 08:00 da yoqildi
        assert run_due(config, storage, datetime(2026, 11, 10, 8, 0, tzinfo=config.tz), sent.append) == 2


def test_scheduler_survives_send_error(tmp_path: Path) -> None:
    config = make_config(tmp_path)
    stop = threading.Event()
    calls: list[int] = []

    def failing(text: str) -> None:
        calls.append(1)
        if len(calls) >= 2:
            stop.set()
        raise RuntimeError("tarmoq yo'q")

    ts = datetime(2026, 11, 9, 21, 30, tzinfo=config.tz).timestamp()
    with Storage(":memory:") as storage:
        run_scheduler(config, storage, stop, failing, clock=lambda: ts, interval=0)
        assert not storage.was_sent("daily", "2026-11-09")  # yuborilmagani belgilanmadi — keyin qayta uriniladi
    assert len(calls) == 2


def test_rating_text_also_computes_previous_period(tmp_path: Path, monkeypatch) -> None:
    from datetime import date

    import kamerachi.autoreport as autoreport

    calls = []
    monkeypatch.setattr(autoreport, "compute_period",
                        lambda config, storage, lessons, last, days: calls.append((last, days)) or [])
    config = make_config(tmp_path)
    with Storage(":memory:") as storage:
        autoreport.rating_text(config, storage, date(2026, 11, 15), 7)
    assert calls == [(date(2026, 11, 15), 7), (date(2026, 11, 8), 7)]
