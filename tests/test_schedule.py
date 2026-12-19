from datetime import date, time
from pathlib import Path

import pytest

from kamerachi.schedule import (
    ScheduleError,
    lessons_on,
    load_schedule,
    parse_schedule,
    parse_time,
    parse_weekday,
)

HEADER = "room_id,weekday,start,end,teacher,group\n"


def test_parse_valid_schedule() -> None:
    text = HEADER + "room-101,du,14:00,15:30,Aliyev Anvar,IELTS-3\nroom-102,2,9:00,10:30,Karimova,G-2\n"
    lessons = parse_schedule(text, known_rooms=["room-101", "room-102"])
    assert len(lessons) == 2
    assert lessons[0].weekday == 1
    assert lessons[0].duration_minutes == 90
    assert lessons[1].start == time(9, 0)


def test_blank_rows_skipped() -> None:
    assert len(parse_schedule(HEADER + "\n,,,,,\nroom-101,ju,10:00,11:00,A,B\n")) == 1


def test_missing_columns() -> None:
    with pytest.raises(ScheduleError, match="teacher"):
        parse_schedule("room_id,weekday,start,end,group\n")


def test_collects_all_row_errors() -> None:
    text = HEADER + "room-101,xx,14:00,15:00,A,B\nroom-101,du,15:00,14:00,A,B\nroom-9,du,10:00,11:00,A,B\n"
    with pytest.raises(ScheduleError) as info:
        parse_schedule(text, known_rooms=["room-101"])
    message = str(info.value)
    assert "2-qator" in message and "3-qator" in message and "4-qator" in message


@pytest.mark.parametrize("row", [",du,10:00,11:00,A,B", "room-101,du,10:00,11:00,,B", "room-101,du,25:00,26:00,A,B"])
def test_invalid_rows(row: str) -> None:
    with pytest.raises(ScheduleError):
        parse_schedule(HEADER + row + "\n")


@pytest.mark.parametrize(("value", "expected"), [("1", 1), ("7", 7), ("Ch", 3), ("yakshanba", 7)])
def test_parse_weekday(value: str, expected: int) -> None:
    assert parse_weekday(value) == expected


@pytest.mark.parametrize("value", ["0", "8", "monday"])
def test_parse_weekday_invalid(value: str) -> None:
    with pytest.raises(ValueError):
        parse_weekday(value)


def test_parse_time_invalid() -> None:
    with pytest.raises(ValueError, match="HH:MM"):
        parse_time("2pm")


def test_load_schedule_with_bom(tmp_path: Path) -> None:
    path = tmp_path / "s.csv"
    path.write_text(HEADER + "room-101,du,10:00,11:00,A,B\n", encoding="utf-8-sig")
    assert len(load_schedule(path)) == 1


def test_load_schedule_missing(tmp_path: Path) -> None:
    with pytest.raises(ScheduleError, match="topilmadi"):
        load_schedule(tmp_path / "x.csv")


def test_lessons_on_filters_and_sorts() -> None:
    text = HEADER + "b,du,14:00,15:00,A,X\na,du,09:00,10:00,A,X\nc,se,09:00,10:00,A,X\n"
    lessons = parse_schedule(text)
    monday = date(2026, 11, 9)
    assert [lesson.room_id for lesson in lessons_on(lessons, monday)] == ["a", "b"]
