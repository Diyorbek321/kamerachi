"""Panel "Hisobot" bo'limi uchun ma'lumot: kun (soatlar bo'yicha) va davr (kunlar bo'yicha).

Grafik bitta o'lchov = bitta qator; qiymati yo'q nuqta None (kamera o'chiq) — 0 emas.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime, timedelta
from statistics import median
from typing import Any

from ..config import AppConfig
from ..storage import Storage
from .config import ShopCamera, ShopZone
from .period import compute_period
from .report import PRESENT_SHARE, ZoneStats, compute_shop_day, minute_values
from .sectors import sector

UNIT = {"post": "%", "queue": "kishi", "traffic": "kishi", "door": "kishi"}
MEASURE = {
    "post": "Joyida odam bo'lgan vaqt",
    "queue": "Navbatdagi eng ko'p odam",
    "traffic": "O'rtacha odam soni",
    "door": "Kirganlar soni",
}


def _staffed(bucket: list[int]) -> float:
    return float(sum(1 for p in bucket if p > 0) / len(bucket) >= PRESENT_SHARE)


def _hours(config: AppConfig) -> tuple[int, int]:
    shop = config.shop
    assert shop is not None
    last = shop.close_at.hour - (1 if shop.close_at.minute == 0 else 0)
    return shop.open_at.hour, max(shop.open_at.hour, last)


def hourly(config: AppConfig, storage: Storage, camera: ShopCamera, zone: ShopZone, day: date) -> list[dict[str, Any]]:
    first, last = _hours(config)
    points = []
    for hour in range(first, last + 1):
        start = datetime(day.year, day.month, day.day, hour, tzinfo=config.tz)
        end = start + timedelta(hours=1)
        if zone.kind == "door":
            events = storage.door_between(camera.id, zone.id, start.timestamp(), end.timestamp())
            value: float | None = float(sum(1 for _, d in events if d == "in"))
        else:
            samples = storage.zone_between(camera.id, zone.id, start.timestamp(), end.timestamp())
            reducer = {"post": _staffed, "queue": median, "traffic": max}[zone.kind]
            minutes = [m for m in minute_values(samples, start.timestamp(), 60, reducer) if m is not None]
            if not minutes:
                value = None
            elif zone.kind == "post":
                value = round(100 * sum(minutes) / len(minutes), 1)
            elif zone.kind == "queue":
                value = float(max(minutes))
            else:
                value = round(sum(minutes) / len(minutes), 1)
        points.append({"label": f"{hour:02d}:00", "value": value})
    return points


def _zone_summary(s: ZoneStats) -> dict[str, Any]:
    return {
        "camera": s.camera.name, "zone": s.zone.name, "kind": s.zone.kind,
        "coverage_pct": s.coverage_pct, "empty_incidents": s.empty_incidents,
        "longest_empty_min": s.longest_empty_min, "long_queue_minutes": s.long_queue_minutes,
        "peak": s.peak, "busiest_hour": s.busiest_hour, "entered": s.entered, "exited": s.exited,
        "has_data": bool(s.data_minutes) or s.zone.kind == "door",
    }


def day_view(config: AppConfig, storage: Storage, day: date) -> dict[str, Any]:
    report = compute_shop_day(config, storage, day)
    zones = []
    for stats in report.zones:
        item = _zone_summary(stats)
        item["measure"], item["unit"] = MEASURE[stats.zone.kind], UNIT[stats.zone.kind]
        item["series"] = [] if report.closed else hourly(config, storage, stats.camera, stats.zone, day)
        zones.append(item)
    staff = [
        {"name": s.name, "first": f"{datetime.fromtimestamp(s.first_ts, config.tz):%H:%M}",
         "last": f"{datetime.fromtimestamp(s.last_ts, config.tz):%H:%M}", "late_min": s.late_min,
         "post_minutes": sum(m for _, m in s.zone_minutes)}
        for s in report.staff
    ]
    return {"kind": "day", "first": day.isoformat(), "last": day.isoformat(), "closed": report.closed,
            "zones": zones, "staff": staff, "absent": list(report.absent), "present_label": sector(config.shop.sector).present_label}


def _daily_value(stats: ZoneStats) -> float | None:
    if stats.zone.kind == "door":
        return float(stats.entered)
    if not stats.data_minutes:
        return None
    if stats.zone.kind == "post":
        return stats.coverage_pct
    if stats.zone.kind == "queue":
        return float(stats.long_queue_minutes)
    return stats.busiest_avg


DAILY_MEASURE = {
    "post": ("Joyida odam bo'lgan vaqt", "%"),
    "queue": ("Uzun navbat davomiyligi", "daq"),
    "traffic": ("Eng gavjum soatdagi o'rtacha", "kishi"),
    "door": ("Kirganlar soni", "kishi"),
}


def period_view(config: AppConfig, storage: Storage, first: date, last: date) -> dict[str, Any]:
    report = compute_period(config, storage, first, last)
    days = [first + timedelta(days=i) for i in range((last - first).days + 1)]
    daily = [compute_shop_day(config, storage, day) for day in days]
    before = {(z.camera.id, z.zone.id): z for z in report.previous.zones} if report.previous else {}
    zones = []
    for index, z in enumerate(report.zones):
        prev = before.get((z.camera.id, z.zone.id))
        measure, unit = DAILY_MEASURE[z.zone.kind]
        zones.append({
            "camera": z.camera.name, "zone": z.zone.name, "kind": z.zone.kind, "measure": measure, "unit": unit,
            "days_with_data": z.days_with_data, "coverage_pct": z.coverage_pct, "empty_incidents": z.empty_incidents,
            "long_queue_minutes": z.long_queue_minutes, "peak": z.peak, "entered": z.entered,
            "previous": None if prev is None or not prev.days_with_data else {
                "coverage_pct": prev.coverage_pct, "empty_incidents": prev.empty_incidents,
                "long_queue_minutes": prev.long_queue_minutes, "entered": prev.entered,
            },
            "series": [
                {"label": f"{d.day:02d}.{d.month:02d}", "value": None if r.closed else _daily_value(r.zones[index])}
                for d, r in zip(days, daily, strict=True)
            ],
        })
    staff = [
        {"name": s.name, "days_seen": s.days_seen, "late_days": s.late_days, "avg_late_min": s.avg_late_min,
         "post_minutes": s.post_minutes}
        for s in report.staff
    ]
    return {"kind": "period", "first": first.isoformat(), "last": last.isoformat(), "open_days": report.open_days,
            "zones": zones, "staff": staff, "present_label": sector(config.shop.sector).present_label}


def view(config: AppConfig, storage: Storage, last: date, span: str, today: date | None = None) -> dict[str, Any]:
    """Hafta/oy bugun bilan tugasa — bugun chiqariladi: tugallanmagan kun o'tgan to'liq davr bilan
    solishtirilsa "yomonlashdi" degan noto'g'ri xulosa chiqadi."""
    if span == "day":
        return day_view(config, storage, last)
    partial = today is not None and last >= today
    if partial:
        last = today - timedelta(days=1)
    first = last - timedelta(days=6) if span == "week" else last.replace(day=1)
    return {**period_view(config, storage, first, last), "excluded_today": partial}


__all__: Sequence[str] = ("view", "day_view", "period_view", "hourly")
