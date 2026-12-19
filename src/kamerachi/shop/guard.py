"""Xavfsizlik nazorati: yopiq vaqtda odam, kamera uzildi, kamera yopildi / qorong'i.

Hammasi sof holat mashinalari — vaqt va kadr tashqaridan beriladi (testlash oson).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

import numpy as np

from ..i18n import tr
from .config import ShopCamera, ShopConfig
from .watch import Alert

AFTER_HOURS_CONFIRM_SEC = 20.0  # odam shuncha vaqt ko'rinsa — signal (bir lahzalik soxta aniqlash emas)
OFFLINE_ALERT_SEC = 180.0  # kamera shuncha vaqt kadr bermasa — xabar
DARK_ALERT_SEC = 120.0  # ochiq vaqtda kadr shuncha vaqt qop-qora/bir xil bo'lsa — xabar
DARK_MEAN = 25.0  # kulrang o'rtacha shundan past — qorong'i
FLAT_STD = 6.0  # kulrang tarqoqlik shundan past — linza yopilgan / bir xil rang


def _minutes(moment: datetime) -> int:
    return moment.hour * 60 + moment.minute


def in_quiet_hours(moment: datetime, shop: ShopConfig) -> bool:
    """Yopiq vaqtmi (tinch oraliqni hisobga olib). Dam olish kuni — kun bo'yi yopiq."""
    if moment.isoweekday() in shop.closed_weekdays:
        return True
    now = _minutes(moment)
    start = _minutes(datetime.combine(moment.date(), shop.open_at)) - shop.after_hours_grace_min
    end = _minutes(datetime.combine(moment.date(), shop.close_at)) + shop.after_hours_grace_min
    return now < start or now >= end


def is_blind(image: np.ndarray) -> bool:
    """Kadr qop-qora yoki bir xil rang (linza yopilgan, burilgan devorga, chiroq o'chgan)."""
    gray = image.mean(axis=2) if image.ndim == 3 else image
    small = gray[::8, ::8]
    return float(small.mean()) < DARK_MEAN or float(small.std()) < FLAT_STD


@dataclass(frozen=True)
class _Seen:
    since: float | None = None
    last_alert: float | None = None


class AfterHoursGuard:
    def __init__(self, shop: ShopConfig, tz) -> None:  # noqa: ANN001 — ZoneInfo
        self._shop = shop
        self._tz = tz
        self._state: dict[str, _Seen] = {}

    def observe(self, camera: ShopCamera, persons: int, ts: float) -> Alert | None:
        shop = self._shop
        if not shop.after_hours_alert or not in_quiet_hours(datetime.fromtimestamp(ts, self._tz), shop):
            self._state.pop(camera.id, None)
            return None
        state = self._state.get(camera.id, _Seen())
        if persons <= 0:
            self._state[camera.id] = _Seen(None, state.last_alert)
            return None
        since = state.since if state.since is not None else ts
        cooled = state.last_alert is None or ts - state.last_alert >= shop.alert_cooldown_min * 60
        if ts - since < AFTER_HOURS_CONFIRM_SEC or not cooled:
            self._state[camera.id] = _Seen(since, state.last_alert)
            return None
        self._state[camera.id] = _Seen(since, ts)
        moment = datetime.fromtimestamp(ts, self._tz)
        text = tr("🚨 {camera}: yopiq vaqtda odam ko'rindi ({persons} kishi, {time})", camera=camera.name, persons=persons, time=f"{moment:%H:%M}")
        return Alert(camera.id, "", "after_hours", text, ts)


class NamedCamera(Protocol):
    """Do'kon kamerasi ham, o'quv markaz xonasi ham mos keladi."""

    @property
    def id(self) -> str: ...

    @property
    def name(self) -> str: ...


@dataclass(frozen=True)
class _Health:
    offline_since: float | None = None
    offline_alerted: bool = False
    blind_since: float | None = None
    blind_alerted: bool = False


class CameraHealth:
    """Kamera uzilishi va yopilishi. Har biri bir marta xabar beradi va tiklanganda yana bir marta."""

    def __init__(self) -> None:
        self._state: dict[str, _Health] = {}

    def observe(
        self, camera: NamedCamera, online: bool, ts: float, image: np.ndarray | None, open_now: bool
    ) -> tuple[Alert, ...]:
        state = self._state.get(camera.id, _Health())
        alerts: list[Alert] = []
        if not online:
            since = state.offline_since if state.offline_since is not None else ts
            alerted = state.offline_alerted
            if not alerted and ts - since >= OFFLINE_ALERT_SEC:
                alerts.append(Alert(camera.id, "", "camera_offline",
                                    tr("📵 {camera}: kamera {minutes} daqiqadan beri uzilgan", camera=camera.name, minutes=int((ts - since) // 60)), ts))
                alerted = True
            self._state[camera.id] = _Health(since, alerted, state.blind_since, state.blind_alerted)
            return tuple(alerts)
        if state.offline_alerted and state.offline_since is not None:
            minutes = round((ts - state.offline_since) / 60)
            alerts.append(Alert(camera.id, "", "camera_back",
                                tr("✅ {camera}: kamera qayta ulandi ({minutes} daqiqa uzilgan edi)", camera=camera.name, minutes=minutes), ts))

        blind_since, blind_alerted = state.blind_since, state.blind_alerted
        blind = open_now and image is not None and is_blind(image)
        if blind:
            blind_since = blind_since if blind_since is not None else ts
            if not blind_alerted and ts - blind_since >= DARK_ALERT_SEC:
                alerts.append(Alert(camera.id, "", "camera_dark",
                                    tr("🌑 {camera}: kadr qop-qora — kamera yopilgan, burilgan yoki chiroq o'chgan", camera=camera.name), ts))
                blind_alerted = True
        elif image is not None:
            if blind_alerted:
                alerts.append(Alert(camera.id, "", "camera_light", tr("✅ {camera}: kadr yana ko'rinyapti", camera=camera.name), ts))
            blind_since, blind_alerted = None, False
        self._state[camera.id] = _Health(None, False, blind_since, blind_alerted)
        return tuple(alerts)
