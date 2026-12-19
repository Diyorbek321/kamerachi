from datetime import date, time

from kamerachi.analyzer import LessonReport
from kamerachi.report import chunk_message, format_daily_report, format_lesson
from kamerachi.schedule import Lesson

LESSON = Lesson("room-101", 1, time(14, 0), time(15, 30), "Aliyev Anvar", "IELTS-3")


def _report(**overrides) -> LessonReport:
    base = dict(
        lesson=LESSON, day=date(2026, 11, 9), total_minutes=90, camera_minutes=90,
        late_min=7, early_leave_min=0, presence_pct=92.4, longest_absence_min=6,
        students_estimate=12, screen_minutes=(("presentation", 30), ("other", 15)),
        alerts=("7 daqiqa kechikdi",),
    )
    return LessonReport(**{**base, **overrides})


def test_format_lesson_full() -> None:
    text = format_lesson(_report(), "101-xona")
    assert text.startswith("⚠️ 101-xona · 14:00–15:30 · Aliyev Anvar (IELTS-3)")
    assert "Kechikish: 7 daq" in text
    assert "Zonada: 92%" in text
    assert "O'quvchilar ~12" in text
    assert "Material: 30 daq (33%)" in text
    assert "• 7 daqiqa kechikdi" in text


def test_format_lesson_without_data() -> None:
    report = _report(camera_minutes=0, late_min=None, early_leave_min=None, presence_pct=None,
                     students_estimate=None, screen_minutes=(), alerts=())
    text = format_lesson(report, "101-xona")
    assert text.startswith("✅")
    assert "Kechikish" not in text
    assert "Ekran: ma'lumot yo'q" in text


def test_daily_report_summary() -> None:
    text = format_daily_report(date(2026, 11, 9), [_report(), _report(alerts=())], {"room-101": "101-xona"})
    assert text.startswith("📊 09.11.2026")
    assert "Darslar: 2 · Ogohlantirishli: 1" in text


def test_daily_report_empty() -> None:
    assert "dars yo'q" in format_daily_report(date(2026, 11, 9), [], {})


def test_chunk_message_respects_limit() -> None:
    text = "\n\n".join(["a" * 30] * 10)
    chunks = chunk_message(text, limit=70)
    assert all(len(c) <= 70 for c in chunks)
    assert "".join(chunks).replace("\n", "") == "a" * 300


def test_chunk_message_splits_long_block() -> None:
    chunks = chunk_message("b" * 250, limit=100)
    assert [len(c) for c in chunks] == [100, 100, 50]


def test_chunk_message_short() -> None:
    assert chunk_message("salom") == ("salom",)
