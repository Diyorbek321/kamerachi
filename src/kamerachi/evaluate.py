"""Aniqlikni o'lchash: belgilangan kadrlar to'plamida "o'qituvchi zonada bormi" qanchalik to'g'ri topiladi.

1) `kamerachi eval-capture --room X` — kameradan kadrlar yig'iladi (data/eval/X/), yoniga labels.csv.
2) labels.csv da har kadrga `teacher` ustuniga 1 (zonada o'qituvchi bor) yoki 0 (yo'q) yoziladi.
3) `kamerachi eval --room X` — oddiy tahlil va "aniq zona" tahlili natijasi solishtiriladi.

Har bir sozlama o'zgarishidan keyin shu to'plamda o'lchab, "yaxshilandi" degan gap raqam bilan tasdiqlanadi.
"""

from __future__ import annotations

import csv
import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np

from .config import QualityConfig, RoomConfig
from .detector import PersonDetector
from .frame_analysis import detect_people
from .geometry import anchor_point, point_in_polygon

LABELS = "labels.csv"
HEADER = ("file", "teacher")
_YES = {"1", "ha", "yes", "true", "bor"}
_NO = {"0", "yo'q", "yoq", "no", "false"}


class EvalError(ValueError):
    """To'plam o'qilmadi yoki belgi noto'g'ri."""


@dataclass(frozen=True)
class Score:
    total: int
    correct: int
    missed: int  # o'qituvchi bor edi, topilmadi
    false_alarm: int  # yo'q edi, "bor" deyildi

    @property
    def accuracy(self) -> float | None:
        return None if self.total == 0 else round(100 * self.correct / self.total, 1)


def capture_frames(
    url: str,
    out_dir: Path,
    count: int,
    every_sec: float,
    opener: Callable[[str], Any],
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.time,
) -> list[Path]:
    """Kameradan `count` ta kadr (har `every_sec` soniyada) saqlaydi va labels.csv ga bo'sh belgi qo'shadi."""
    import cv2

    out_dir.mkdir(parents=True, exist_ok=True)
    labels = out_dir / LABELS
    new_file = not labels.is_file()
    written: list[Path] = []
    capture = opener(url)
    try:
        if not capture.isOpened():
            raise EvalError("Kamera ochilmadi")
        with labels.open("a", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            if new_file:
                writer.writerow(HEADER)
            for index in range(count):
                if index:
                    sleep(every_sec)
                ok, image = capture.read()
                if not ok or image is None:
                    raise EvalError(f"Kadr olinmadi ({index + 1}-kadr)")
                name = f"{datetime.fromtimestamp(clock()):%Y%m%d-%H%M%S}-{index:03d}.jpg"
                path = out_dir / name
                cv2.imwrite(str(path), image)
                writer.writerow((name, ""))
                written.append(path)
    finally:
        capture.release()
    return written


def _parse(value: str, row: int) -> bool | None:
    text = value.strip().lower()
    if not text:
        return None
    if text in _YES:
        return True
    if text in _NO:
        return False
    raise EvalError(f"labels.csv {row}-qator: teacher 1 yoki 0 bo'lishi kerak, '{value}' emas")


def load_labels(path: Path) -> list[tuple[Path, bool]]:
    """Belgilangan kadrlar. Bo'sh belgili qatorlar o'tkazib yuboriladi."""
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise EvalError(f"Belgilar fayli topilmadi: {path}") from exc
    result = []
    for row, record in enumerate(csv.DictReader(text.splitlines()), start=2):
        label = _parse(record.get("teacher") or "", row)
        if label is not None:
            result.append((path.parent / str(record.get("file", "")).strip(), label))
    return result


def teacher_seen(room: RoomConfig, image: np.ndarray, detector: PersonDetector, quality: QualityConfig) -> bool:
    height, width = image.shape[:2]
    boxes = detect_people(room, image, detector, quality)
    return any(
        point_in_polygon(anchor_point(box, width, height, room.zone_anchor), room.teacher_zone) for box in boxes
    )


def evaluate(
    samples: Iterable[tuple[np.ndarray, bool]], room: RoomConfig, detector: PersonDetector, quality: QualityConfig
) -> Score:
    total = correct = missed = false_alarm = 0
    for image, truth in samples:
        seen = teacher_seen(room, image, detector, quality)
        total += 1
        correct += seen == truth
        missed += truth and not seen
        false_alarm += seen and not truth
    return Score(total, correct, missed, false_alarm)


def read_images(labelled: Sequence[tuple[Path, bool]]) -> list[tuple[np.ndarray, bool]]:
    import cv2

    samples = []
    for path, truth in labelled:
        image = cv2.imread(str(path))
        if image is None:
            raise EvalError(f"Rasm o'qilmadi: {path}")
        samples.append((image, truth))
    return samples


def format_report(scores: Mapping[str, Score]) -> str:
    lines = [f"{'Usul':<14}{'Aniqlik':>9}{'To`g`ri':>9}{'Topilmadi':>11}{'Yolg`on':>9}"]
    for name, score in scores.items():
        accuracy = "—" if score.accuracy is None else f"{score.accuracy:.0f}%"
        lines.append(
            f"{name:<14}{accuracy:>9}{f'{score.correct}/{score.total}':>9}{score.missed:>11}{score.false_alarm:>9}"
        )
    return "\n".join(lines)
