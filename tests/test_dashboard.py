from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from kamerachi.analyzer import lesson_window
from kamerachi.config import AppConfig, DashboardConfig
from kamerachi.dashboard import COOKIE, session_value
from kamerachi.schedule import Lesson
from kamerachi.server import create_app
from kamerachi.storage import PresenceSample, Storage

from .conftest import config_dict

TOKEN = "dash-token-aaaaaaaaaaaa"
NOW = 1794222000.0  # 2026-11-09 16:00 +05:00 (dushanba)
SCHEDULE = "room_id,weekday,start,end,teacher,group\nroom-101,du,14:00,14:30,Aliyev <b>,G1\n"


class Clock:
    def __init__(self) -> None:
        self.now = NOW

    def __call__(self) -> float:
        return self.now


def make_config(tmp_path: Path, schedule: str | None = SCHEDULE) -> AppConfig:
    path = tmp_path / "schedule.csv"
    if schedule is not None:
        path.write_text(schedule, encoding="utf-8")
    return AppConfig.model_validate(
        config_dict(schedule_file=str(path), dashboard={"enabled": True, "token": TOKEN})
    )


@pytest.fixture
def env(tmp_path: Path):
    config = make_config(tmp_path)
    storage = Storage(":memory:")
    from datetime import date, time

    start = lesson_window(Lesson("room-101", 1, time(14), time(14, 30), "x", ""), date(2026, 11, 9), config.tz)[0]
    for m in range(30):
        storage.add_presence(PresenceSample("room-101", start + m * 60 + 5, 5, 1, badge=True))
    clock = Clock()
    yield TestClient(create_app(config, storage, clock=clock, monotonic=clock)), clock
    storage.close()


def login(client: TestClient, token: str = TOKEN):
    return client.post("/login", content=f"token={token}",
                       headers={"content-type": "application/x-www-form-urlencoded"},
                       follow_redirects=False)


def test_requires_login(env) -> None:
    client, _ = env
    for path in ("/dashboard", "/dashboard/rating"):
        response = client.get(path, follow_redirects=False)
        assert response.status_code == 303 and response.headers["location"] == "/login"
    assert "Dashboard tokenini" in client.get("/login").text


def test_wrong_token_and_rate_limit(env) -> None:
    client, clock = env
    assert login(client, "wrong-token").status_code == 401
    assert login(client).status_code == 429  # 1 soniya o'tmadi
    clock.now += 2
    assert login(client).status_code == 303


def test_cookie_is_hmac_httponly(env) -> None:
    client, _ = env
    response = login(client)
    cookie = response.headers["set-cookie"]
    assert TOKEN not in cookie and session_value(TOKEN) in cookie
    assert "HttpOnly" in cookie and "samesite=strict" in cookie.lower()


def test_day_view_escapes_and_scores(env) -> None:
    client, _ = env
    login(client)
    page = client.get("/dashboard?date=2026-11-09").text
    assert "Aliyev &lt;b&gt;" in page and "<b>," not in page
    assert "101-xona" in page and "100%" in page
    assert 'class="score s-' in page
    assert "jadvalda dars yo" in client.get("/dashboard?date=2026-11-10").text
    assert "09.11.2026" in client.get("/dashboard?date=garbage").text  # bugun (soat bo'yicha)


def test_rating_view(env) -> None:
    client, _ = env
    client.cookies.set(COOKIE, session_value(TOKEN))
    page = client.get("/dashboard/rating?days=30").text
    assert "Aliyev &lt;b&gt;" in page and "1/5" in page and "selected>30 kun" in page
    assert "03.11–09.11.2026" in client.get("/dashboard/rating?days=5").text  # ruxsat etilmagan → 7


def test_logout(env) -> None:
    client, _ = env
    response = client.post("/logout", follow_redirects=False)
    assert response.status_code == 303 and COOKIE in response.headers["set-cookie"]


def test_broken_schedule_shows_notice(tmp_path: Path) -> None:
    config = make_config(tmp_path, schedule=None)
    with Storage(":memory:") as storage:
        client = TestClient(create_app(config, storage))
        client.cookies.set(COOKIE, session_value(TOKEN))
        assert "jadvalini o&#x27;qib" in client.get("/dashboard").text
        assert "jadvalini o&#x27;qib" in client.get("/dashboard/rating").text


def test_dashboard_disabled_by_default(app_config) -> None:
    with Storage(":memory:") as storage:
        assert TestClient(create_app(app_config, storage)).get("/dashboard").status_code == 404


def test_enabled_requires_token() -> None:
    with pytest.raises(ValidationError):
        DashboardConfig(enabled=True)
    with pytest.raises(ValidationError):
        DashboardConfig(enabled=True, token="short")
    assert DashboardConfig(token="").token is None


def test_low_sample_metric_is_marked() -> None:
    import dataclasses
    from datetime import date, time

    from kamerachi.analyzer import LessonReport
    from kamerachi.dashboard_html import render_day

    report = LessonReport(
        lesson=Lesson("room-101", 1, time(14), time(15), "A", ""), day=date(2026, 11, 9),
        total_minutes=60, camera_minutes=60, late_min=0, early_leave_min=0, presence_pct=100.0,
        longest_absence_min=0, students_estimate=None, screen_minutes=(),
    )
    report = dataclasses.replace(report, standing_pct=0.0, posture_samples=2)
    from kamerachi.config import AnalysisConfig, ScoringConfig
    from kamerachi.scoring import score_lesson

    page = render_day(report.day, [report], {}, lambda r: score_lesson(r, ScoringConfig(), AnalysisConfig()))
    assert "0%*" in page and "bahoga kirmadi" in page


def test_disabled_modules_hide_columns() -> None:
    from datetime import date, time

    from kamerachi.analyzer import LessonReport
    from kamerachi.dashboard_html import render_day

    report = LessonReport(
        lesson=Lesson("room-101", 1, time(14), time(15), "A", ""), day=date(2026, 11, 9),
        total_minutes=60, camera_minutes=60, late_min=0, early_leave_min=0, presence_pct=100.0,
        longest_absence_min=0, students_estimate=None, screen_minutes=(),
    )
    full = render_day(report.day, [report], {}, lambda r: None)
    assert "Bedjik" in full and "Tik turib" in full
    lean = render_day(report.day, [report], {}, lambda r: None,
                      features={"standing": False, "badge": False, "material": True})
    assert "Bedjik" not in lean and "Tik turib" not in lean and "Material" in lean
