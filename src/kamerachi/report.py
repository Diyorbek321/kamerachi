"""Kunlik hisobot matni (Telegram uchun)."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from datetime import date

from .agent_rules import CATEGORY_LABELS
from .analyzer import LessonReport
from .i18n import tr
from .scoring import LessonScore, TeacherRating

Scorer = Callable[[LessonReport], LessonScore | None]

TELEGRAM_LIMIT = 4000


def _minutes(value: int | None) -> str:
    return "—" if value is None else tr("{m} daq", m=value)


def _screen_line(report: LessonReport) -> str:
    if report.agent_minutes == 0:
        return tr("🖥 Ekran: ma'lumot yo'q")
    pct = round(100 * report.material_minutes / report.total_minutes)
    parts = ", ".join(f"{tr(CATEGORY_LABELS.get(cat, cat))} {m}" for cat, m in report.screen_minutes)
    return tr("🖥 Material: {m} daq ({pct}%) · {parts}", m=report.material_minutes, pct=pct, parts=parts)


def _pct(value: float | None) -> str:
    return "—" if value is None else f"{value:.0f}%"


def format_lesson(report: LessonReport, room_name: str, score: LessonScore | None = None) -> str:
    lesson = report.lesson
    head = (
        f"{'⚠️' if report.alerts else '✅'} {room_name} · "
        f"{lesson.start:%H:%M}–{lesson.end:%H:%M} · {lesson.teacher}"
        + (f" ({lesson.group})" if lesson.group else "")
    )
    lines = [head]
    if report.has_camera_data:
        presence = "—" if report.presence_pct is None else f"{report.presence_pct:.0f}%"
        lines.append(
            tr("⏱ Kechikish: {late} · Erta ketish: {early}", late=_minutes(report.late_min), early=_minutes(report.early_leave_min))
        )
        lines.append(
            tr("👤 Zonada: {presence} · Eng uzoq yo'qlik: {m} daq", presence=presence, m=report.longest_absence_min)
            + (tr(" · O'quvchilar ~{n}", n=report.students_estimate) if report.students_estimate else "")
        )
        if report.identified_minutes is not None:
            lines.append(tr("🪪 Yuzi tanildi: {m} daqiqada", m=report.identified_minutes))
        if report.standing_pct is not None:
            lines.append(
                tr("🧍 Tik turib: {up}% · O'tirib: {down}%", up=f"{report.standing_pct:.0f}", down=f"{100 - report.standing_pct:.0f}")
            )
        if report.badge_pct is not None:
            lines.append(tr("🏷 Bedjik: {pct}% vaqtda ko'rindi", pct=f"{report.badge_pct:.0f}"))
    lines.append(_screen_line(report))
    if score is not None:
        lines.append(tr("⭐ Baho: {score}/100", score=score.total))
    lines.extend(f"   • {alert}" for alert in report.alerts)
    return "\n".join(lines)


def format_daily_report(
    day: date,
    reports: Sequence[LessonReport],
    room_names: Mapping[str, str],
    scorer: Scorer | None = None,
) -> str:
    header = tr("📊 {day} — darslar hisoboti", day=f"{day:%d.%m.%Y}")
    if not reports:
        return f"{header}\n\n" + tr("Bu kun uchun jadvalda dars yo'q.")
    flagged = sum(1 for r in reports if r.alerts)
    summary = tr("Darslar: {n} · Ogohlantirishli: {flagged}", n=len(reports), flagged=flagged)
    blocks = [
        format_lesson(r, room_names.get(r.lesson.room_id, r.lesson.room_id), scorer(r) if scorer else None)
        for r in reports
    ]
    return "\n\n".join([header, summary, *blocks])


MEDALS = ("🥇", "🥈", "🥉")


def _trend(now: float | None, before: float | None) -> str:
    """Ball o'zgarishi: ` (🟢 ↑6)`, ` (🔴 ↓4)`, ` (=)`; solishtirib bo'lmasa — bo'sh."""
    if now is None or before is None:
        return ""
    diff = now - before
    if abs(diff) < 0.5:
        return " (=)"
    return f" ({'🟢 ↑' if diff > 0 else '🔴 ↓'}{abs(diff):.0f})"


def _average(ratings: Sequence[TeacherRating]) -> float | None:
    """Darslar soni bo'yicha o'rtacha ball (ko'p dars o'tganning ulushi katta)."""
    scored = [r for r in ratings if r.score is not None and r.scored > 0]
    total = sum(r.scored for r in scored)
    return sum(r.score * r.scored for r in scored) / total if total else None  # type: ignore[operator]


def _summary(ratings: Sequence[TeacherRating], previous: Sequence[TeacherRating]) -> str | None:
    now, before = _average(ratings), _average(previous)
    if now is None or before is None:
        return None
    return tr("📊 O'rtacha: {now} ball (o'tgan davr: {before}){trend}",
              now=f"{now:.0f}", before=f"{before:.0f}", trend=_trend(round(now), round(before)))


def format_rating(
    first: date, last: date, ratings: Sequence[TeacherRating],
    previous: Sequence[TeacherRating] | None = None,
) -> str:
    """`previous` — oldingi xuddi shunday uzunlikdagi davr: har o'qituvchi yonida ball o'zgarishi."""
    header = tr("🏆 O'qituvchilar reytingi · {range}", range=f"{first:%d.%m}–{last:%d.%m.%Y}")
    if not ratings:
        return f"{header}\n\n" + tr("Bu davrda dars yo'q.")
    lines = [header]
    summary = _summary(ratings, previous) if previous is not None else None
    if summary is not None:
        lines.append(summary)
    lines.append("")
    before = {r.teacher: r.score for r in previous or ()}
    for place, r in enumerate(ratings, start=1):
        mark = MEDALS[place - 1] if place <= len(MEDALS) and r.score is not None else f"{place}."
        score = tr("baholanmadi") if r.score is None else tr("{n} ball", n=f"{r.score:.0f}")
        lines.append(tr(
            "{mark} {teacher} — {score} · darslar {scored}/{lessons} · kechikish ~{late} · tik {standing} · bedjik {badge}",
            mark=mark, teacher=r.teacher, score=score + _trend(r.score, before.get(r.teacher)),
            scored=r.scored, lessons=r.lessons,
            late="—" if r.late_avg is None else tr("{m} daq", m=f"{r.late_avg:.0f}"),
            standing=_pct(r.standing_avg), badge=_pct(r.badge_avg),
        ))
    return "\n".join(lines)


def chunk_message(text: str, limit: int = TELEGRAM_LIMIT) -> tuple[str, ...]:
    """Telegram 4096 belgidan uzun xabarni qabul qilmaydi — bloklar bo'yicha bo'ladi."""
    chunks: list[str] = []
    current = ""
    for block in text.split("\n\n"):
        pieces = [block[i : i + limit] for i in range(0, len(block), limit)] or [""]
        for piece in pieces:
            candidate = f"{current}\n\n{piece}" if current else piece
            if len(candidate) <= limit:
                current = candidate
            else:
                chunks.append(current)
                current = piece
    if current:
        chunks.append(current)
    return tuple(chunks)
