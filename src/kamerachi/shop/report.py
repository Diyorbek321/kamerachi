"""Do'konning kunlik hisoboti: kassa qancha vaqt band bo'ldi, navbat, zal gavjumligi.

Hisob daqiqalar bo'yicha: har daqiqa uchun shu daqiqadagi namunalardan bitta qiymat.
Namunasi yo'q daqiqa — "ma'lumot yo'q" (kamera o'chiq), u xodimga ayb qilib yozilmaydi.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from statistics import median

from ..config import AppConfig
from ..i18n import tr
from ..storage import Storage, ZoneSample
from .config import ShopCamera, ShopZone, served_queues
from .sectors import sector

PRESENT_SHARE = 0.5  # daqiqa "band" — namunalarning kamida yarmida odam ko'rinsa
NO_DATA = "ma'lumot yo'q"


@dataclass(frozen=True)
class ZoneStats:
    camera: ShopCamera
    zone: ShopZone
    data_minutes: int
    staffed_minutes: int = 0
    coverage_pct: float | None = None
    empty_incidents: int = 0
    longest_empty_min: int = 0
    long_queue_minutes: int = 0
    peak: int | None = None
    busiest_hour: int | None = None  # soat (0..23), mahalliy vaqt
    busiest_avg: float | None = None
    entered: int = 0  # door
    exited: int = 0
    # post: bo'sh turgan, bog'langan navbatda esa mijoz bo'lgan daqiqalar (None — navbat ma'lumoti yo'q)
    waiting_minutes: int | None = None


@dataclass(frozen=True)
class ShopDayReport:
    day: date
    closed: bool
    open_minutes: int
    zones: tuple[ZoneStats, ...] = ()
    staff: tuple = ()  # staff_report.StaffDay
    absent: tuple[str, ...] = ()


def minute_values(
    samples: Sequence[ZoneSample], start_ts: float, total: int, reducer: Callable[[list[int]], float]
) -> tuple[float | None, ...]:
    buckets: list[list[int]] = [[] for _ in range(total)]
    for sample in samples:
        index = int((sample.ts - start_ts) // 60)
        if 0 <= index < total:
            buckets[index].append(sample.persons)
    return tuple(reducer(bucket) if bucket else None for bucket in buckets)


def runs_of_empty(states: Sequence[bool | None]) -> tuple[int, ...]:
    """Ketma-ket "bo'sh" daqiqalar uzunliklari. Ma'lumotsiz daqiqa zanjirni uzadi."""
    runs: list[int] = []
    run = 0
    for state in (*states, None):
        if state is False:
            run += 1
            continue
        if run:
            runs.append(run)
        run = 0
    return tuple(runs)


def _staffed(bucket: list[int]) -> float:
    return float(sum(1 for p in bucket if p > 0) / len(bucket) >= PRESENT_SHARE)


Builder = Callable[[ShopCamera, ShopZone, Sequence[ZoneSample], datetime, int], ZoneStats]


def _post_stats(camera: ShopCamera, zone: ShopZone, samples: Sequence[ZoneSample], start: datetime, total: int) -> ZoneStats:
    minutes = minute_values(samples, start.timestamp(), total, _staffed)
    states = [None if m is None else bool(m) for m in minutes]
    known = [s for s in states if s is not None]
    runs = runs_of_empty(states)
    return ZoneStats(
        camera, zone,
        data_minutes=len(known),
        staffed_minutes=sum(known),
        coverage_pct=round(100 * sum(known) / len(known), 1) if known else None,
        empty_incidents=sum(1 for run in runs if run >= (zone.max_empty_min or 1)),
        longest_empty_min=max(runs, default=0),
    )


def _queue_stats(camera: ShopCamera, zone: ShopZone, samples: Sequence[ZoneSample], start: datetime, total: int) -> ZoneStats:
    minutes = [m for m in minute_values(samples, start.timestamp(), total, median) if m is not None]
    return ZoneStats(
        camera, zone,
        data_minutes=len(minutes),
        long_queue_minutes=sum(1 for m in minutes if m >= (zone.max_people or 1)),
        peak=max((s.persons for s in samples), default=None),
    )


def _traffic_stats(camera: ShopCamera, zone: ShopZone, samples: Sequence[ZoneSample], start: datetime, total: int) -> ZoneStats:
    by_hour: dict[int, list[float]] = {}
    for index, value in enumerate(minute_values(samples, start.timestamp(), total, max)):
        if value is not None:
            hour = (start + timedelta(minutes=index)).hour  # soat chegarasi soat bo'yicha, ochilishdan emas
            by_hour.setdefault(hour, []).append(value)
    averages = {hour: sum(values) / len(values) for hour, values in by_hour.items()}
    busiest = max(averages, key=lambda hour: averages[hour], default=None)
    return ZoneStats(
        camera, zone,
        data_minutes=sum(len(values) for values in by_hour.values()),
        peak=max((s.persons for s in samples), default=None),
        busiest_hour=busiest,
        busiest_avg=round(averages[busiest], 1) if busiest is not None else None,
    )


def door_stats(camera: ShopCamera, zone: ShopZone, events: Sequence[tuple[float, str]], start: datetime) -> ZoneStats:
    """Kirdi/chiqdi va eng ko'p kirilgan soat. Hodisa bo'lmasa — 0 (eshik kamerasi ishlagan bo'lsa ham)."""
    entered = [ts for ts, direction in events if direction == "in"]
    by_hour: dict[int, int] = {}
    for ts in entered:
        hour = datetime.fromtimestamp(ts, start.tzinfo).hour
        by_hour[hour] = by_hour.get(hour, 0) + 1
    busiest = max(by_hour, key=lambda hour: by_hour[hour], default=None)
    return ZoneStats(
        camera, zone, data_minutes=len(events), entered=len(entered), exited=len(events) - len(entered),
        busiest_hour=busiest, busiest_avg=float(by_hour[busiest]) if busiest is not None else None,
    )


_BUILDERS: dict[str, Builder] = {"post": _post_stats, "queue": _queue_stats, "traffic": _traffic_stats}


def waiting_minutes(
    post: Sequence[ZoneSample], queues: Sequence[Sequence[ZoneSample]], start_ts: float, total: int
) -> int | None:
    """Post bo'sh (band emas) va kamida bitta navbatda mijoz bo'lgan daqiqalar. Ma'lumotsiz daqiqa — hisoblanmaydi.

    Post va navbat birga o'lchangan daqiqa umuman bo'lmasa — None (hisobot "kutmadi" deb aldamasin).
    """
    staffed = minute_values(post, start_ts, total, _staffed)
    busy = [minute_values(q, start_ts, total, _staffed) for q in queues]
    known = [i for i, s in enumerate(staffed) if s is not None and any(b[i] is not None for b in busy)]
    if not known:
        return None
    return sum(1 for i in known if staffed[i] == 0.0 and any(b[i] == 1.0 for b in busy))


def _with_waiting(stats: ZoneStats, storage: Storage, start: datetime, total: int) -> ZoneStats:
    queues = served_queues(stats.camera, stats.zone)
    if not queues:
        return stats
    begin, end = start.timestamp(), start.timestamp() + total * 60
    post = storage.zone_between(stats.camera.id, stats.zone.id, begin, end)
    lines = [storage.zone_between(stats.camera.id, q, begin, end) for q in queues]
    return dataclasses.replace(stats, waiting_minutes=waiting_minutes(post, lines, begin, total))


def compute_shop_day(config: AppConfig, storage: Storage, day: date) -> ShopDayReport:
    shop = config.shop
    if shop is None:
        raise ValueError("Do'kon rejimi uchun shop bo'limi kerak")
    start = datetime.combine(day, shop.open_at, tzinfo=config.tz)
    end = datetime.combine(day, shop.close_at, tzinfo=config.tz)
    total = int((end - start).total_seconds() // 60)
    if day.isoweekday() in shop.closed_weekdays:
        return ShopDayReport(day, closed=True, open_minutes=total)
    zones = tuple(
        door_stats(camera, zone, storage.door_between(camera.id, zone.id, start.timestamp(), end.timestamp()), start)
        if zone.kind == "door"
        else _BUILDERS[zone.kind](
            camera, zone, storage.zone_between(camera.id, zone.id, start.timestamp(), end.timestamp()), start, total
        )
        for camera in shop.cameras
        for zone in camera.zones
    )
    zones = tuple(_with_waiting(z, storage, start, total) for z in zones)
    from .staff_report import compute_staff_day

    staff, absent = compute_staff_day(config, storage, day)
    return ShopDayReport(day, closed=False, open_minutes=total, zones=zones, staff=staff, absent=absent)


# --- matn ------------------------------------------------------------------


def _post_lines(s: ZoneStats, present_label: str = "Xodim joyida", worker: str = "xodim") -> list[str]:
    lines = [f"📍 {s.camera.name} · {s.zone.name}"]
    if s.coverage_pct is None:
        return [*lines, "   " + tr(NO_DATA)]
    lines.append(tr("   {label}: {pct}% vaqt", label=tr(present_label), pct=f"{s.coverage_pct:.0f}"))
    if s.waiting_minutes is not None:
        lines.append(
            tr("   🛎 Mijoz {worker}siz kutdi: {n} daqiqa", worker=tr(worker), n=s.waiting_minutes)
            if s.waiting_minutes else tr("   Mijoz {worker}siz kutmadi ✅", worker=tr(worker))
        )
    if s.empty_incidents:
        lines.append(
            tr("   ⚠️ Bo'sh qoldi: {n} marta ({limit}+ daqiqa), eng uzuni {longest} daqiqa",
               n=s.empty_incidents, limit=s.zone.max_empty_min, longest=s.longest_empty_min)
        )
    else:
        lines.append(tr("   Uzoq bo'sh qolmadi ✅ ({limit}+ daqiqa)", limit=s.zone.max_empty_min))
    return lines


def _queue_lines(s: ZoneStats) -> list[str]:
    lines = [f"🧾 {s.camera.name} · {s.zone.name}"]
    if not s.data_minutes:
        return [*lines, "   " + tr(NO_DATA)]
    if s.long_queue_minutes:
        return [*lines, tr("   Navbat uzun ({limit}+ kishi): {minutes} daqiqa, eng ko'p {peak} kishi",
                             limit=s.zone.max_people, minutes=s.long_queue_minutes, peak=s.peak)]
    return [*lines, tr("   Navbat uzun bo'lmadi ✅ (eng ko'p {peak} kishi)", peak=s.peak)]


def _traffic_lines(s: ZoneStats) -> list[str]:
    lines = [f"👥 {s.camera.name} · {s.zone.name}"]
    if s.busiest_hour is None:
        return [*lines, "   " + tr(NO_DATA)]
    return [
        *lines,
        tr("   Eng gavjum soat: {hours} (o'rtacha {avg} kishi)", hours=_hour_range(s.busiest_hour), avg=f"{s.busiest_avg:.0f}"),
        tr("   Bir vaqtda eng ko'p: {peak} kishi", peak=s.peak),
    ]


def _hour_range(hour: int) -> str:
    return f"{hour:02d}:00–{(hour + 1) % 24:02d}:00"


def _door_lines(s: ZoneStats) -> list[str]:
    lines = [f"🚪 {s.camera.name} · {s.zone.name}", tr("   Kirdi: {entered} kishi, chiqdi: {exited}", entered=s.entered, exited=s.exited)]
    if s.busiest_hour is not None:
        lines.append(tr("   Eng ko'p kirilgan soat: {hours} ({avg} kishi)", hours=_hour_range(s.busiest_hour), avg=f"{s.busiest_avg:.0f}"))
    return lines


_LINES = {"post": _post_lines, "queue": _queue_lines, "traffic": _traffic_lines, "door": _door_lines}


def format_shop_report(config: AppConfig, report: ShopDayReport) -> str:
    shop = config.shop
    assert shop is not None  # compute_shop_day buni allaqachon tekshirgan
    kind = sector(shop.sector)
    header = tr("{icon} {name} — {day} kunlik hisobot", icon=kind.icon, name=shop.name, day=f"{report.day:%d.%m.%Y}")
    if report.closed:
        return f"{header}\n" + tr("Bugun dam olish kuni — kuzatuv o'tkazilmadi.")
    lines = [header, tr("Ish vaqti: {hours}", hours=f"{shop.open_at:%H:%M}–{shop.close_at:%H:%M}"), ""]
    for stats in report.zones:
        if stats.zone.kind == "post":
            lines.extend(_post_lines(stats, kind.present_label, kind.worker))
        else:
            lines.extend(_LINES[stats.zone.kind](stats))
    from .staff_report import staff_lines

    lines += staff_lines(config, report.staff, report.absent)
    lines += ["", tr("Odam soni kamera ko'rgan vaqt bo'yicha; kamera o'chgan vaqt hisobga kirmaydi.")]
    return "\n".join(lines)


def shop_daily_text(config: AppConfig, storage: Storage, day: date) -> str:
    return format_shop_report(config, compute_shop_day(config, storage, day))
