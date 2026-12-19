"""Dars bahosi (0–100) va o'qituvchilar reytingi.

Har bir mezon 0..1 oralig'ida baholanadi. O'lchanmagan mezon (masalan, bedjik
o'chirilgan yoki agent yo'q) hisobdan chiqariladi va qolganlari og'irligi bo'yicha
normallashtiriladi — o'qituvchi tizim cheklovi uchun ball yo'qotmaydi.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from statistics import mean

from .analyzer import LessonReport
from .config import AnalysisConfig, ScoringConfig

CRITERIA_LABELS = {
    "punctuality": "Vaqtida",
    "presence": "Zonada",
    "standing": "Tik turib",
    "badge": "Bedjik",
    "material": "Material",
}


@dataclass(frozen=True)
class LessonScore:
    total: int
    parts: tuple[tuple[str, float], ...]  # (mezon, 0..1)


@dataclass(frozen=True)
class TeacherRating:
    teacher: str
    lessons: int
    scored: int
    score: float | None
    late_avg: float | None
    presence_avg: float | None
    standing_avg: float | None
    badge_avg: float | None
    alerts: int


def _clip(value: float) -> float:
    return max(0.0, min(1.0, value))


def criteria(
    report: LessonReport, scoring: ScoringConfig, analysis: AnalysisConfig
) -> dict[str, float]:
    if not report.has_camera_data:
        return {}
    parts: dict[str, float] = {}
    if report.late_min is None:  # o'qituvchi umuman ko'rinmadi
        parts["punctuality"] = 0.0
    else:
        missed = report.late_min + (report.early_leave_min or 0)
        parts["punctuality"] = _clip(1 - missed / scoring.late_zero_min)
    parts["presence"] = _clip((report.presence_pct or 0) / 100)
    if report.standing_pct is not None and report.posture_samples >= analysis.posture_min_samples:
        parts["standing"] = _clip(report.standing_pct / scoring.standing_target_pct)
    if report.badge_pct is not None and report.badge_samples >= analysis.badge_min_samples:
        parts["badge"] = _clip(report.badge_pct / 100)
    if report.agent_minutes > 0:
        material_pct = 100 * report.material_minutes / report.total_minutes
        parts["material"] = _clip(material_pct / scoring.material_target_pct)
    return parts


def score_lesson(
    report: LessonReport, scoring: ScoringConfig, analysis: AnalysisConfig
) -> LessonScore | None:
    """Kamera ma'lumoti bo'lmasa — baho yo'q (None): tizim nosozligi o'qituvchiga yozilmaydi."""
    parts = criteria(report, scoring, analysis)
    weights = {name: float(getattr(scoring, name)) for name in parts}
    total_weight = sum(weights.values())
    if total_weight == 0:
        return None
    total = sum(parts[name] * weights[name] for name in parts) / total_weight
    ordered = tuple((name, round(parts[name], 2)) for name in CRITERIA_LABELS if name in parts)
    return LessonScore(total=round(100 * total), parts=ordered)


def _avg(values: Iterable[float | None]) -> float | None:
    known = [v for v in values if v is not None]
    return round(mean(known), 1) if known else None


def rate_teachers(
    reports: Iterable[LessonReport], scoring: ScoringConfig, analysis: AnalysisConfig
) -> tuple[TeacherRating, ...]:
    """Davr bo'yicha o'rtacha ball; baholanmagan o'qituvchilar ro'yxat oxirida."""
    by_teacher: dict[str, list[LessonReport]] = defaultdict(list)
    for report in reports:
        by_teacher[report.lesson.teacher].append(report)
    ratings = []
    for teacher, items in by_teacher.items():
        scores = [s.total for r in items if (s := score_lesson(r, scoring, analysis)) is not None]
        ratings.append(
            TeacherRating(
                teacher=teacher,
                lessons=len(items),
                scored=len(scores),
                score=round(mean(scores), 1) if scores else None,
                late_avg=_avg(r.late_min for r in items),
                presence_avg=_avg(r.presence_pct for r in items),
                standing_avg=_avg(
                    r.standing_pct for r in items if r.posture_samples >= analysis.posture_min_samples
                ),
                badge_avg=_avg(r.badge_pct for r in items if r.badge_samples >= analysis.badge_min_samples),
                alerts=sum(len(r.alerts) for r in items),
            )
        )
    return tuple(sorted(ratings, key=lambda t: (t.score is None, -(t.score or 0), t.teacher)))
