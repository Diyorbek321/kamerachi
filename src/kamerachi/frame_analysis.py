"""Bitta kadr tahlili: odamlar, zona, o'qituvchi yuzi, tik turish / o'tirish.

Natija (`FrameAnalysis`) ikki joyga ketadi: bazaga (`sample`) va jonli ko'rinishga
(to'rtburchaklar, ismlar, skelet).
"""

from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np

from .badge import COLOR_PRESETS, BadgeResult, detect_badge
from .camera import Frame
from .config import BadgeConfig, FacesConfig, QualityConfig, RoomConfig
from .detector import PersonDetector
from .faces import FaceBox, FaceRecognizer, Match, best_match, nearest
from .geometry import Box, anchor_point, point_in_polygon
from .posture import PoseEstimator, classify_posture
from .storage import PresenceSample
from .zone_focus import detect_focused

logger = logging.getLogger("kamerachi.worker")


@dataclass(frozen=True)
class FaceContext:
    engine: FaceRecognizer
    gallery: Mapping[str, np.ndarray]
    config: FacesConfig


@dataclass(frozen=True)
class FaceView:
    box: FaceBox
    name: str | None
    similarity: float | None


@dataclass(frozen=True)
class FrameAnalysis:
    sample: PresenceSample
    boxes: tuple[Box, ...] = ()
    in_zone: tuple[bool, ...] = ()
    faces: tuple[FaceView, ...] = ()
    teacher_box: Box | None = None
    keypoints: np.ndarray | None = None
    badge: BadgeResult | None = None


def recognize_faces(room: RoomConfig, image: np.ndarray, faces: FaceContext) -> tuple[FaceView, ...]:
    """Faqat dars zonasidagi, yetarlicha katta yuzlar tekshiriladi — o'quvchilar yuzi raqamli izga aylanmaydi."""
    if not faces.gallery:
        return ()
    height, width = image.shape[:2]
    detected = faces.engine.detect(image)
    in_zone = [
        face for face in detected
        if point_in_polygon((face.center[0] / width, face.center[1] / height), room.teacher_zone)
    ]
    usable = [face for face in in_zone if face.size >= faces.config.min_face_px]
    largest = sorted(usable, key=lambda face: face.size, reverse=True)[: faces.config.max_faces_per_frame]
    embeddings = [faces.engine.embed(image, face) for face in largest]
    views = tuple(
        _face_view(face, embedding, faces) for face, embedding in zip(largest, embeddings, strict=True)
    )
    if logger.isEnabledFor(logging.DEBUG):
        _log_face_diagnostics(room, detected, in_zone, usable, embeddings, faces)
    return views


def _face_view(face: FaceBox, embedding: np.ndarray, faces: FaceContext) -> FaceView:
    match = best_match(embedding, faces.gallery, faces.config.match_threshold, faces.config.match_margin)
    return FaceView(face, match.name if match else None, match.similarity if match else None)


def identify_teacher(room: RoomConfig, image: np.ndarray, faces: FaceContext) -> Match | None:
    named = [Match(v.name, v.similarity) for v in recognize_faces(room, image, faces) if v.name]
    return max(named, key=lambda match: match.similarity, default=None)


def _log_face_diagnostics(
    room: RoomConfig,
    detected: Sequence[FaceBox],
    in_zone: Sequence[FaceBox],
    usable: Sequence[FaceBox],
    embeddings: Sequence[np.ndarray],
    faces: FaceContext,
) -> None:
    """Nega tanilmadi: yuz yo'q / zonadan tashqarida / kichik / o'xshashlik past."""
    closest = [n for e in embeddings if (n := nearest(e, faces.gallery)) is not None]
    best = max(closest, key=lambda item: item[1], default=None)
    logger.debug(
        "[%s] yuzlar: %d, zonada: %d, kichik: %d (o'lchamlar: %s), eng yaqin: %s",
        room.id, len(detected), len(in_zone), len(in_zone) - len(usable),
        [round(face.size) for face in in_zone] or "—",
        f"{best[0]} {best[1]:.2f} (chegara {faces.config.match_threshold:.2f})" if best else "—",
    )


def _contains(box: Box, point: tuple[float, float]) -> bool:
    return box.x1 <= point[0] <= box.x2 and box.y1 <= point[1] <= box.y2


def choose_teacher_box(
    boxes: Sequence[Box], in_zone: Sequence[bool], faces: Sequence[FaceView]
) -> Box | None:
    """Zonadagi o'qituvchi: yuzi tanilgan odam; tanilmagan bo'lsa — zonadagi eng katta odam."""
    candidates = [box for box, inside in zip(boxes, in_zone, strict=True) if inside]
    if not candidates:
        return None
    named = [face.box.center for face in faces if face.name]
    for box in candidates:
        if any(_contains(box, center) for center in named):
            return box
    return max(candidates, key=lambda b: (b.x2 - b.x1) * (b.y2 - b.y1))


def detect_people(
    room: RoomConfig, image: np.ndarray, detector: PersonDetector, quality: QualityConfig | None = None
) -> tuple[Box, ...]:
    """Odamlar. `zone_focus` yoqilgan bo'lsa — dars zonasi asl o'lchamda qo'shimcha tekshiriladi."""
    if quality is None or not quality.zone_focus:
        return tuple(detector.detect(image))
    return detect_focused(
        detector, image, room.teacher_zone, quality.zone_focus_margin, quality.zone_focus_max_area
    )


def analyze_frame(
    room: RoomConfig,
    frame: Frame,
    detector: PersonDetector,
    faces: FaceContext | None = None,
    pose: PoseEstimator | None = None,
    badge: BadgeConfig | None = None,
    quality: QualityConfig | None = None,
) -> FrameAnalysis:
    image = frame.image
    height, width = image.shape[:2]
    boxes = detect_people(room, image, detector, quality)
    in_zone = tuple(
        point_in_polygon(anchor_point(b, width, height, room.zone_anchor), room.teacher_zone) for b in boxes
    )
    views = recognize_faces(room, image, faces) if faces is not None and any(in_zone) else ()
    named = [v for v in views if v.name]
    best = max(named, key=lambda v: v.similarity or 0.0, default=None)
    teacher_box = choose_teacher_box(boxes, in_zone, views)
    keypoints = pose.estimate(image, teacher_box) if pose is not None and teacher_box is not None else None
    badge_result = (
        detect_badge(image, teacher_box, keypoints, COLOR_PRESETS[badge.color], badge.min_ratio, badge.min_blob_px)
        if badge is not None and badge.enabled and teacher_box is not None
        else None
    )
    sample = PresenceSample(
        room_id=room.id,
        ts=frame.ts,
        persons_total=len(boxes),
        persons_in_zone=sum(in_zone),
        teacher=best.name if best else None,
        similarity=round(best.similarity, 3) if best and best.similarity is not None else None,
        posture=classify_posture(keypoints) if keypoints is not None else None,
        badge=badge_result.present if badge_result is not None else None,
    )
    return FrameAnalysis(sample, tuple(boxes), in_zone, views, teacher_box, keypoints, badge_result)
