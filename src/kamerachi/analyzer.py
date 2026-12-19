"""Dars tahlili: kamera va kompyuter agenti namunalaridan har bir dars uchun hisobot.

Har bir dars daqiqalarga bo'linadi. Daqiqa "o'qituvchi bor" deb hisoblanadi,
agar shu daqiqadagi namunalarning kamida `presence_ratio_per_minute` qismida
dars zonasida odam ko'rinsa. Namuna bo'lmagan daqiqa — "ma'lumot yo'q" (None).
"""

from __future__ import annotations

import dataclasses
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from statistics import median
from zoneinfo import ZoneInfo

from .agent_rules import MATERIAL_CATEGORIES
from .config import AnalysisConfig
from .i18n import tr
from .schedule import Lesson
from .storage import AgentSample, PresenceSample

MinuteState = bool | None


@dataclass(frozen=True)
class LessonReport:
    lesson: Lesson
    day: date
    total_minutes: int
    camera_minutes: int
    late_min: int | None
    early_leave_min: int | None
    presence_pct: float | None
    longest_absence_min: int
    students_estimate: int | None
    screen_minutes: tuple[tuple[str, int], ...]
    alerts: tuple[str, ...] = ()
    zone_minutes: int = 0  # yuz tekshiruvidan oldin: zonada kimdir bo'lgan daqiqalar
    identified_minutes: int | None = None  # None — yuz tanish o'chirilgan
    other_teacher: str | None = None
    standing_pct: float | None = None  # o'qituvchi bor paytdagi tik turish ulushi
    posture_samples: int = 0
    badge_pct: float | None = None  # o'qituvchi bor paytda bedjik ko'ringan ulush
    badge_samples: int = 0

    @property
    def has_camera_data(self) -> bool:
        return self.camera_minutes > 0

    @property
    def agent_minutes(self) -> int:
        return sum(minutes for _, minutes in self.screen_minutes)

    @property
    def material_minutes(self) -> int:
        return sum(m for cat, m in self.screen_minutes if cat in MATERIAL_CATEGORIES)


def lesson_window(lesson: Lesson, day: date, tz: ZoneInfo) -> tuple[float, float]:
    start = datetime.combine(day, lesson.start, tzinfo=tz)
    end = datetime.combine(day, lesson.end, tzinfo=tz)
    return start.timestamp(), end.timestamp()


def _minute_index(ts: float, start_ts: float, total: int) -> int | None:
    index = int((ts - start_ts) // 60)
    return index if 0 <= index < total else None


def minute_presence(
    samples: Sequence[PresenceSample], start_ts: float, total: int, ratio: float
) -> tuple[MinuteState, ...]:
    buckets: list[list[bool]] = [[] for _ in range(total)]
    for sample in samples:
        index = _minute_index(sample.ts, start_ts, total)
        if index is not None:
            buckets[index].append(sample.persons_in_zone > 0)
    return tuple(None if not b else sum(b) / len(b) >= ratio for b in buckets)


def longest_absence(minutes: Sequence[MinuteState]) -> int:
    """Ketma-ket eng uzun "yo'q" daqiqalar. Ma'lumotsiz daqiqa zanjirni uzadi.

    `analyze_lesson` bunga faqat kelgan va ketgan payt orasini beradi, shunda
    kechikish va erta ketish ikki marta (yo'qlik sifatida ham) hisoblanmaydi.
    """
    best = run = 0
    for state in minutes:
        run = run + 1 if state is False else 0
        best = max(best, run)
    return best


def screen_usage(
    samples: Sequence[AgentSample], start_ts: float, total: int
) -> tuple[tuple[str, int], ...]:
    """Har daqiqaga eng ko'p uchragan toifa; natija toifa bo'yicha daqiqalar soni."""
    buckets: list[list[str]] = [[] for _ in range(total)]
    for sample in samples:
        index = _minute_index(sample.ts, start_ts, total)
        if index is not None:
            buckets[index].append(sample.category)
    winners = Counter(Counter(b).most_common(1)[0][0] for b in buckets if b)
    return tuple(sorted(winners.items(), key=lambda item: (-item[1], item[0])))


MIN_OTHER_TEACHER_SAMPLES = 3


def _same_person(a: str, b: str) -> bool:
    return a.strip().casefold() == b.strip().casefold()


def recognized_minutes(
    samples: Sequence[PresenceSample], start_ts: float, total: int, teacher: str
) -> frozenset[int]:
    indices = (
        _minute_index(s.ts, start_ts, total)
        for s in samples
        if s.teacher is not None and _same_person(s.teacher, teacher)
    )
    return frozenset(i for i in indices if i is not None)


def require_identity(
    minutes: Sequence[MinuteState], recognized: frozenset[int], window: int
) -> tuple[MinuteState, ...]:
    """Zonadagi odam faqat yaqin `window` daqiqa ichida yuzi tanilgan bo'lsa o'qituvchi hisoblanadi.

    O'qituvchi doskaga o'girilganda yuzi ko'rinmaydi — shuning uchun har daqiqada emas,
    yaqin oraliqda bir marta tanilishi yetarli. Doskaga chiqqan o'quvchi bu shartdan o'tmaydi.
    """
    return tuple(
        state if not state else any(abs(i - r) <= window for r in recognized)
        for i, state in enumerate(minutes)
    )


def other_teacher(samples: Sequence[PresenceSample], teacher: str) -> str | None:
    """Jadvaldagi emas, boshqa ro'yxatdagi o'qituvchi tanilganmi (o'rniga dars o'tish)."""
    others = Counter(
        s.teacher for s in samples if s.teacher is not None and not _same_person(s.teacher, teacher)
    )
    if not others:
        return None
    name, count = others.most_common(1)[0]
    return name if count >= MIN_OTHER_TEACHER_SAMPLES else None


def posture_share(
    samples: Sequence[PresenceSample], start_ts: float, present: frozenset[int], total: int
) -> tuple[float | None, int]:
    """O'qituvchi bor daqiqalardagi holati aniq namunalar ichida tik turish ulushi (%)."""
    known = [
        s.posture
        for s in samples
        if s.posture is not None and _minute_index(s.ts, start_ts, total) in present
    ]
    if not known:
        return None, 0
    return round(100 * known.count("standing") / len(known), 1), len(known)


def badge_share(
    samples: Sequence[PresenceSample], start_ts: float, present: frozenset[int], total: int
) -> tuple[float | None, int]:
    """O'qituvchi bor daqiqalarda bedjik aniqlangan namunalar ulushi (%)."""
    known = [
        s.badge
        for s in samples
        if s.badge is not None and _minute_index(s.ts, start_ts, total) in present
    ]
    if not known:
        return None, 0
    return round(100 * sum(known) / len(known), 1), len(known)


def students_estimate(samples: Sequence[PresenceSample]) -> int | None:
    values = [max(0, s.persons_total - s.persons_in_zone) for s in samples]
    return round(median(values)) if values else None


def analyze_lesson(
    lesson: Lesson,
    day: date,
    tz: ZoneInfo,
    presence: Sequence[PresenceSample],
    agent: Sequence[AgentSample],
    config: AnalysisConfig,
    identity_window: int | None = None,
) -> LessonReport:
    """`identity_window` berilsa (yuz tanish yoqilgan), zonadagi odam yuzi tanilishi shart."""
    start_ts, _ = lesson_window(lesson, day, tz)
    total = lesson.duration_minutes
    zone = minute_presence(presence, start_ts, total, config.presence_ratio_per_minute)
    recognized = recognized_minutes(presence, start_ts, total, lesson.teacher)
    minutes = zone if identity_window is None else require_identity(zone, recognized, identity_window)
    known = [state for state in minutes if state is not None]
    known_idx = [i for i, state in enumerate(minutes) if state is not None]
    present_idx = [i for i, state in enumerate(minutes) if state]

    # Kechikish/erta ketish faqat ma'lumot bor daqiqalarga nisbatan: kamera o'chgan
    # vaqt o'qituvchiga ayb qilib yozilmaydi (u "to'liq emas" ogohlantirishida chiqadi).
    standing_pct, posture_samples = posture_share(presence, start_ts, frozenset(present_idx), total)
    badge_pct, badge_samples = badge_share(presence, start_ts, frozenset(present_idx), total)
    report = LessonReport(
        lesson=lesson,
        day=day,
        total_minutes=total,
        camera_minutes=len(known),
        late_min=present_idx[0] - known_idx[0] if present_idx else None,
        early_leave_min=known_idx[-1] - present_idx[-1] if present_idx else None,
        presence_pct=round(100 * sum(known) / len(known), 1) if known else None,
        longest_absence_min=longest_absence(
            minutes[present_idx[0] : present_idx[-1] + 1] if present_idx else minutes
        ),
        students_estimate=students_estimate(presence),
        screen_minutes=screen_usage(agent, start_ts, total),
        zone_minutes=sum(1 for state in zone if state),
        standing_pct=standing_pct,
        posture_samples=posture_samples,
        badge_pct=badge_pct,
        badge_samples=badge_samples,
        identified_minutes=None if identity_window is None else len(recognized),
        other_teacher=other_teacher(presence, lesson.teacher) if identity_window is not None else None,
    )
    return dataclasses.replace(report, alerts=build_alerts(report, config))


def build_alerts(report: LessonReport, config: AnalysisConfig) -> tuple[str, ...]:
    return (
        _camera_alerts(report, config)
        + _posture_alerts(report, config)
        + _badge_alerts(report, config)
        + _screen_alerts(report)
    )


def _badge_alerts(report: LessonReport, config: AnalysisConfig) -> tuple[str, ...]:
    if report.badge_pct is None or report.badge_samples < config.badge_min_samples:
        return ()
    if report.badge_pct < config.badge_alert_pct:
        return (tr("Bedjik taqilmagan (ko'rindi: {pct}%)", pct=f"{report.badge_pct:.0f}"),)
    return ()


def _posture_alerts(report: LessonReport, config: AnalysisConfig) -> tuple[str, ...]:
    if report.standing_pct is None or report.posture_samples < config.posture_min_samples:
        return ()
    if report.standing_pct < config.standing_alert_pct:
        return (tr("Darsning ko'p qismida o'tirdi (tik turib: {pct}%)", pct=f"{report.standing_pct:.0f}"),)
    return ()


def _camera_alerts(report: LessonReport, config: AnalysisConfig) -> tuple[str, ...]:
    if not report.has_camera_data:
        return (tr("Kamera ma'lumoti yo'q"),)
    alerts: list[str] = []
    if report.other_teacher:
        alerts.append(tr("Darsda boshqa o'qituvchi tanildi: {name}", name=report.other_teacher))
    if report.late_min is None:
        unrecognized = report.identified_minutes is not None and report.zone_minutes > 0
        alerts.append(
            tr("O'qituvchi yuzi tanilmadi — zonada boshqa odam bo'lgan")
            if unrecognized
            else tr("O'qituvchi dars zonasida ko'rinmadi")
        )
    else:
        if report.late_min >= config.late_alert_min:
            alerts.append(tr("{m} daqiqa kechikdi", m=report.late_min))
        if report.early_leave_min is not None and report.early_leave_min >= config.early_alert_min:
            alerts.append(tr("{m} daqiqa erta tugatdi", m=report.early_leave_min))
    if report.longest_absence_min >= config.absence_alert_min:
        alerts.append(tr("Darsda {m} daqiqa yo'q bo'ldi", m=report.longest_absence_min))
    if report.camera_minutes < config.min_coverage_ratio * report.total_minutes:
        alerts.append(
            tr("Kamera ma'lumoti to'liq emas ({got}/{total} daq)", got=report.camera_minutes, total=report.total_minutes)
        )
    return tuple(alerts)


def _screen_alerts(report: LessonReport) -> tuple[str, ...]:
    if report.agent_minutes == 0:
        return (tr("Kompyuter agentidan ma'lumot yo'q"),)
    if report.material_minutes == 0:
        return (tr("Prezentatsiya/video ishlatilmadi"),)
    return ()
