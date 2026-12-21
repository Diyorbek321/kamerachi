"""Avtomatik hisobotlar: har kuni `daily_at` da kunlik hisobot, belgilangan kunda haftalik reyting.

Monoblok kechasi o'chirib qo'yilsa, ertasi kuni yoqilganda kechagi hisobot yuboriladi
(tizim birinchi ishga tushgan kundan oldingi kunlar yuborilmaydi).
Har bir hisobot bazada belgilanadi: qayta ishga tushirish ikki marta yubormaydi.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from datetime import date, datetime, timedelta

from .config import AppConfig, AutoReportConfig
from .daily import compute_day, compute_period, load_lessons
from .i18n import tr
from .report import format_daily_report, format_rating
from .scoring import rate_teachers, score_lesson
from .storage import Storage

logger = logging.getLogger("kamerachi.autoreport")

CHECK_EVERY_SEC = 30
RATING_DAYS = 7

Job = tuple[str, date]  # ("daily" | "weekly" | "monthly", kun)
Sender = Callable[[str], None]


def due_jobs(
    now: datetime,
    cfg: AutoReportConfig,
    was_sent: Callable[[str, date], bool],
    since: date | None,
) -> tuple[Job, ...]:
    """`since` — tizim birinchi ishga tushgan kun: undan oldingi kunlar hech qachon yuborilmaydi."""
    today = now.date()
    yesterday = today - timedelta(days=1)
    days = [yesterday, today] if since is not None and yesterday >= since else [today]
    jobs: list[Job] = []
    for day in days:
        if day == today and now.time() < cfg.daily_at:
            continue
        if not was_sent("daily", day):
            jobs.append(("daily", day))
        if cfg.weekly_rating_weekday == day.isoweekday() and not was_sent("weekly", day):
            jobs.append(("weekly", day))
        if cfg.monthly and day.day == 1 and not was_sent("monthly", day):
            jobs.append(("monthly", day))
    return tuple(jobs)


def daily_text(config: AppConfig, storage: Storage, day: date) -> str:
    if config.is_shop:
        from .shop.report import shop_daily_text

        return shop_daily_text(config, storage, day)
    reports = compute_day(config, storage, load_lessons(config), day)
    return format_daily_report(
        day, reports, {r.id: r.name for r in config.rooms},
        lambda r: score_lesson(r, config.scoring, config.analysis),
    )


def rating_text(config: AppConfig, storage: Storage, last: date, days: int = RATING_DAYS) -> str:
    lessons = load_lessons(config)
    ratings = rate_teachers(compute_period(config, storage, lessons, last, days), config.scoring, config.analysis)
    # Oldingi xuddi shunday davr (hafta → o'tgan hafta) — har o'qituvchi yonida ball o'zgarishi.
    before = compute_period(config, storage, lessons, last - timedelta(days=days), days)
    previous = rate_teachers(before, config.scoring, config.analysis)
    return format_rating(last - timedelta(days=days - 1), last, ratings, previous)


def previous_month(day: date) -> tuple[date, date]:
    last = day.replace(day=1) - timedelta(days=1)
    return last.replace(day=1), last


def week_text(config: AppConfig, storage: Storage, last: date) -> str:
    """Haftalik: do'konda — zonalar + xodimlar; o'quv markazda — o'qituvchilar reytingi."""
    if not config.is_shop:
        return rating_text(config, storage, last)
    from .shop.period import shop_period_text

    return shop_period_text(config, storage, last - timedelta(days=RATING_DAYS - 1), last, "haftalik hisobot")


def month_text(config: AppConfig, storage: Storage, first: date, last: date) -> str:
    if not config.is_shop:
        return tr("📅 Oylik") + "\n" + rating_text(config, storage, last, (last - first).days + 1)
    from .shop.period import shop_period_text

    before = (first - timedelta(days=1)).replace(day=1)
    return shop_period_text(config, storage, first, last, "oylik hisobot", previous_first=before)


def job_text(config: AppConfig, storage: Storage, kind: str, day: date) -> str:
    if kind == "daily":
        return daily_text(config, storage, day)
    if kind == "weekly":
        return week_text(config, storage, day)
    return month_text(config, storage, *previous_month(day))


def run_due(config: AppConfig, storage: Storage, now: datetime, send: Sender) -> int:
    """Vaqti kelgan hisobotlarni yuboradi; yuborilganlar soni. Xato keyingi tekshiruvda qayta uriniladi."""
    first = storage.first_sent_day()
    if first is None:
        storage.mark_sent("init", now.date().isoformat(), now.timestamp())
    since = date.fromisoformat(first) if first else now.date()
    schedule = config.autoreport
    jobs = due_jobs(now, schedule, lambda kind, day: storage.was_sent(kind, day.isoformat()), since)
    sent = 0
    for kind, day in jobs:
        text = job_text(config, storage, kind, day)
        send(text)
        storage.mark_sent(kind, day.isoformat(), now.timestamp())
        logger.info("Avtomatik hisobot yuborildi: %s %s", kind, day)
        sent += 1
    return sent


def run_scheduler(
    config: AppConfig,
    storage: Storage,
    stop: threading.Event,
    send: Sender,
    clock: Callable[[], float] = time.time,
    interval: float = CHECK_EVERY_SEC,
) -> None:
    while not stop.is_set():
        try:
            run_due(config, storage, datetime.fromtimestamp(clock(), config.tz), send)
        except Exception:  # Telegram/tarmoq xatosi — worker to'xtamasin, keyinroq qayta urinadi
            logger.exception("Avtomatik hisobotni yuborib bo'lmadi")
        stop.wait(interval)
