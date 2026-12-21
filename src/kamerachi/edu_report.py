"""O'quv markaz hisoboti (panel "Hisobot" bo'limi): kun, reyting, o'qituvchi sahifasi, CSV.

Hammasi JSON-ga tayyor oddiy lug'atlar qaytaradi; hisob `daily` + `scoring` dan olinadi,
shuning uchun Telegram hisoboti, eski dashboard va panel bir xil raqam ko'rsatadi.
"""

from __future__ import annotations

import csv
import io
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from statistics import mean
from typing import Any

from .analyzer import LessonReport
from .config import AppConfig
from .scoring import (
    CRITERIA_LABELS,
    LessonScore,
    TeacherRating,
    rate_teachers,
    score_lesson,
)

ALLOWED_DAYS = (7, 30, 90)
STRONG_AT = 0.8  # mezon o'rtachasi shundan yuqori — kuchli tomon
WEAK_BELOW = 0.6  # shundan past — e'tibor kerak
MAX_TEACHER_LESSONS = 60


@dataclass(frozen=True)
class Scored:
    report: LessonReport
    score: LessonScore | None


def features(config: AppConfig) -> dict[str, bool]:
    """Qaysi o'lchovlar yoqilgan — hisobot o'chirilgan modul ustunini ko'rsatmaydi."""
    return {
        "standing": config.posture.enabled,
        "badge": config.badge.enabled,
        "faces": config.faces.enabled,
        "material": any(room.agent_token for room in config.rooms),
    }


def score_all(config: AppConfig, reports: Iterable[LessonReport]) -> tuple[Scored, ...]:
    return tuple(Scored(r, score_lesson(r, config.scoring, config.analysis)) for r in reports)


def _round(value: float | None) -> float | None:
    return None if value is None else round(value, 1)


def _avg(values: Iterable[float | None]) -> float | None:
    known = [v for v in values if v is not None]
    return round(mean(known), 1) if known else None


def lesson_row(item: Scored, room_names: Mapping[str, str]) -> dict[str, Any]:
    r, s = item.report, item.score
    measured = {name for name, _ in s.parts} if s else set()
    material = None if r.agent_minutes == 0 else round(100 * r.material_minutes / r.total_minutes)
    return {
        "day": r.day.isoformat(),
        "start": f"{r.lesson.start:%H:%M}",
        "end": f"{r.lesson.end:%H:%M}",
        "room": room_names.get(r.lesson.room_id, r.lesson.room_id),
        "teacher": r.lesson.teacher,
        "group": r.lesson.group,
        "has_camera_data": r.has_camera_data,
        "late_min": r.late_min,
        "early_leave_min": r.early_leave_min,
        "presence_pct": _round(r.presence_pct),
        "standing_pct": _round(r.standing_pct),
        "standing_counted": "standing" in measured,
        "badge_pct": _round(r.badge_pct),
        "badge_counted": "badge" in measured,
        "material_pct": material,
        "longest_absence_min": r.longest_absence_min,
        "students": r.students_estimate,
        "other_teacher": r.other_teacher,
        "score": s.total if s else None,
        "parts": [
            {"key": name, "label": CRITERIA_LABELS[name], "value": round(100 * value)} for name, value in s.parts
        ]
        if s
        else [],
        "alerts": list(r.alerts),
    }


def day_view(config: AppConfig, scored: Sequence[Scored], day: date) -> dict[str, Any]:
    rooms = {room.id: room.name for room in config.rooms}
    totals = [x.score.total for x in scored if x.score]
    return {
        "day": day.isoformat(),
        "kpis": {
            "lessons": len(scored),
            "scored": len(totals),
            "avg_score": _avg(totals),
            "late": sum(1 for x in scored if (x.report.late_min or 0) > 0),
            "flagged": sum(1 for x in scored if x.report.alerts),
            "no_data": sum(1 for x in scored if not x.report.has_camera_data),
        },
        "lessons": [lesson_row(x, rooms) for x in scored],
    }


def _rating_dict(place: int, r: TeacherRating, previous: TeacherRating | None) -> dict[str, Any]:
    return {
        "place": place,
        "teacher": r.teacher,
        "score": r.score,
        "previous_score": previous.score if previous else None,
        "lessons": r.lessons,
        "scored": r.scored,
        "late_avg": r.late_avg,
        "presence_avg": r.presence_avg,
        "standing_avg": r.standing_avg,
        "badge_avg": r.badge_avg,
        "alerts": r.alerts,
    }


def rating_view(
    config: AppConfig,
    reports: Sequence[LessonReport],
    previous: Sequence[LessonReport],
    first: date,
    last: date,
) -> dict[str, Any]:
    ratings = rate_teachers(reports, config.scoring, config.analysis)
    before = {r.teacher: r for r in rate_teachers(previous, config.scoring, config.analysis)}
    scores = [r.score for r in ratings if r.score is not None]
    return {
        "first": first.isoformat(),
        "last": last.isoformat(),
        "days": (last - first).days + 1,
        "avg_score": _avg(scores),
        "previous_avg_score": _avg(r.score for r in before.values()),
        "teachers": [_rating_dict(i, r, before.get(r.teacher)) for i, r in enumerate(ratings, start=1)],
    }


def _criteria_avgs(scored: Sequence[Scored]) -> list[dict[str, Any]]:
    values: dict[str, list[float]] = defaultdict(list)
    for x in scored:
        for name, value in x.score.parts if x.score else ():
            values[name].append(value)
    out = []
    for name, label in CRITERIA_LABELS.items():
        if not values[name]:
            continue
        avg = mean(values[name])
        verdict = "strong" if avg >= STRONG_AT else "weak" if avg < WEAK_BELOW else "ok"
        out.append({"key": name, "label": label, "value": round(100 * avg), "lessons": len(values[name]),
                    "verdict": verdict})
    return out


def teacher_view(
    config: AppConfig,
    teacher: str,
    scored: Sequence[Scored],
    previous: Sequence[Scored],
    first: date,
    last: date,
) -> dict[str, Any]:
    """`scored` — davrning barcha darslari; shu o'qituvchinikini o'zi ajratadi."""
    rooms = {room.id: room.name for room in config.rooms}
    mine = [x for x in scored if x.report.lesson.teacher == teacher]
    mine_before = [x for x in previous if x.report.lesson.teacher == teacher]
    by_day: dict[date, list[int]] = defaultdict(list)
    for x in mine:
        if x.score:
            by_day[x.report.day].append(x.score.total)
    span = (last - first).days + 1
    trend = [
        {"day": d.isoformat(), "label": f"{d:%d.%m}", "value": _avg(by_day.get(d, []))}
        for d in (first + timedelta(days=i) for i in range(span))
    ]
    totals = [x.score.total for x in mine if x.score]
    late = [x.report.late_min for x in mine if x.report.late_min]
    ranking = rate_teachers((x.report for x in scored), config.scoring, config.analysis)
    place = next((i for i, r in enumerate(ranking, start=1) if r.teacher == teacher and r.score is not None), None)
    recent = sorted(mine, key=lambda x: (x.report.day, x.report.lesson.start), reverse=True)
    return {
        "teacher": teacher,
        "first": first.isoformat(),
        "last": last.isoformat(),
        "days": span,
        "lessons": len(mine),
        "scored": len(totals),
        "score": _avg(totals),
        "previous_score": _avg(x.score.total for x in mine_before if x.score),
        "place": place,
        "ranked": sum(1 for r in ranking if r.score is not None),
        "late_lessons": len(late),
        "late_avg": _avg(late),
        "alerts": sum(len(x.report.alerts) for x in mine),
        "trend": trend,
        "criteria": _criteria_avgs(mine),
        "recent": [lesson_row(x, rooms) for x in recent[:MAX_TEACHER_LESSONS]],
    }


def teachers_in(scored: Sequence[Scored]) -> list[str]:
    return sorted({x.report.lesson.teacher for x in scored})


# ---------- CSV (Excel) ----------

def _cell(value: Any) -> Any:
    """Excel formula in'ektsiyasidan himoya: =, +, -, @ bilan boshlanuvchi matn — oldiga '."""
    if value is None:
        return ""
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def to_csv(header: Sequence[str], rows: Iterable[Sequence[Any]]) -> str:
    """Excel (uz/ru Windows) to'g'ri ochishi uchun: `;` ajratgich + UTF-8 BOM."""
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=";", lineterminator="\r\n")
    writer.writerow(header)
    writer.writerows([_cell(v) for v in row] for row in rows)
    return "\ufeff" + buf.getvalue()


LESSON_HEADER = (
    "Sana", "Boshlanish", "Tugash", "Xona", "O'qituvchi", "Guruh", "Kechikish (daq)", "Erta ketish (daq)",
    "Zonada %", "Tik turib %", "Bedjik %", "Material %", "Baho", "Ogohlantirishlar",
)


def lessons_csv(rows: Sequence[Mapping[str, Any]]) -> str:
    return to_csv(LESSON_HEADER, (
        (r["day"], r["start"], r["end"], r["room"], r["teacher"], r["group"], r["late_min"],
         r["early_leave_min"], r["presence_pct"], r["standing_pct"], r["badge_pct"], r["material_pct"],
         r["score"], " | ".join(r["alerts"]))
        for r in rows
    ))


def rating_csv(view: Mapping[str, Any]) -> str:
    header = ("O'rin", "O'qituvchi", "Baho", "O'tgan davr", "Darslar", "Baholangan", "Kechikish o'rt. (daq)",
              "Zonada %", "Tik turib %", "Bedjik %", "Ogohlantirishlar")
    return to_csv(header, (
        (t["place"], t["teacher"], t["score"], t["previous_score"], t["lessons"], t["scored"], t["late_avg"],
         t["presence_avg"], t["standing_avg"], t["badge_avg"], t["alerts"])
        for t in view["teachers"]
    ))
