"""Real vaqtdagi ogohlantirishlar: kassa bo'sh qoldi / xodim qaytdi / navbat uzayib ketdi.

Holat har bir (kamera, zona) uchun alohida saqlanadi. Ogohlantirish faqat do'kon
ochiq paytda beriladi. Kamera uzoq uzilib qolsa, hisob boshidan boshlanadi — aks
holda "20 daqiqa bo'sh" degan noto'g'ri xabar chiqar edi.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from ..i18n import tr
from .alert import Alert, AlertKind
from .config import ShopCamera, ShopConfig, ShopZone, served_queues
from .sectors import sector
from .waiting import WaitState, step_waiting

__all__ = ["Alert", "AlertKind", "ShopWatcher", "is_open"]

STALE_GAP_SEC = 120.0  # kadrlar orasida shundan ko'p vaqt o'tsa — kamera uzilgan deb hisoblanadi
BACK_CONFIRM_SEC = 30.0  # xodim shuncha vaqt ko'rinsa "qaytdi" (bir lahzalik soxta aniqlash emas)

@dataclass(frozen=True)
class _PostState:
    empty_since: float | None = None
    alerted_since: float | None = None  # ogohlantirish berilgan bo'shliq qachon boshlangan
    present_since: float | None = None  # ogohlantirishdan keyin odam qachondan beri ko'rinmoqda


@dataclass(frozen=True)
class _QueueState:
    crowded_since: float | None = None
    last_alert: float | None = None


_State = _PostState | _QueueState


def is_open(moment: datetime, shop: ShopConfig) -> bool:
    if moment.isoweekday() in shop.closed_weekdays:
        return False
    return shop.open_at <= moment.time() < shop.close_at


def _label(camera: ShopCamera, zone: ShopZone) -> str:
    return f"{camera.name} · {zone.name}"


def _step_post(
    state: _PostState, camera: ShopCamera, zone: ShopZone, count: int, ts: float, worker: str = "xodim",
    who: str | None = None,
) -> tuple[_PostState, Alert | None]:
    """`who` — shu zonada oxirgi tanilgan xodim (yuz tanish yoqilgan bo'lsa): xabarda ism chiqadi."""
    if count > 0:
        if state.alerted_since is None:
            return _PostState(), None
        present_since = state.present_since if state.present_since is not None else ts
        if ts - present_since < BACK_CONFIRM_SEC:
            return dataclasses.replace(state, present_since=present_since), None
        minutes = round((present_since - state.alerted_since) / 60)
        text = tr("✅ {label}: {who} joyiga qaytdi ({minutes} daqiqa bo'sh turdi)",
                  label=_label(camera, zone), who=who or tr(worker), minutes=minutes)
        return _PostState(), Alert(camera.id, zone.id, "post_back", text, ts)

    if state.alerted_since is not None:
        return dataclasses.replace(state, present_since=None), None
    empty_since = state.empty_since if state.empty_since is not None else ts
    limit_sec = (zone.max_empty_min or 0) * 60
    if ts - empty_since < limit_sec:
        return dataclasses.replace(state, empty_since=empty_since), None
    minutes = int((ts - empty_since) // 60)
    text = (
        tr("⚠️ {label}: {who} {minutes} daqiqadan beri joyida yo'q", label=_label(camera, zone), who=who, minutes=minutes)
        if who else tr("⚠️ {label}: {minutes} daqiqadan beri hech kim yo'q", label=_label(camera, zone), minutes=minutes)
    )
    return _PostState(empty_since, empty_since), Alert(camera.id, zone.id, "post_empty", text, ts)


def _step_queue(
    state: _QueueState, camera: ShopCamera, zone: ShopZone, count: int, ts: float, shop: ShopConfig
) -> tuple[_QueueState, Alert | None]:
    if count < (zone.max_people or 0):
        return dataclasses.replace(state, crowded_since=None), None
    crowded_since = state.crowded_since if state.crowded_since is not None else ts
    long_enough = ts - crowded_since >= shop.queue_alert_after_min * 60
    cooled = state.last_alert is None or ts - state.last_alert >= shop.alert_cooldown_min * 60
    if not (long_enough and cooled):
        return dataclasses.replace(state, crowded_since=crowded_since), None
    minutes = int((ts - crowded_since) // 60)
    text = tr("🧾 {label}: navbatda {count} kishi, {minutes} daqiqadan beri", label=_label(camera, zone), count=count, minutes=minutes)
    return _QueueState(crowded_since, ts), Alert(camera.id, zone.id, "queue", text, ts)


def _after_gap(state: _State) -> _State | None:
    """Kamera uzilgandan keyin: ochiq ogohlantirish saqlanadi, sanoqlar boshidan."""
    if isinstance(state, _PostState) and state.alerted_since is not None:
        return dataclasses.replace(state, present_since=None)
    if isinstance(state, _QueueState):
        return dataclasses.replace(state, crowded_since=None)
    return None


class ShopWatcher:
    def __init__(self, shop: ShopConfig, tz: ZoneInfo) -> None:
        self._shop = shop
        self._tz = tz
        self._zones = {(cam.id, zone.id): (cam, zone) for cam in shop.cameras for zone in cam.zones}
        self._states: dict[tuple[str, str], _State] = {}
        self._last_ts: dict[str, float] = {}
        self._last_name: dict[tuple[str, str], str] = {}
        self._waiting: dict[tuple[str, str], WaitState] = {}

    def observe(
        self, camera_id: str, counts: Mapping[str, int], ts: float, seen: Mapping[str, str] | None = None
    ) -> tuple[Alert, ...]:
        """Bitta kadr sanog'ini qabul qiladi; qaytaradi: yuborilishi kerak bo'lgan xabarlar.

        `seen` — shu kadrda zonada yuzidan tanilgan xodim (zona id → ism).
        """
        for zone_id, name in (seen or {}).items():
            self._last_name[(camera_id, zone_id)] = name
        previous = self._last_ts.get(camera_id)
        gap = previous is not None and ts - previous > STALE_GAP_SEC
        self._last_ts[camera_id] = ts
        open_now = is_open(datetime.fromtimestamp(ts, self._tz), self._shop)

        alerts: list[Alert] = []
        for zone_id, count in counts.items():
            key = (camera_id, zone_id)
            entry = self._zones.get(key)
            if entry is None or entry[1].kind in ("traffic", "door"):
                continue
            if not open_now:
                self._states.pop(key, None)
                continue
            camera, zone = entry
            state = self._states.get(key)
            if gap and state is not None:
                state = _after_gap(state)
            if zone.kind == "post":
                new_state, alert = _step_post(
                    state if isinstance(state, _PostState) else _PostState(), camera, zone, count, ts,
                    sector(self._shop.sector).worker, self._last_name.get(key),
                )
            else:
                new_state, alert = _step_queue(
                    state if isinstance(state, _QueueState) else _QueueState(), camera, zone, count, ts, self._shop
                )
            self._states[key] = new_state
            if alert is not None:
                alerts.append(alert)
        alerts.extend(self._observe_waiting(camera_id, counts, ts, open_now, gap))
        return tuple(alerts)

    def _observe_waiting(
        self, camera_id: str, counts: Mapping[str, int], ts: float, open_now: bool, gap: bool
    ) -> list[Alert]:
        """Post bo'sh, uning navbatida esa mijoz — `waiting.py`."""
        alerts: list[Alert] = []
        for (cam_id, zone_id), (camera, zone) in self._zones.items():
            queues = served_queues(camera, zone) if cam_id == camera_id else ()
            if not queues or zone_id not in counts:
                continue
            key = (cam_id, zone_id)
            # Uzilish yoki yopiq vaqt — hisob boshidan, lekin sovish muddati saqlanadi (xabar takrorlanmasin).
            state = self._waiting.get(key, WaitState())
            if gap or not (open_now and self._shop.waiting_alert):
                state = WaitState(last_alert=state.last_alert)
            if not (open_now and self._shop.waiting_alert):
                self._waiting[key] = state
                continue
            waiting = sum(counts.get(q, 0) for q in queues)
            who = self._last_name.get(key) or tr(sector(self._shop.sector).worker)
            state, alert = step_waiting(state, camera, zone, counts[zone_id], waiting, ts, self._shop, who)
            self._waiting[key] = state
            if alert is not None:
                alerts.append(alert)
        return alerts
