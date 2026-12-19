"""Demo kamera kadrlari — OpenCV bilan chizilgan sxematik xona va odamlar.

Real odam surati ishlatilmaydi (rozilik muammosi yo'q). Odam ramkalari oldindan ma'lum,
shuning uchun detektor kerak emas: rasm ustidagi ramka va bosh xiralashtirish aynan shu ramkalar bilan.
"""

from __future__ import annotations

import random
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

import numpy as np

from ..geometry import Box

W, H = 1280, 720
Layout = Literal["kassa", "zal", "eshik"]
Situation = Literal["normal", "empty", "queue", "closed"]
LAYOUTS: tuple[Layout, ...] = ("kassa", "zal", "eshik")

# Zonalar (kadr ulushida) — demo config shu chizmaga mos (setup.py ishlatadi)
POST_ZONE = ((0.10, 0.16), (0.52, 0.16), (0.52, 0.56), (0.10, 0.56))
QUEUE_ZONE = ((0.54, 0.38), (0.98, 0.38), (0.98, 0.98), (0.54, 0.98))
HALL_ZONE = ((0.03, 0.40), (0.97, 0.40), (0.97, 0.98), (0.03, 0.98))
DOOR_ZONE = ((0.30, 0.30), (0.70, 0.30), (0.70, 0.97), (0.30, 0.97))

_SHIRTS = ((180, 90, 40), (60, 140, 200), (90, 160, 90), (150, 80, 150), (70, 70, 190), (40, 150, 190), (120, 120, 120))
_SKIN = ((140, 170, 210), (110, 145, 190), (90, 120, 160))


@dataclass(frozen=True)
class Person:
    x: float  # oyoq markazi (ulush)
    y: float  # oyoq (ulush) — kattalik shunga qarab (uzoqdagi odam kichikroq)
    shirt: tuple[int, int, int]
    skin: tuple[int, int, int]
    hidden_below: float | None = None  # prilavka ortida — shu chiziqdan pasti ko'rinmaydi

    @property
    def height(self) -> float:
        return H * (0.20 + 0.38 * self.y)

    def box(self) -> Box:
        h = self.height
        bottom = self.y * H if self.hidden_below is None else min(self.y * H, self.hidden_below * H)
        return Box(self.x * W - 0.2 * h, self.y * H - h, self.x * W + 0.2 * h, bottom, 0.9)


def _person(rnd: random.Random, x: float, y: float, hidden_below: float | None = None) -> Person:
    return Person(x, y, rnd.choice(_SHIRTS), rnd.choice(_SKIN), hidden_below)


def people(layout: Layout, situation: Situation, t: float = 0.0) -> tuple[Person, ...]:
    """Holatga mos odamlar. `t` (0..1) — klip uchun harakat."""
    rnd = random.Random(f"{layout}-{situation}")
    if situation == "closed":
        return (_person(rnd, 0.62 + 0.25 * t, 0.62 + 0.05 * t),) if layout != "eshik" else (_person(rnd, 0.5, 0.55 + 0.3 * t),)
    if layout == "kassa":
        crew = [] if situation == "empty" else [_person(rnd, 0.31, 0.62, hidden_below=0.47)]
        count = {"normal": 2, "empty": 3, "queue": 6}[situation]
        line = [_person(rnd, 0.60 + 0.065 * i, 0.52 + 0.075 * i) for i in range(count)]
        return (*crew, *line)
    if layout == "zal":
        spots = [(0.12, 0.62), (0.26, 0.58), (0.45, 0.66), (0.60, 0.60), (0.78, 0.70), (0.88, 0.58), (0.35, 0.85), (0.70, 0.92)]
        return tuple(_person(rnd, x, y) for x, y in spots)
    return (_person(rnd, 0.46, 0.50 + 0.35 * t), _person(rnd, 0.58, 0.86 - 0.3 * t))


def boxes(layout: Layout, situation: Situation, t: float = 0.0) -> tuple[Box, ...]:
    return tuple(p.box() for p in people(layout, situation, t))


def _room(canvas: np.ndarray, layout: Layout) -> None:
    import cv2

    wall = int(H * 0.38)
    canvas[:wall] = (205, 214, 222)
    for row in range(wall, H):  # pol — uzoqdan yaqinga ochroq
        shade = 150 + int(60 * (row - wall) / (H - wall))
        canvas[row] = (shade - 25, shade - 10, shade)
    cv2.line(canvas, (0, wall), (W, wall), (120, 130, 140), 3)
    rnd = random.Random(layout)
    if layout in ("kassa", "zal"):
        for shelf in range(3):  # orqa devordagi javonlar va mahsulotlar
            y = 40 + shelf * 85
            x0 = 640 if layout == "kassa" else 60
            cv2.rectangle(canvas, (x0, y + 60), (x0 + 560, y + 70), (90, 110, 130), -1)
            x = x0 + 8
            while x < x0 + 545:
                w = rnd.randint(18, 40)
                color = tuple(int(c) for c in rnd.choice(((60, 80, 200), (60, 170, 220), (200, 140, 60), (90, 170, 90), (180, 180, 180))))
                cv2.rectangle(canvas, (x, y + 60 - rnd.randint(30, 55)), (x + w, y + 60), color, -1)
                x += w + 6
    if layout == "kassa":
        cv2.rectangle(canvas, (int(W * 0.08), int(H * 0.47)), (int(W * 0.55), int(H * 0.66)), (60, 95, 140), -1)
        cv2.rectangle(canvas, (int(W * 0.08), int(H * 0.44)), (int(W * 0.55), int(H * 0.48)), (100, 140, 185), -1)
        cv2.rectangle(canvas, (int(W * 0.36), int(H * 0.36)), (int(W * 0.44), int(H * 0.44)), (50, 50, 50), -1)  # kassa apparati
    elif layout == "zal":
        for x, y in ((0.20, 0.70), (0.52, 0.76), (0.82, 0.80)):
            cv2.ellipse(canvas, (int(W * x), int(H * y)), (110, 38), 0, 0, 360, (80, 110, 150), -1)
    else:
        cv2.rectangle(canvas, (int(W * 0.36), int(H * 0.06)), (int(W * 0.64), int(H * 0.38)), (170, 200, 215), -1)  # eshik oynasi
        cv2.rectangle(canvas, (int(W * 0.36), int(H * 0.06)), (int(W * 0.64), int(H * 0.38)), (90, 90, 90), 8)
        cv2.rectangle(canvas, (int(W * 0.33), int(H * 0.80)), (int(W * 0.67), int(H * 0.86)), (90, 120, 90), -1)  # gilam


def _draw_person(canvas: np.ndarray, person: Person) -> None:
    import cv2

    h = person.height
    cx, feet = int(person.x * W), int(person.y * H)
    head_r = int(h * 0.09)
    top = int(feet - h)
    body_top, body_bottom = top + 2 * head_r, int(feet - h * 0.42)
    half = int(h * 0.16)
    cv2.rectangle(canvas, (cx - int(half * 0.8), body_bottom), (cx - 4, feet), (60, 55, 50), -1)  # oyoqlar
    cv2.rectangle(canvas, (cx + 4, body_bottom), (cx + int(half * 0.8), feet), (60, 55, 50), -1)
    cv2.ellipse(canvas, (cx, (body_top + body_bottom) // 2), (half, (body_bottom - body_top) // 2 + 6), 0, 0, 360, person.shirt, -1)
    cv2.circle(canvas, (cx, top + head_r), head_r, person.skin, -1)
    cv2.circle(canvas, (cx, top + head_r - head_r // 3), head_r, (40, 40, 50), -1, lineType=cv2.LINE_AA)  # soch
    cv2.circle(canvas, (cx, top + head_r + head_r // 4), int(head_r * 0.8), person.skin, -1, lineType=cv2.LINE_AA)


def render(layout: Layout, situation: Situation = "normal", t: float = 0.0) -> np.ndarray:
    import cv2

    canvas = np.zeros((H, W, 3), np.uint8)
    _room(canvas, layout)
    crowd = sorted(people(layout, situation, t), key=lambda p: p.y)  # uzoqdagisi birinchi
    for person in crowd:
        _draw_person(canvas, person)
    if layout == "kassa":  # prilavka old qismi kassirning pastini yopadi
        cv2.rectangle(canvas, (int(W * 0.08), int(H * 0.47)), (int(W * 0.55), int(H * 0.66)), (60, 95, 140), -1)
        cv2.rectangle(canvas, (int(W * 0.08), int(H * 0.44)), (int(W * 0.55), int(H * 0.48)), (100, 140, 185), -1)
        for person in crowd:
            if person.y > 0.66:
                _draw_person(canvas, person)
    if situation == "closed":  # tungi IR rejim: kulrang va qorong'i
        gray = cv2.cvtColor(canvas, cv2.COLOR_BGR2GRAY)
        canvas = cv2.cvtColor((gray * 0.45).astype(np.uint8), cv2.COLOR_GRAY2BGR)
    cv2.putText(canvas, "DEMO", (W - 150, 50), cv2.FONT_HERSHEY_SIMPLEX, 1.3, (0, 0, 0), 6, cv2.LINE_AA)
    cv2.putText(canvas, "DEMO", (W - 150, 50), cv2.FONT_HERSHEY_SIMPLEX, 1.3, (255, 255, 255), 2, cv2.LINE_AA)
    return canvas


def layout_of(url: str) -> Layout | None:
    if not url.startswith("demo://"):
        return None
    name = url.removeprefix("demo://")
    return name if name in LAYOUTS else None  # type: ignore[return-value]


class DemoCapture:
    """cv2.VideoCapture o'rnida: `demo://kassa` — sun'iy kadr (panel surati va zona chizish uchun)."""

    def __init__(self, layout: Layout) -> None:
        self._layout = layout

    def isOpened(self) -> bool:  # noqa: N802 — OpenCV interfeysi
        return True

    def read(self) -> tuple[bool, np.ndarray]:
        return True, render(self._layout)

    def release(self) -> None:
        return None


class DemoDetector:
    """Klip xiralashtirish uchun: kadr → oldindan ma'lum ramkalar."""

    def __init__(self, known: dict[int, Sequence[Box]]) -> None:
        self._known = known

    def detect(self, image: np.ndarray, score_threshold: float | None = None) -> tuple[Box, ...]:  # noqa: ARG002
        return tuple(self._known.get(id(image), ()))
