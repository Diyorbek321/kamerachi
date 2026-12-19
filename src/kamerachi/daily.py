"""Kun bo'yicha barcha darslar tahlili — CLI hisobot, reyting va dashboard uchun umumiy."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, timedelta

from .analyzer import LessonReport, analyze_lesson, lesson_window
from .config import AppConfig
from .schedule import Lesson, lessons_on, load_schedule
from .storage import Storage


def load_lessons(config: AppConfig) -> tuple[Lesson, ...]:
    return tuple(load_schedule(config.schedule_file, [r.id for r in config.rooms]))


def compute_day(
    config: AppConfig, storage: Storage, lessons: Sequence[Lesson], day: date
) -> tuple[LessonReport, ...]:
    window = config.faces.identity_window_min if config.faces.enabled else None
    reports = []
    for lesson in lessons_on(lessons, day):
        start_ts, end_ts = lesson_window(lesson, day, config.tz)
        presence = storage.presence_between(lesson.room_id, start_ts, end_ts)
        agent = storage.agent_between(lesson.room_id, start_ts, end_ts)
        reports.append(analyze_lesson(lesson, day, config.tz, presence, agent, config.analysis, window))
    return tuple(reports)


def compute_period(
    config: AppConfig, storage: Storage, lessons: Sequence[Lesson], last_day: date, days: int
) -> tuple[LessonReport, ...]:
    """`last_day` bilan tugaydigan `days` kunlik davr (kelajakdagi darslar hisoblanmaydi)."""
    first = last_day - timedelta(days=days - 1)
    return tuple(
        report
        for offset in range(days)
        for report in compute_day(config, storage, lessons, first + timedelta(days=offset))
    )
