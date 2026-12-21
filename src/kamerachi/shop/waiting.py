"""Mijoz kutyapti: post (kassa) bo'sh, unga bog'langan navbatda esa odam bor.

Oddiy "kassa bo'sh" xabari 5+ daqiqa kutadi — do'kon bo'sh bo'lsa kassirning chiqib turishi muammo emas.
Haqiqiy zarar mijoz bo'sh kassa oldida turganda: shuning uchun bu holat ~1 daqiqada xabar beradi.

Holat faqat ketma-ket hisoblanadi: kassir bir lahza qaytsa yoki navbat bo'shasa — hisob boshidan.
Bir xil xabar `alert_cooldown_min` ichida takrorlanmaydi. Sof funksiya: vaqt tashqaridan beriladi.
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass

from ..i18n import tr
from .alert import Alert
from .config import ShopCamera, ShopConfig, ShopZone


@dataclass(frozen=True)
class WaitState:
    since: float | None = None  # post bo'sh + mijoz bor holati qachondan beri
    last_alert: float | None = None


def step_waiting(
    state: WaitState, camera: ShopCamera, zone: ShopZone, post_count: int, waiting: int, ts: float,
    shop: ShopConfig, who: str,
) -> tuple[WaitState, Alert | None]:
    """`waiting` — bog'langan navbat zonalaridagi odamlar soni; `who` — xodim (ism yoki "kassir")."""
    if post_count > 0 or waiting <= 0:
        return dataclasses.replace(state, since=None), None
    since = state.since if state.since is not None else ts
    long_enough = ts - since >= shop.waiting_alert_sec
    cooled = state.last_alert is None or ts - state.last_alert >= shop.alert_cooldown_min * 60
    if not (long_enough and cooled):
        return dataclasses.replace(state, since=since), None
    text = tr("🛎 {label}: {who} yo'q, navbatda {count} kishi kutyapti",
              label=f"{camera.name} · {zone.name}", who=who, count=waiting)
    return WaitState(since, ts), Alert(camera.id, zone.id, "customer_waiting", text, ts)
