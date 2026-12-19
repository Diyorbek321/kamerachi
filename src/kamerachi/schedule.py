"""Dars jadvali: CSV'dan o'qish va berilgan kunning darslarini topish.

CSV ustunlari: room_id,weekday,start,end,teacher,group
weekday: 1..7 yoki du/se/ch/pa/ju/sh/ya (yoki to'liq nomi).
"""

from __future__ import annotations

import csv
import io
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, datetime, time
from pathlib import Path

REQUIRED_COLUMNS = ("room_id", "weekday", "start", "end", "teacher", "group")

WEEKDAY_ALIASES: Mapping[str, int] = {
    "du": 1, "dushanba": 1,
    "se": 2, "seshanba": 2,
    "ch": 3, "chorshanba": 3,
    "pa": 4, "payshanba": 4,
    "ju": 5, "juma": 5,
    "sh": 6, "shanba": 6,
    "ya": 7, "yakshanba": 7,
}


class ScheduleError(ValueError):
    """Jadval fayli noto'g'ri."""


@dataclass(frozen=True)
class Lesson:
    room_id: str
    weekday: int  # 1 = Dushanba ... 7 = Yakshanba
    start: time
    end: time
    teacher: str
    group: str

    @property
    def duration_minutes(self) -> int:
        start = self.start.hour * 60 + self.start.minute
        end = self.end.hour * 60 + self.end.minute
        return end - start


def parse_weekday(value: str) -> int:
    text = value.strip().lower()
    if text.isdigit() and 1 <= int(text) <= 7:
        return int(text)
    if text in WEEKDAY_ALIASES:
        return WEEKDAY_ALIASES[text]
    raise ValueError(f"hafta kuni noto'g'ri: {value!r}")


def parse_time(value: str) -> time:
    try:
        return datetime.strptime(value.strip(), "%H:%M").time()
    except ValueError as exc:
        raise ValueError(f"vaqt HH:MM bo'lishi kerak: {value!r}") from exc


def _parse_row(row: Mapping[str, str], known_rooms: frozenset[str] | None) -> Lesson:
    room_id = (row.get("room_id") or "").strip()
    teacher = (row.get("teacher") or "").strip()
    if not room_id:
        raise ValueError("room_id bo'sh")
    if known_rooms is not None and room_id not in known_rooms:
        raise ValueError(f"konfiguratsiyada bunday xona yo'q: {room_id!r}")
    if not teacher or len(teacher) > 80:
        raise ValueError("teacher bo'sh yoki juda uzun")
    start = parse_time(row.get("start") or "")
    end = parse_time(row.get("end") or "")
    if end <= start:
        raise ValueError("end vaqti start'dan keyin bo'lishi kerak")
    return Lesson(
        room_id=room_id,
        weekday=parse_weekday(row.get("weekday") or ""),
        start=start,
        end=end,
        teacher=teacher,
        group=(row.get("group") or "").strip()[:80],
    )


def parse_schedule(text: str, known_rooms: Iterable[str] | None = None) -> tuple[Lesson, ...]:
    """CSV matnni o'qiydi. Xatolar bo'lsa, hammasini bitta `ScheduleError` da qaytaradi."""
    reader = csv.DictReader(io.StringIO(text))
    header = tuple(name.strip() for name in (reader.fieldnames or ()))
    missing = [col for col in REQUIRED_COLUMNS if col not in header]
    if missing:
        raise ScheduleError(f"Jadvalda ustunlar yetishmaydi: {', '.join(missing)}")

    rooms = frozenset(known_rooms) if known_rooms is not None else None
    lessons: list[Lesson] = []
    errors: list[str] = []
    for line_no, row in enumerate(reader, start=2):
        clean = {(k or "").strip(): (v or "") for k, v in row.items()}
        if not any(value.strip() for value in clean.values()):
            continue
        try:
            lessons.append(_parse_row(clean, rooms))
        except ValueError as exc:
            errors.append(f"{line_no}-qator: {exc}")
    if errors:
        raise ScheduleError("Jadval xatolari:\n" + "\n".join(errors))
    return tuple(lessons)


def load_schedule(path: Path, known_rooms: Iterable[str] | None = None) -> tuple[Lesson, ...]:
    try:
        # utf-8-sig — Excel'dan saqlangan CSV boshidagi BOM'ni olib tashlaydi.
        text = Path(path).read_text(encoding="utf-8-sig")
    except FileNotFoundError as exc:
        raise ScheduleError(f"Jadval fayli topilmadi: {path}") from exc
    return parse_schedule(text, known_rooms)


def lessons_on(lessons: Iterable[Lesson], day: date) -> tuple[Lesson, ...]:
    weekday = day.isoweekday()
    todays = (lesson for lesson in lessons if lesson.weekday == weekday)
    return tuple(sorted(todays, key=lambda lesson: (lesson.start, lesson.room_id)))
