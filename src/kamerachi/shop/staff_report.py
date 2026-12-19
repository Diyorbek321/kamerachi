"""Kunlik hisobotning "Xodimlar" bo'limi: kim qachon tanildi, kechikish, qaysi postda qancha turdi.

Muhim: "birinchi tanilgan vaqt" — kelgan vaqtning taxmini. Xodim kirib, kamera yuzini
ko'rmaguncha bir necha daqiqa o'tishi mumkin. Postdagi vaqt: post "band" bo'lgan daqiqa
shu zonada eng yaqin (±identity_window_min) tanilgan odamga yoziladi.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from ..config import AppConfig
from ..i18n import tr
from ..storage import Sighting, Storage
from .report import minute_values

LATE_GRACE_MIN = 5
PRESENT_SHARE = 0.5


@dataclass(frozen=True)
class StaffDay:
    name: str
    first_ts: float
    last_ts: float
    late_min: int
    zone_minutes: tuple[tuple[str, int], ...] = ()


def attribute_minutes(
    staffed: Sequence[float | None], sightings: Sequence[Sighting], start_ts: float, window_min: int
) -> dict[str, int]:
    """Band daqiqalarni vaqt bo'yicha eng yaqin tanilgan odamga taqsimlaydi."""
    totals: dict[str, int] = {}
    limit = max(window_min, 1) * 60
    for index, value in enumerate(staffed):
        if not value:
            continue
        middle = start_ts + index * 60 + 30
        nearest = min(sightings, key=lambda s: abs(s.ts - middle), default=None)
        if nearest is not None and abs(nearest.ts - middle) <= limit:
            totals[nearest.name] = totals.get(nearest.name, 0) + 1
    return totals


def _staffed(bucket: list[int]) -> float:
    return float(sum(1 for p in bucket if p > 0) / len(bucket) >= PRESENT_SHARE)


def compute_staff_day(config: AppConfig, storage: Storage, day: date) -> tuple[tuple[StaffDay, ...], tuple[str, ...]]:
    """(tanilgan xodimlar, ro'yxatda bor lekin ko'rinmaganlar). Yuz tanish zonasi bo'lmasa — bo'sh."""
    shop = config.shop
    assert shop is not None
    zones = [(c, z) for c in shop.cameras for z in c.zones if z.identify]
    if not zones:
        return (), ()
    day_start = datetime.combine(day, time(0), tzinfo=config.tz)
    sightings = storage.sightings_between(day_start.timestamp(), (day_start + timedelta(days=1)).timestamp())
    open_start = datetime.combine(day, shop.open_at, tzinfo=config.tz)
    total = int((datetime.combine(day, shop.close_at, tzinfo=config.tz) - open_start).total_seconds() // 60)

    per_zone: dict[str, dict[str, int]] = {}
    for camera, zone in zones:
        if zone.kind != "post":
            continue
        samples = storage.zone_between(camera.id, zone.id, open_start.timestamp(), open_start.timestamp() + total * 60)
        staffed = minute_values(samples, open_start.timestamp(), total, _staffed)
        here = [s for s in sightings if s.camera_id == camera.id and s.zone_id == zone.id]
        for name, minutes in attribute_minutes(staffed, here, open_start.timestamp(), config.faces.identity_window_min).items():
            per_zone.setdefault(name, {})[zone.name] = per_zone.get(name, {}).get(zone.name, 0) + minutes

    names = sorted({s.name for s in sightings})
    staff = []
    for name in names:
        mine = [s.ts for s in sightings if s.name == name]
        late = int((min(mine) - open_start.timestamp()) // 60)
        staff.append(StaffDay(
            name, min(mine), max(mine), late if late > LATE_GRACE_MIN else 0,
            tuple(sorted(per_zone.get(name, {}).items())),
        ))
    absent = tuple(n for n, _ in storage.list_teachers() if n not in names)
    return tuple(staff), absent


def _duration(minutes: int) -> str:
    hours, rest = divmod(minutes, 60)
    return tr("{h} soat {m} daq", h=hours, m=rest) if hours else tr("{m} daq", m=rest)


def staff_lines(config: AppConfig, staff: Sequence[StaffDay], absent: Sequence[str]) -> list[str]:
    if not staff and not absent:
        return []
    lines = ["", tr("👤 Xodimlar (yuzidan tanilgan)")]
    for item in staff:
        first = datetime.fromtimestamp(item.first_ts, config.tz)
        last = datetime.fromtimestamp(item.last_ts, config.tz)
        text = f"   {item.name}: {first:%H:%M}–{last:%H:%M}"
        if item.late_min:
            text += tr(" ⚠️ kechikdi ~{m} daq", m=item.late_min)
        if item.zone_minutes:
            text += " · " + ", ".join(f"{zone}: {_duration(m)}" for zone, m in item.zone_minutes)
        lines.append(text)
    if absent:
        lines.append(tr("   Bugun tanilmadi: {names}", names=", ".join(absent)))
    lines.append(tr("   Vaqt — birinchi va oxirgi marta yuzi tanilgan payt (kelish-ketishning taxmini)."))
    return lines
