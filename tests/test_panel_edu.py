"""Panel "Hisobot" (o'quv markaz): kun, reyting, o'qituvchi, CSV eksport."""

from datetime import date, time
from pathlib import Path

import pytest
import yaml

from kamerachi import edu_report as er
from kamerachi.analyzer import lesson_window
from kamerachi.config import AppConfig
from kamerachi.schedule import Lesson
from kamerachi.storage import PresenceSample, Storage

from .conftest import config_dict
from .panel_fixtures import logged_in, make_ctx

NOW = 1794222000.0  # 2026-11-09 16:00 +05:00 (dushanba)
DAY = date(2026, 11, 9)
SCHEDULE = (
    "room_id,weekday,start,end,teacher,group\n"
    "room-101,du,14:00,14:30,Aliyev Anvar,G1\n"
    "room-102,du,14:00,14:30,=Karimova,G2\n"
)


def write_config(tmp_path: Path, **extra) -> AppConfig:
    (tmp_path / "schedule.csv").write_text(SCHEDULE, encoding="utf-8")
    raw = config_dict(schedule_file=str(tmp_path / "schedule.csv"), database=str(tmp_path / "k.db"), **extra)
    (tmp_path / "config.yaml").write_text(yaml.safe_dump(raw, allow_unicode=True), encoding="utf-8")
    return AppConfig.model_validate(raw)


def seed(config: AppConfig, day: date, late: int = 0, minutes: int = 30) -> None:
    """room-101: o'qituvchi `late` daqiqa kechikib keladi; room-102: kamera ma'lumoti yo'q."""
    start = lesson_window(Lesson("room-101", 1, time(14), time(14, 30), "x", ""), day, config.tz)[0]
    with Storage(config.database) as storage:
        for m in range(minutes):
            storage.add_presence(PresenceSample("room-101", start + m * 60 + 5, 5, int(m >= late), badge=True))


@pytest.fixture
def client(tmp_path: Path):
    config = write_config(tmp_path)
    seed(config, DAY, late=5)
    seed(config, date(2026, 11, 2))  # o'tgan hafta — kechikmagan
    ctx = make_ctx(tmp_path, clock=lambda: NOW)
    return logged_in(ctx)


def test_day_view(client) -> None:
    data = client.get("/api/edu/day").json()["data"]
    assert data["day"] == data["today"] == "2026-11-09"
    assert data["kpis"] == {"lessons": 2, "scored": 1, "avg_score": data["kpis"]["avg_score"],
                            "late": 1, "flagged": data["kpis"]["flagged"], "no_data": 1}
    aliyev = next(r for r in data["lessons"] if r["teacher"] == "Aliyev Anvar")
    assert aliyev["late_min"] == 5 and aliyev["room"] == "101-xona" and aliyev["score"] is not None
    assert {p["key"] for p in aliyev["parts"]} >= {"punctuality", "presence"}
    empty = next(r for r in data["lessons"] if r["room"] == "102-xona")
    assert empty["score"] is None and empty["has_camera_data"] is False


def test_rating_compares_previous_period(client) -> None:
    data = client.get("/api/edu/rating", params={"days": 7}).json()["data"]
    assert (data["first"], data["last"], data["days"]) == ("2026-11-03", "2026-11-09", 7)
    top = data["teachers"][0]
    assert top["teacher"] == "Aliyev Anvar" and top["place"] == 1
    assert top["previous_score"] is not None and top["previous_score"] > top["score"]  # o'tgan hafta kechikmagan


def test_teacher_view(client) -> None:
    assert client.get("/api/edu/teachers").json()["data"] == ["=Karimova", "Aliyev Anvar"]
    data = client.get("/api/edu/teacher", params={"name": "Aliyev Anvar", "days": 30}).json()["data"]
    assert data["lessons"] == 5 and data["scored"] == 2 and data["place"] == 1
    assert len(data["trend"]) == 30 and data["trend"][-1]["value"] is not None
    assert data["late_lessons"] == 1 and data["late_avg"] == 5
    assert {c["key"] for c in data["criteria"]} >= {"punctuality", "presence"}
    assert data["recent"][0]["day"] == "2026-11-09"  # eng yangisi birinchi
    assert client.get("/api/edu/teacher", params={"name": "Yo'q Odam"}).status_code == 404


def test_validation(client) -> None:
    assert client.get("/api/edu/rating", params={"days": 12}).status_code == 422
    assert client.get("/api/edu/day", params={"day": "2026-11-10"}).status_code == 422  # kelajak
    assert client.get("/api/edu/day", params={"day": "2026-13-01"}).status_code == 422
    assert client.get("/api/edu/export", params={"kind": "teacher"}).status_code == 422


def test_export_csv_is_excel_safe(client) -> None:
    response = client.get("/api/edu/export", params={"kind": "day"})
    assert response.status_code == 200
    assert 'filename="darslar-2026-11-09.csv"' in response.headers["content-disposition"]
    text = response.content.decode("utf-8")
    assert text.startswith("\ufeffSana;Boshlanish")
    assert "'=Karimova" in text and ";=Karimova" not in text  # formula in'ektsiyasi yo'q
    rating = client.get("/api/edu/export", params={"kind": "rating", "days": 30})
    assert "reyting-30kun" in rating.headers["content-disposition"] and "Aliyev Anvar" in rating.text


def test_requires_login_and_education(tmp_path: Path) -> None:
    write_config(tmp_path)
    ctx = make_ctx(tmp_path, clock=lambda: NOW)
    from fastapi.testclient import TestClient

    from kamerachi.panel.app import create_panel

    assert TestClient(create_panel(ctx)).get("/api/edu/day").status_code == 401
    raw = yaml.safe_load((tmp_path / "config.yaml").read_text(encoding="utf-8"))
    (tmp_path / "config.yaml").write_text(yaml.safe_dump({**raw, "business": "shop"}), encoding="utf-8")
    assert logged_in(ctx).get("/api/edu/day").status_code == 409


def test_missing_schedule(tmp_path: Path) -> None:
    write_config(tmp_path)
    (tmp_path / "schedule.csv").unlink()
    response = logged_in(make_ctx(tmp_path, clock=lambda: NOW)).get("/api/edu/day")
    assert response.status_code == 409 and "Jadval" in response.json()["error"]


def test_csv_cell_guard() -> None:
    text = er.to_csv(["a", "b", "c"], [["+1", -3, None], ["@x", "ok", 2.5]])
    assert text == "\ufeffa;b;c\r\n'+1;-3;\r\n'@x;ok;2.5\r\n"


def test_edu_views_report_enabled_features(tmp_path: Path) -> None:
    write_config(tmp_path, posture={"enabled": False}, badge={"enabled": True})
    client = logged_in(make_ctx(tmp_path, clock=lambda: NOW))
    for path in ("/api/edu/day?day=2026-11-09", "/api/edu/rating?day=2026-11-09&days=7"):
        features = client.get(path).json()["data"]["features"]
        assert features["standing"] is False
        assert features["badge"] is True
        assert features["material"] is True  # config_dict xonalarida agent_token bor
