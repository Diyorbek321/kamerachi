from datetime import date, datetime, time
from zoneinfo import ZoneInfo

import numpy as np
import pytest

from kamerachi.analyzer import analyze_lesson, badge_share, lesson_window
from kamerachi.camera import Frame
from kamerachi.config import AnalysisConfig, AppConfig, BadgeConfig
from kamerachi.frame_analysis import analyze_frame
from kamerachi.geometry import Box
from kamerachi.live import draw_live
from kamerachi.report import format_lesson
from kamerachi.schedule import Lesson
from kamerachi.storage import PresenceSample, Storage

from .conftest import config_dict
from .test_badge import NEON_YELLOW, person

BOX = Box(50, 20, 150, 300, 0.9)
TZ = ZoneInfo("Asia/Tashkent")
DAY = date(2026, 11, 9)
LESSON = Lesson("room-101", 1, time(14, 0), time(14, 30), "Aliyev", "G")
START = lesson_window(LESSON, DAY, TZ)[0]


class Detector:
    def detect(self, frame):
        return (BOX,)


@pytest.fixture
def room():
    cfg = AppConfig.model_validate(config_dict())
    return cfg.rooms[0].model_copy(update={"teacher_zone": ((0, 0), (1, 0), (1, 1), (0, 1))})


def test_analyze_frame_detects_badge(room) -> None:
    on = BadgeConfig(enabled=True, color="yellow", min_ratio=0.005, min_blob_px=40)
    result = analyze_frame(room, Frame(person(NEON_YELLOW), 1.0), Detector(), badge=on)
    assert result.sample.badge is True and result.badge is not None
    result = analyze_frame(room, Frame(person(), 1.0), Detector(), badge=on)
    assert result.sample.badge is False


def test_badge_disabled_is_unknown(room) -> None:
    result = analyze_frame(room, Frame(person(NEON_YELLOW), 1.0), Detector(), badge=BadgeConfig())
    assert result.sample.badge is None and result.badge is None


def test_storage_roundtrip_badge() -> None:
    with Storage(":memory:") as storage:
        for ts, badge in ((1.0, True), (2.0, False), (3.0, None)):
            storage.add_presence(PresenceSample("room-101", ts, 1, 1, badge=badge))
        assert [s.badge for s in storage.presence_between("room-101", 0, 10)] == [True, False, None]


def samples(badges: dict[int, bool | None], present: set[int] = set(range(30))) -> list[PresenceSample]:
    return [
        PresenceSample("room-101", START + m * 60 + s, 10, int(m in present), badge=badges.get(m))
        for m in range(30) for s in (5, 25, 45)
    ]


def test_badge_share_only_present_minutes() -> None:
    data = samples({m: True for m in range(10)} | {m: False for m in range(10, 30)}, present=set(range(20)))
    assert badge_share(data, START, frozenset(range(20)), 30) == (50.0, 60)
    assert badge_share(samples({}), START, frozenset(range(30)), 30) == (None, 0)


def test_no_badge_alert_and_report_line() -> None:
    report = analyze_lesson(LESSON, DAY, TZ, samples({m: m < 6 for m in range(30)}), [], AnalysisConfig())
    assert report.badge_pct == 20.0
    assert "Bedjik taqilmagan (ko'rindi: 20%)" in report.alerts
    assert "🏷 Bedjik: 20% vaqtda ko'rindi" in format_lesson(report, "101-xona")


def test_badge_worn_no_alert_and_few_samples_ignored() -> None:
    worn = analyze_lesson(LESSON, DAY, TZ, samples({m: True for m in range(30)}), [], AnalysisConfig())
    assert not any("Bedjik" in a for a in worn.alerts)
    few = analyze_lesson(LESSON, DAY, TZ, samples({0: False}), [], AnalysisConfig())
    assert few.badge_samples == 3 and not any("Bedjik" in a for a in few.alerts)


def test_live_draws_badge_region(room) -> None:
    on = BadgeConfig(enabled=True, min_ratio=0.005, min_blob_px=40)
    image = person(NEON_YELLOW)
    analysis = analyze_frame(room, Frame(image, 1.0), Detector(), badge=on)
    canvas = draw_live(image, room, analysis, datetime(2026, 11, 9, 14, 0))
    assert canvas.shape == image.shape and not np.array_equal(canvas, image)
