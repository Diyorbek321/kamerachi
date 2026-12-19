"""Kirish eshigi: necha kishi kirdi / chiqdi (anonim — yuz ishlatilmaydi, faqat ramka holati).

Oddiy kuzatgich: ketma-ket kadrlardagi odamlar oyoq nuqtasi bo'yicha eng yaqiniga bog'lanadi.
Odam zona markaz chizig'ining (`inward` o'qi bo'yicha) bir tomonidan ikkinchi tomoniga to'liq
o'tsa — kirdi yoki chiqdi. Gisterezis: chiziq atrofida ±HYSTERESIS oraliq bor, odam undan
chiqmaguncha tomoni o'zgarmaydi — eshik oldida tebranish ("kirdi-chiqdi-kirdi") sanalmaydi.

Aniqlik: guruh bo'lib zich kirganda yoki kamera eshikka juda past qaraganda kam sanaydi.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Literal

from ..geometry import Box, anchor_point, point_in_polygon
from .config import ShopCamera, ShopZone

Direction = Literal["in", "out"]
MAX_STEP = 0.6  # bir kadrda ramka balandligining shuncha qismidan ko'p siljimaydi
TRACK_TTL_SEC = 1.5
HYSTERESIS = 0.15  # zona uzunligining (o'q bo'yicha) shuncha qismi — chiziqning har ikki tomonida
_AXIS = {"down": (1, 1), "up": (1, -1), "right": (0, 1), "left": (0, -1)}  # (o'q indeksi, ishora)


@dataclass(frozen=True)
class DoorEvent:
    camera_id: str
    zone_id: str
    ts: float
    direction: Direction


@dataclass
class _Track:
    point: tuple[float, float]
    size: float  # ramka balandligi (normallashtirilgan) — siljish chegarasi uchun
    seen: float
    sides: dict[str, int] = field(default_factory=dict)  # zona → -1 (tashqari) / +1 (ichkari)


def side(zone: ShopZone, point: tuple[float, float]) -> int:
    """-1 — tashqari tomon, +1 — ichkari tomon, 0 — chiziq atrofidagi oraliq (noaniq)."""
    axis, sign = _AXIS[zone.inward]
    values = [p[axis] for p in zone.polygon]
    low, high = min(values), max(values)
    offset = (point[axis] - (low + high) / 2) * sign
    margin = (high - low) * HYSTERESIS
    return 1 if offset > margin else -1 if offset < -margin else 0


def step(zone: ShopZone, previous_side: int | None, before: tuple[float, float],
         after: tuple[float, float]) -> tuple[int | None, Direction | None]:
    """Kuzatuvning yangi tomoni va (agar to'liq o'tgan bo'lsa) yo'nalish."""
    current = side(zone, after)
    if current == 0:
        return previous_side, None
    if previous_side is None or previous_side == current:
        return current, None
    inside = any(point_in_polygon(p, zone.polygon) for p in (before, after))
    return current, ("in" if current > 0 else "out") if inside else None


class DoorCounter:
    """Bitta kamera uchun. `update` har kadrda chaqiriladi."""

    def __init__(self, camera: ShopCamera) -> None:
        self._camera = camera
        self._zones = [z for z in camera.zones if z.kind == "door"]
        self._tracks: list[_Track] = []

    def update(self, boxes: Sequence[Box], width: int, height: int, ts: float) -> tuple[DoorEvent, ...]:
        if not self._zones:
            return ()
        self._tracks = [t for t in self._tracks if ts - t.seen <= TRACK_TTL_SEC]
        anchor = self._zones[0].anchor
        points = [(anchor_point(b, width, height, anchor), (b.y2 - b.y1) / height) for b in boxes]
        events: list[DoorEvent] = []
        free = list(range(len(self._tracks)))
        matched: list[_Track] = []
        # Eng yaqin juftlar birinchi (ochko'z moslash) — odamlar kam, bu yetarli
        pairs = sorted(
            ((abs(p[0] - t.point[0]) + abs(p[1] - t.point[1]), i, j)
             for j, (p, _) in enumerate(points) for i, t in enumerate(self._tracks)),
        )
        used_points: set[int] = set()
        for distance, i, j in pairs:
            if i not in free or j in used_points:
                continue
            track = self._tracks[i]
            if distance > MAX_STEP * max(track.size, points[j][1]) * 2:
                continue
            free.remove(i)
            used_points.add(j)
            point, size = points[j]
            for zone in self._zones:
                new_side, direction = step(zone, track.sides.get(zone.id), track.point, point)
                if new_side is not None:
                    track.sides[zone.id] = new_side
                if direction is not None:
                    events.append(DoorEvent(self._camera.id, zone.id, ts, direction))
            track.point, track.size, track.seen = point, size, ts
            matched.append(track)
        new = [
            _Track(p, s, ts, {z.id: sd for z in self._zones if (sd := side(z, p)) != 0})
            for j, (p, s) in enumerate(points) if j not in used_points
        ]
        self._tracks = [*matched, *[self._tracks[i] for i in free], *new]
        return tuple(events)
