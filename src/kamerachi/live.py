"""Jonli ko'rinish: kameradan kelayotgan kadr + oxirgi tahlil natijasi (ramkalar, ism, holat).

Kadr tez yangilanadi (kamera o'quvchisidan, ~8 fps), tahlil esa har `sample_interval_sec`
da — shuning uchun ramkalar video ustida biroz kechikib siljishi mumkin.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import numpy as np

from .camera import Frame
from .config import RoomConfig
from .frame_analysis import FrameAnalysis
from .posture import POSTURE_LABELS, SKELETON

ZONE = (0, 215, 255)
TEACHER = (0, 200, 0)
IN_ZONE = (0, 160, 0)
OUTSIDE = (255, 140, 0)
UNKNOWN_FACE = (0, 0, 230)
BADGE_ON = (200, 0, 200)
BADGE_OFF = (60, 60, 200)
MIN_KP_SCORE = 0.3


class _Reader:
    def latest(self) -> Frame | None: ...


@dataclass(frozen=True)
class RoomStatus:
    room_id: str
    name: str
    online: bool
    persons: int
    in_zone: int
    teacher: str | None
    similarity: float | None
    posture: str | None
    badge: bool | None
    analyzed_ago_sec: float | None


def _ascii(text: str) -> str:
    """cv2.putText faqat ASCII chizadi."""
    return text.encode("ascii", "replace").decode()


def _label(canvas: np.ndarray, text: str, x: int, y: int, color: tuple[int, int, int], scale: float = 0.55) -> None:
    import cv2

    text = _ascii(text)
    (tw, th), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, scale, 2)
    y = max(th + 4, y)
    cv2.rectangle(canvas, (x, y - th - 6), (x + tw + 6, y), color, -1)
    cv2.putText(canvas, text, (x + 3, y - 4), cv2.FONT_HERSHEY_SIMPLEX, scale, (255, 255, 255), 2)


def _draw_skeleton(canvas: np.ndarray, keypoints: np.ndarray) -> None:
    import cv2

    for a, b in SKELETON:
        if keypoints[a, 2] >= MIN_KP_SCORE and keypoints[b, 2] >= MIN_KP_SCORE:
            pa, pb = tuple(map(int, keypoints[a, :2])), tuple(map(int, keypoints[b, :2]))
            cv2.line(canvas, pa, pb, (0, 255, 255), 2)
    for x, y, score in keypoints:
        if score >= MIN_KP_SCORE:
            cv2.circle(canvas, (int(x), int(y)), 3, (0, 0, 255), -1)


def draw_live(image: np.ndarray, room: RoomConfig, analysis: FrameAnalysis | None, now: datetime) -> np.ndarray:
    """Yangi rasm qaytaradi; asl kadr o'zgarmaydi."""
    import cv2

    canvas = image.copy()
    height, width = canvas.shape[:2]
    zone = np.array([[int(x * width), int(y * height)] for x, y in room.teacher_zone], dtype=np.int32)
    cv2.polylines(canvas, [zone], isClosed=True, color=ZONE, thickness=2)
    if analysis is not None:
        _draw_analysis(canvas, analysis)
    _draw_header(canvas, room, analysis, now)
    return canvas


def _draw_analysis(canvas: np.ndarray, analysis: FrameAnalysis) -> None:
    import cv2

    for box, inside in zip(analysis.boxes, analysis.in_zone, strict=True):
        if box == analysis.teacher_box:
            continue
        cv2.rectangle(canvas, (int(box.x1), int(box.y1)), (int(box.x2), int(box.y2)),
                      IN_ZONE if inside else OUTSIDE, 1)
    if analysis.keypoints is not None:
        _draw_skeleton(canvas, analysis.keypoints)
    teacher = analysis.teacher_box
    if teacher is not None:
        cv2.rectangle(canvas, (int(teacher.x1), int(teacher.y1)), (int(teacher.x2), int(teacher.y2)), TEACHER, 3)
        posture = POSTURE_LABELS.get(analysis.sample.posture or "", "HOLAT: ?")
        _label(canvas, posture, int(teacher.x1), int(teacher.y2) + 22, TEACHER)
    if analysis.badge is not None:
        x1, y1, x2, y2 = analysis.badge.region
        color = BADGE_ON if analysis.badge.present else BADGE_OFF
        cv2.rectangle(canvas, (x1, y1), (x2, y2), color, 1)
        _label(canvas, "BEDJIK: BOR" if analysis.badge.present else "BEDJIK: YO'Q", x1, y2 + 20, color, 0.5)
    for face in analysis.faces:
        color = TEACHER if face.name else UNKNOWN_FACE
        f = face.box
        cv2.rectangle(canvas, (int(f.x), int(f.y)), (int(f.x + f.w), int(f.y + f.h)), color, 2)
        text = f"{face.name} {face.similarity:.2f}" if face.name else "Notanish"
        _label(canvas, text, int(f.x), int(f.y) - 2, color)


def _draw_header(canvas: np.ndarray, room: RoomConfig, analysis: FrameAnalysis | None, now: datetime) -> None:
    import cv2

    width = canvas.shape[1]
    cv2.rectangle(canvas, (0, 0), (width, 26), (30, 30, 30), -1)
    sample = analysis.sample if analysis else None
    teacher = sample.teacher if sample and sample.teacher else "-"
    text = f"{room.name} | {now:%H:%M:%S} | odamlar: {sample.persons_total if sample else '-'}" \
           f" | o'qituvchi: {teacher}"
    cv2.putText(canvas, _ascii(text), (6, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)


class LiveHub:
    """Worker tahlil natijalarini oladi, jonli server esa kadr va holatni so'raydi. Thread-safe."""

    def __init__(
        self,
        rooms: Sequence[RoomConfig],
        jpeg_quality: int = 75,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._rooms = {room.id: room for room in rooms}
        self._quality = jpeg_quality
        self._clock = clock
        self._lock = threading.Lock()
        self._analyses: dict[str, FrameAnalysis] = {}
        self._readers: Mapping[str, Any] = {}

    @property
    def rooms(self) -> tuple[RoomConfig, ...]:
        return tuple(self._rooms.values())

    def attach_readers(self, readers: Mapping[str, Any]) -> None:
        with self._lock:
            self._readers = dict(readers)

    def publish(self, room_id: str, analysis: FrameAnalysis) -> None:
        with self._lock:
            self._analyses[room_id] = analysis

    def _state(self, room_id: str) -> tuple[Frame | None, FrameAnalysis | None]:
        with self._lock:
            reader = self._readers.get(room_id)
            analysis = self._analyses.get(room_id)
        return (reader.latest() if reader is not None else None), analysis

    def frame_jpeg(self, room_id: str) -> bytes | None:
        import cv2

        room = self._rooms.get(room_id)
        frame, analysis = self._state(room_id)
        if room is None or frame is None:
            return None
        canvas = draw_live(frame.image, room, analysis, datetime.fromtimestamp(self._clock()))
        ok, buffer = cv2.imencode(".jpg", canvas, [cv2.IMWRITE_JPEG_QUALITY, self._quality])
        return buffer.tobytes() if ok else None

    def status(self) -> tuple[RoomStatus, ...]:
        now = self._clock()
        result = []
        for room in self._rooms.values():
            frame, analysis = self._state(room.id)
            sample = analysis.sample if analysis else None
            result.append(RoomStatus(
                room_id=room.id,
                name=room.name,
                online=frame is not None and now - frame.ts <= 10,
                persons=sample.persons_total if sample else 0,
                in_zone=sample.persons_in_zone if sample else 0,
                teacher=sample.teacher if sample else None,
                similarity=sample.similarity if sample else None,
                posture=sample.posture if sample else None,
                badge=sample.badge if sample else None,
                analyzed_ago_sec=round(now - sample.ts, 1) if sample else None,
            ))
        return tuple(result)
