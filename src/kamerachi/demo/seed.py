"""Demo bazasini 2 haftalik "real-ga o'xshash" tarix bilan to'ldirish (deterministik — har safar bir xil)."""

from __future__ import annotations

import math
import random
from datetime import date, datetime, timedelta

import numpy as np

from ..config import AppConfig
from ..storage import Sighting, Storage

STAFF = ("Dilnoza", "Sardor")
EMBEDDING_SIZE = 128


def _rush(hour: float) -> float:
    """Tushlik va kechki payt gavjum."""
    return 1 + 1.6 * math.exp(-((hour - 13) ** 2) / 3) + 1.3 * math.exp(-((hour - 19) ** 2) / 3)


def _gallery(storage: Storage, rnd: random.Random, now: float) -> None:
    for name in STAFF:  # tasodifiy vektor — demoda yuz tanish ishlamaydi, faqat ro'yxat uchun
        vector = np.array([rnd.gauss(0, 1) for _ in range(EMBEDDING_SIZE)], dtype=np.float32)
        storage.add_teacher_faces(name, [vector / np.linalg.norm(vector)], now)


def _day(config: AppConfig, storage: Storage, rnd: random.Random, day: date, until: datetime) -> None:
    shop = config.shop
    assert shop is not None
    tz = config.tz
    start = datetime.combine(day, shop.open_at, tzinfo=tz)
    end = min(datetime.combine(day, shop.close_at, tzinfo=tz), until)
    gap_at = rnd.randint(11 * 60, 18 * 60) if rnd.random() < 0.5 else None  # ba'zi kun kassa uzoq bo'sh qoladi
    gap_len = rnd.randint(8, 25)
    rows: list[tuple[str, str, float, int]] = []
    minute = start
    while minute < end:
        hour = minute.hour + minute.minute / 60
        rush = _rush(hour) * (0.85 if day.isoweekday() < 5 else 1.15)
        of_day = minute.hour * 60 + minute.minute
        for camera in shop.cameras:
            counts: dict[str, int] = {}
            for zone in camera.zones:
                if zone.kind == "post":
                    away = gap_at is not None and gap_at <= of_day < gap_at + gap_len
                    counts[zone.id] = 0 if away or rnd.random() < 0.05 else 1
                elif zone.kind == "queue":
                    counts[zone.id] = max(0, round(rnd.gauss(rush * 1.05, 0.9)))
                elif zone.kind == "traffic":
                    counts[zone.id] = max(0, round(rnd.gauss(rush * 4, 1.5)))
            rows += [(camera.id, zone_id, minute.timestamp() + 5, n) for zone_id, n in counts.items()]
        minute += timedelta(minutes=1)
    storage.add_zone_rows(rows)
    for camera in shop.cameras:
        for zone in camera.zones:
            if zone.kind != "door":
                continue
            events = []
            hour = start
            while hour < end:
                for _ in range(round(_rush(hour.hour + 0.5) * rnd.uniform(12, 20))):
                    ts = hour.timestamp() + rnd.uniform(0, 3599)
                    if ts < end.timestamp():
                        events += [(camera.id, zone.id, ts, "in"), (camera.id, zone.id, ts + rnd.uniform(300, 2400), "out")]
                hour += timedelta(hours=1)
            storage.add_door_events([e for e in events if e[2] < end.timestamp()])
    identify = [(c.id, z.id) for c in shop.cameras for z in c.zones if z.identify]
    if identify and end > start:
        camera_id, zone_id = identify[0]
        # Ikkala xodim ochilishda keladi (kechikish ochilish vaqtiga nisbatan), kassada navbatma-navbat turadi
        sightings = []
        for index, name in enumerate(STAFF):
            if rnd.random() < 0.12:  # ba'zan kelmaydi
                continue
            late = rnd.choice((0, 1, 2, 3, 4, 12, 25)) if index else rnd.choice((0, 1, 2, 4))
            moment = start + timedelta(minutes=late + 5 * index)
            while moment < end - timedelta(minutes=rnd.randint(1, 15)):
                sightings.append(Sighting(camera_id, zone_id, moment.timestamp(), name, 0.8))
                moment += timedelta(minutes=rnd.randint(16, 24))
        storage.add_sightings(sightings)


def seed(config: AppConfig, storage: Storage, now: datetime, days: int = 14) -> None:
    """`days` kun oldindan to hozirgacha (bugun — hozirgi daqiqagacha)."""
    rnd = random.Random(20261124)
    _gallery(storage, rnd, now.timestamp())
    shop = config.shop
    assert shop is not None
    for offset in range(days, -1, -1):
        day = now.date() - timedelta(days=offset)
        if day.isoweekday() in shop.closed_weekdays:
            continue
        _day(config, storage, rnd, day, now)
