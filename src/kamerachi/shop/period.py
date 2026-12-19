"""Haftalik / oylik hisobot: kunlik natijalar yig'indisi + o'tgan davr bilan solishtirish.

Dam olish kunlari va ma'lumotsiz kunlar o'rtachaga kirmaydi (kamera o'chgan kun xodimga ayb emas).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta

from ..config import AppConfig
from ..i18n import tr
from ..storage import Storage
from .config import ShopCamera, ShopZone
from .report import ShopDayReport, ZoneStats, compute_shop_day
from .sectors import sector

WEEKDAYS = ("Du", "Se", "Ch", "Pa", "Ju", "Sh", "Ya")  # tr() orqali: Пн, Вт ...


@dataclass(frozen=True)
class ZonePeriod:
    camera: ShopCamera
    zone: ShopZone
    days_with_data: int
    coverage_pct: float | None = None  # post: o'rtacha (daqiqalar bo'yicha tortilgan)
    empty_incidents: int = 0
    long_queue_minutes: int = 0
    peak: int | None = None
    worst_day: date | None = None  # post: eng past qamrov; queue: eng uzun navbat; traffic: eng gavjum
    worst_value: float | None = None
    entered: int = 0  # door: davr bo'yicha jami


@dataclass(frozen=True)
class StaffPeriod:
    name: str
    days_seen: int
    late_days: int
    avg_late_min: int
    post_minutes: int


@dataclass(frozen=True)
class PeriodReport:
    first: date
    last: date
    open_days: int
    zones: tuple[ZonePeriod, ...]
    staff: tuple[StaffPeriod, ...] = ()
    previous: PeriodReport | None = None


def _days(first: date, last: date) -> list[date]:
    return [first + timedelta(days=i) for i in range((last - first).days + 1)]


def _zone_period(camera: ShopCamera, zone: ShopZone, days: Sequence[tuple[date, ZoneStats]]) -> ZonePeriod:
    with_data = [(day, s) for day, s in days if s.data_minutes]
    if not with_data:
        return ZonePeriod(camera, zone, 0)
    if zone.kind == "post":
        data = sum(s.data_minutes for _, s in with_data)
        staffed = sum(s.staffed_minutes for _, s in with_data)
        worst = min(with_data, key=lambda item: item[1].coverage_pct or 0.0)
        return ZonePeriod(
            camera, zone, len(with_data), round(100 * staffed / data, 1) if data else None,
            empty_incidents=sum(s.empty_incidents for _, s in with_data),
            worst_day=worst[0], worst_value=worst[1].coverage_pct,
        )
    if zone.kind == "queue":
        worst = max(with_data, key=lambda item: item[1].long_queue_minutes)
        return ZonePeriod(
            camera, zone, len(with_data),
            long_queue_minutes=sum(s.long_queue_minutes for _, s in with_data),
            peak=max((s.peak or 0) for _, s in with_data),
            worst_day=worst[0] if worst[1].long_queue_minutes else None,
            worst_value=float(worst[1].long_queue_minutes),
        )
    if zone.kind == "door":
        busiest_day = max(with_data, key=lambda item: item[1].entered)
        return ZonePeriod(
            camera, zone, len(with_data), entered=sum(s.entered for _, s in with_data),
            worst_day=busiest_day[0], worst_value=float(busiest_day[1].entered),
        )
    busiest = max(with_data, key=lambda item: item[1].busiest_avg or 0.0)
    return ZonePeriod(
        camera, zone, len(with_data), peak=max((s.peak or 0) for _, s in with_data),
        worst_day=busiest[0], worst_value=busiest[1].busiest_avg,
    )


def _staff_period(reports: Sequence[ShopDayReport]) -> tuple[StaffPeriod, ...]:
    seen: dict[str, list] = {}
    for report in reports:
        for item in report.staff:
            seen.setdefault(item.name, []).append(item)
    absent_only = {name for report in reports for name in report.absent} - set(seen)
    rows = []
    for name, items in seen.items():
        late = [i.late_min for i in items if i.late_min]
        rows.append(StaffPeriod(
            name, len(items), len(late), round(sum(late) / len(late)) if late else 0,
            sum(m for i in items for _, m in i.zone_minutes),
        ))
    rows += [StaffPeriod(name, 0, 0, 0, 0) for name in sorted(absent_only)]
    # Reyting: ko'p kelgan, kam kechikkan, postda ko'p turgan yuqorida
    return tuple(sorted(rows, key=lambda r: (-r.days_seen, r.late_days, -r.post_minutes, r.name)))


def compute_period(
    config: AppConfig, storage: Storage, first: date, last: date, with_previous: bool = True,
    previous_first: date | None = None,
) -> PeriodReport:
    """`previous_first` — solishtiriladigan davr boshi (oy uchun o'tgan kalendar oy); standart — teng uzunlik."""
    reports = [compute_shop_day(config, storage, day) for day in _days(first, last)]
    open_reports = [r for r in reports if not r.closed]
    shop = config.shop
    assert shop is not None
    zones = tuple(
        _zone_period(camera, zone, [
            (r.day, s) for r in open_reports for s in r.zones if s.camera.id == camera.id and s.zone.id == zone.id
        ])
        for camera in shop.cameras for zone in camera.zones
    )
    previous = None
    if with_previous:
        length = (last - first).days + 1
        start = previous_first or first - timedelta(days=length)
        previous = compute_period(config, storage, start, first - timedelta(days=1), False)
    return PeriodReport(first, last, len(open_reports), zones, _staff_period(open_reports), previous)


# --- matn ------------------------------------------------------------------


def _delta(now: float | None, before: float | None, unit: str, good_up: bool) -> str:
    if now is None or before is None:
        return ""
    diff = now - before
    if abs(diff) < 0.5:
        return tr(" (o'tgan davr bilan bir xil)")
    better = (diff > 0) == good_up
    return f" ({'🟢' if better else '🔴'} {'↑' if diff > 0 else '↓'}{abs(diff):.0f}{unit})"


def _day(d: date) -> str:
    return f"{d:%d.%m} ({tr(WEEKDAYS[d.weekday()])})"


def _zone_lines(z: ZonePeriod, before: ZonePeriod | None, present_label: str) -> list[str]:
    icon = {"post": "📍", "queue": "🧾", "traffic": "👥", "door": "🚪"}[z.zone.kind]
    lines = [f"{icon} {z.camera.name} · {z.zone.name}"]
    if not z.days_with_data:
        return [*lines, "   " + tr("ma'lumot yo'q")]
    prev = before if before is not None and before.days_with_data else None
    if z.zone.kind == "post":
        lines.append(tr("   {label}: {pct}% vaqt", label=tr(present_label), pct=f"{z.coverage_pct:.0f}")
                     + _delta(z.coverage_pct, prev.coverage_pct if prev else None, "%", True))
        lines.append(tr("   Uzoq bo'sh qolish: {n} marta", n=z.empty_incidents)
                     + _delta(z.empty_incidents, prev.empty_incidents if prev else None, "", False))
        if z.worst_day is not None and z.worst_value is not None:
            lines.append(tr("   Eng yomon kun: {day} — {pct}%", day=_day(z.worst_day), pct=f"{z.worst_value:.0f}"))
    elif z.zone.kind == "door":
        days = max(z.days_with_data, 1)
        lines.append(tr("   Kirdi: {n} kishi (kuniga o'rtacha {avg})", n=z.entered, avg=f"{z.entered / days:.0f}")
                     + _delta(z.entered, prev.entered if prev else None, tr(" kishi"), True))
        if z.worst_day is not None:
            lines.append(tr("   Eng ko'p kelgan kun: {day} — {n} kishi", day=_day(z.worst_day), n=f"{z.worst_value:.0f}"))
    elif z.zone.kind == "queue":
        lines.append(tr("   Uzun navbat jami: {n} daqiqa", n=z.long_queue_minutes)
                     + _delta(z.long_queue_minutes, prev.long_queue_minutes if prev else None, tr(" daq"), False))
        if z.worst_day is not None:
            lines.append(tr("   Eng og'ir kun: {day} — {n} daqiqa, eng ko'p {peak} kishi",
                            day=_day(z.worst_day), n=f"{z.worst_value:.0f}", peak=z.peak))
    else:
        if z.worst_day is not None and z.worst_value is not None:
            lines.append(tr("   Eng gavjum kun: {day} (soatlik o'rtacha {n} kishi)", day=_day(z.worst_day), n=f"{z.worst_value:.0f}"))
        lines.append(tr("   Bir vaqtda eng ko'p: {peak} kishi", peak=z.peak))
    return lines


def _staff_lines(staff: Sequence[StaffPeriod], open_days: int) -> list[str]:
    if not staff:
        return []
    lines = ["", tr("👤 Xodimlar reytingi (yuzidan tanilgan)")]
    medals = ("🥇", "🥈", "🥉")
    for place, s in enumerate(staff, start=1):
        mark = medals[place - 1] if place <= 3 and s.days_seen else f"{place}."
        text = tr("{mark} {name}: {seen}/{days} kun", mark=mark, name=s.name, seen=s.days_seen, days=open_days)
        if s.late_days:
            text += tr(", kechikdi {n} marta (o'rtacha {m} daq)", n=s.late_days, m=s.avg_late_min)
        if s.post_minutes >= 60:
            text += tr(", postda {h} soat", h=f"{s.post_minutes / 60:.0f}")
        elif s.post_minutes:
            text += tr(", postda {m} daq", m=s.post_minutes)
        lines.append(text)
    return lines


def format_period(config: AppConfig, report: PeriodReport, title: str) -> str:
    shop = config.shop
    assert shop is not None
    kind = sector(shop.sector)
    lines = [f"{kind.icon} {shop.name} — {tr(title)} · {report.first:%d.%m}–{report.last:%d.%m.%Y}",
             tr("Ish kunlari: {n}", n=report.open_days), ""]
    before = {(z.camera.id, z.zone.id): z for z in report.previous.zones} if report.previous else {}
    for zone in report.zones:
        lines.extend(_zone_lines(zone, before.get((zone.camera.id, zone.zone.id)), kind.present_label))
    lines += _staff_lines(report.staff, report.open_days)
    if report.previous is not None:
        lines += ["", tr("Solishtirish: {range} bilan. 🟢 yaxshilandi, 🔴 yomonlashdi.",
                         range=f"{report.previous.first:%d.%m}–{report.previous.last:%d.%m}")]
    return "\n".join(lines)


def shop_period_text(
    config: AppConfig, storage: Storage, first: date, last: date, title: str, previous_first: date | None = None
) -> str:
    return format_period(config, compute_period(config, storage, first, last, previous_first=previous_first), title)
