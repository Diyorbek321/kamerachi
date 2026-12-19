"""Xodimni yuzidan tanish (zona + qoida rejimi).

Yuz faqat `identify: true` zonalar ichida tekshiriladi va faqat zonada odam bo'lsa —
mijozlar yuzi raqamli izga aylantirilmaydi va hech qayerda saqlanmaydi.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

import numpy as np

from ..config import FacesConfig
from ..faces import FaceRecognizer, best_match
from ..geometry import point_in_polygon
from ..storage import Sighting
from .config import ShopCamera


@dataclass(frozen=True)
class StaffFaces:
    engine: FaceRecognizer
    gallery: Mapping[str, np.ndarray]
    config: FacesConfig


def identify_staff(
    camera: ShopCamera, image: np.ndarray, counts: Mapping[str, int], staff: StaffFaces, ts: float
) -> tuple[Sighting, ...]:
    """Har zona uchun ko'pi bilan bitta odam (eng o'xshash) — bir yuz ikki zonada ikki marta sanalmaydi."""
    zones = [z for z in camera.zones if z.identify and counts.get(z.id, 0) > 0]
    if not zones or not staff.gallery:
        return ()
    height, width = image.shape[:2]
    faces = [f for f in staff.engine.detect(image) if f.size >= staff.config.min_face_px]
    faces = sorted(faces, key=lambda f: f.size, reverse=True)[: staff.config.max_faces_per_frame]
    best: dict[str, Sighting] = {}
    for face in faces:
        center = (face.center[0] / width, face.center[1] / height)
        zone = next((z for z in zones if point_in_polygon(center, z.polygon)), None)
        if zone is None:
            continue
        match = best_match(
            staff.engine.embed(image, face), staff.gallery, staff.config.match_threshold, staff.config.match_margin
        )
        if match is None:
            continue
        current = best.get(zone.id)
        if current is None or match.similarity > current.similarity:
            best[zone.id] = Sighting(camera.id, zone.id, ts, match.name, round(match.similarity, 3))
    return tuple(best.values())
