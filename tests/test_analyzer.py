from datetime import date, time
from zoneinfo import ZoneInfo

from kamerachi.analyzer import (
    analyze_lesson,
    lesson_window,
    longest_absence,
    minute_presence,
    screen_usage,
    students_estimate,
)
from kamerachi.config import AnalysisConfig
from kamerachi.schedule import Lesson
from kamerachi.storage import AgentSample, PresenceSample

TZ = ZoneInfo("Asia/Tashkent")
DAY = date(2026, 11, 9)
LESSON = Lesson("room-101", 1, time(14, 0), time(14, 30), "Aliyev", "IELTS-3")
CFG = AnalysisConfig()


def _start() -> float:
    return lesson_window(LESSON, DAY, TZ)[0]


def presence(minutes_present: set[int], total: int = 30, students: int = 10) -> list[PresenceSample]:
    """Har daqiqada 3 ta namuna (20 s oraliq)."""
    start = _start()
    return [
        PresenceSample("room-101", start + m * 60 + s, students + (m in minutes_present), int(m in minutes_present))
        for m in range(total)
        for s in (5, 25, 45)
    ]


def agent(category: str, minutes: range) -> list[AgentSample]:
    start = _start()
    return [AgentSample("room-101", start + m * 60 + 10, "x.exe", "t", category) for m in minutes]


def test_lesson_window_uses_timezone() -> None:
    start, end = lesson_window(LESSON, DAY, TZ)
    assert end - start == 30 * 60
    assert start == 1794214800.0  # 2026-11-09 14:00 +05:00


def test_minute_presence_ratio_and_missing() -> None:
    start = 1000.0
    samples = [
        PresenceSample("r", start + 1, 1, 1),
        PresenceSample("r", start + 2, 1, 0),
        PresenceSample("r", start + 61, 1, 0),
        PresenceSample("r", start + 999, 1, 1),  # oynadan tashqari
    ]
    assert minute_presence(samples, start, 3, 0.5) == (True, False, None)


def test_longest_absence_breaks_on_missing() -> None:
    assert longest_absence((True, False, False, None, False, True)) == 2
    assert longest_absence(()) == 0


def test_screen_usage_majority_per_minute() -> None:
    start = 0.0
    samples = [
        AgentSample("r", 1, "p", "t", "presentation"),
        AgentSample("r", 2, "p", "t", "presentation"),
        AgentSample("r", 3, "p", "t", "other"),
        AgentSample("r", 61, "p", "t", "video"),
        AgentSample("r", 121, "p", "t", "video"),
    ]
    assert screen_usage(samples, start, 3) == (("video", 2), ("presentation", 1))


def test_students_estimate() -> None:
    assert students_estimate([]) is None
    assert students_estimate(presence({0}, total=1, students=12)) == 12


def test_perfect_lesson_has_no_alerts() -> None:
    report = analyze_lesson(
        LESSON, DAY, TZ, presence(set(range(30))), agent("presentation", range(30)), CFG
    )
    assert report.late_min == 0
    assert report.early_leave_min == 0
    assert report.presence_pct == 100.0
    assert report.material_minutes == 30
    assert report.students_estimate == 10
    assert report.alerts == ()


def test_late_early_and_absence_alerts() -> None:
    present = set(range(7, 10)) | set(range(21, 24))  # 7-daqiqada keldi, 11 daqiqa yo'q, 6 daq erta ketdi
    report = analyze_lesson(LESSON, DAY, TZ, presence(present), agent("other", range(30)), CFG)
    assert report.late_min == 7
    assert report.early_leave_min == 6
    assert report.longest_absence_min == 11
    assert report.alerts == (
        "7 daqiqa kechikdi",
        "6 daqiqa erta tugatdi",
        "Darsda 11 daqiqa yo'q bo'ldi",
        "Prezentatsiya/video ishlatilmadi",
    )


def test_teacher_never_seen() -> None:
    report = analyze_lesson(LESSON, DAY, TZ, presence(set()), [], CFG)
    assert report.late_min is None and report.early_leave_min is None
    assert "O'qituvchi dars zonasida ko'rinmadi" in report.alerts
    assert "Kompyuter agentidan ma'lumot yo'q" in report.alerts


def test_no_camera_data() -> None:
    report = analyze_lesson(LESSON, DAY, TZ, [], agent("video", range(5)), CFG)
    assert not report.has_camera_data
    assert report.presence_pct is None
    assert report.alerts == ("Kamera ma'lumoti yo'q",)


def test_partial_coverage_alert() -> None:
    report = analyze_lesson(LESSON, DAY, TZ, presence(set(range(10)), total=10), agent("video", range(30)), CFG)
    assert "Kamera ma'lumoti to'liq emas (10/30 daq)" in report.alerts


def test_camera_gap_at_end_is_not_early_leave() -> None:
    """Kamera 10-daqiqada o'chdi — bu o'qituvchining erta ketishi emas."""
    report = analyze_lesson(LESSON, DAY, TZ, presence(set(range(10)), total=10), [], CFG)
    assert report.early_leave_min == 0
    assert not any("erta" in alert for alert in report.alerts)


def test_camera_gap_at_start_is_not_lateness() -> None:
    start = _start()
    samples = [s for s in presence(set(range(30))) if s.ts >= start + 8 * 60]
    report = analyze_lesson(LESSON, DAY, TZ, samples, [], CFG)
    assert report.late_min == 0


def test_lateness_is_not_double_counted_as_absence() -> None:
    report = analyze_lesson(LESSON, DAY, TZ, presence(set(range(15, 30))), agent("video", range(30)), CFG)
    assert report.late_min == 15
    assert report.longest_absence_min == 0
    assert report.alerts == ("15 daqiqa kechikdi",)
