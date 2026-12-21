"""Ogohlantirish xabari (do'kon kuzatuvi, kamera nazorati, "mijoz kutyapti")."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Literal

AlertKind = Literal[
    "post_empty", "post_back", "queue", "after_hours", "camera_offline", "camera_back", "camera_dark", "camera_light",
    "camera_moved", "camera_view_ok", "camera_blurry", "camera_sharp", "customer_waiting",
]


@dataclass(frozen=True)
class Alert:
    camera_id: str
    zone_id: str
    kind: AlertKind
    text: str
    ts: float
    photo: bytes | None = None  # JPEG: kadr + zona (alert_photos yoqilgan bo'lsa)
    # Klip (GIF) yasovchi — og'ir ish, shuning uchun yuborish oqimida chaqiriladi.
    clip: Callable[[], bytes | None] | None = field(default=None, compare=False, repr=False)
