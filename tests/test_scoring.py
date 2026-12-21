import dataclasses
from datetime import date, time

import pytest

from kamerachi.analyzer import LessonReport
from kamerachi.config import AnalysisConfig, ScoringConfig
from kamerachi.report import format_daily_report, format_rating
from kamerachi.schedule import Lesson
from kamerachi.scoring import criteria, rate_teachers, score_lesson

SC, AC = ScoringConfig(), AnalysisConfig()
DAY = date(2026, 11, 9)


def report(teacher: str = "Aliyev", **kw) -> LessonReport:
    base = LessonReport(
        lesson=Lesson("room-101", 1, time(14, 0), time(15, 0), teacher, "G"),
        day=DAY, total_minutes=60, camera_minutes=60, late_min=0, early_leave_min=0,
        presence_pct=100.0, longest_absence_min=0, students_estimate=10,
        screen_minutes=(("presentation", 30), ("other", 30)),
        standing_pct=60.0, posture_samples=50, badge_pct=100.0, badge_samples=50,
    )
    return dataclasses.replace(base, **kw)


def test_perfect_lesson_scores_100() -> None:
    score = score_lesson(report(), SC, AC)
    assert score is not None and score.total == 100
    assert [name for name, _ in score.parts] == ["punctuality", "presence", "standing", "badge", "material"]


def test_lateness_reduces_score() -> None:
    parts = criteria(report(late_min=6, early_leave_min=3), SC, AC)
    assert parts["punctuality"] == pytest.approx(1 - 9 / 15)
    assert criteria(report(late_min=30), SC, AC)["punctuality"] == 0


def test_teacher_never_seen() -> None:
    score = score_lesson(report(late_min=None, early_leave_min=None, presence_pct=0.0,
                                standing_pct=None, badge_pct=None, screen_minutes=()), SC, AC)
    assert score is not None and score.total == 0


def test_unmeasured_criteria_are_excluded() -> None:
    """Bedjik/holat/agent o'lchanmasa — o'qituvchi ball yo'qotmaydi."""
    score = score_lesson(report(standing_pct=None, badge_pct=None, screen_minutes=()), SC, AC)
    assert score is not None and score.total == 100
    assert [n for n, _ in score.parts] == ["punctuality", "presence"]
    few = criteria(report(posture_samples=2, badge_samples=2), SC, AC)
    assert "standing" not in few and "badge" not in few


def test_partial_quality() -> None:
    score = score_lesson(report(standing_pct=30.0, badge_pct=0.0, screen_minutes=(("other", 60),)), SC, AC)
    # 25 + 25 + 15*0.5 + 10*0 + 15*0 = 57.5 / 90
    assert score is not None and score.total == round(100 * 57.5 / 90)


def test_no_camera_no_score() -> None:
    assert score_lesson(report(camera_minutes=0), SC, AC) is None


def test_zero_weights_no_score() -> None:
    zero = ScoringConfig(punctuality=0, presence=0, standing=0, badge=0, material=0)
    assert score_lesson(report(), zero, AC) is None


def test_rating_orders_teachers() -> None:
    reports = [
        report("Aliyev"), report("Aliyev", late_min=15),
        report("Bobur"),
        report("Karim", camera_minutes=0),
    ]
    ratings = rate_teachers(reports, SC, AC)
    assert [r.teacher for r in ratings] == ["Bobur", "Aliyev", "Karim"]
    assert ratings[1].lessons == 2 and ratings[1].late_avg == 7.5
    assert ratings[2].score is None and ratings[2].scored == 0
    text = format_rating(date(2026, 11, 3), DAY, ratings)
    assert "🥇 Bobur — 100 ball" in text and "3. Karim — baholanmadi" in text


def test_rating_empty_and_daily_report_score_line() -> None:
    assert "dars yo'q" in format_rating(DAY, DAY, ())
    text = format_daily_report(DAY, [report()], {"room-101": "101"}, lambda r: score_lesson(r, SC, AC))
    assert "⭐ Baho: 100/100" in text


def test_rating_ignores_low_sample_quality_metrics() -> None:
    ratings = rate_teachers([report(standing_pct=0.0, posture_samples=2, badge_samples=1)], SC, AC)
    assert ratings[0].standing_avg is None and ratings[0].badge_avg is None


def test_rating_compares_with_previous_period() -> None:
    now = rate_teachers([report("Aliyev"), report("Bobur", late_min=15), report("Karim")], SC, AC)
    before = rate_teachers([report("Aliyev", late_min=15), report("Bobur"), report("Yangi", camera_minutes=0)], SC, AC)
    text = format_rating(date(2026, 11, 3), DAY, now, previous=before)
    lines = text.splitlines()
    aliyev = next(line for line in lines if "Aliyev" in line)
    bobur = next(line for line in lines if "Bobur" in line)
    karim = next(line for line in lines if "Karim" in line)
    assert "🟢 ↑" in aliyev and "🔴 ↓" in bobur
    assert "↑" not in karim and "↓" not in karim  # o'tgan davrda yo'q edi
    summary = next(line for line in lines if line.startswith("📊"))
    assert "o'tgan davr" in summary


def test_rating_same_score_and_no_previous_summary() -> None:
    now = rate_teachers([report("Aliyev")], SC, AC)
    text = format_rating(DAY, DAY, now, previous=now)
    assert "(=)" in next(line for line in text.splitlines() if "Aliyev" in line)
    assert "📊" not in format_rating(DAY, DAY, now)
    # O'tgan davrda baholangan dars bo'lmasa — solishtirish qatori yo'q
    unscored = rate_teachers([report("Aliyev", camera_minutes=0)], SC, AC)
    assert "o'tgan davr" not in format_rating(DAY, DAY, now, previous=unscored)
