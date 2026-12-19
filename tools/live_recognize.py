"""Jonli kameradan kadr olib, worker'ning haqiqiy yuz-tanish mantiqini ishlatadi.

recognize_faces() — mahsulotning o'zi: faqat dars zonasidagi, >=min_face_px yuzlar
baza bilan solishtiriladi. Natija rasmga chizilib saqlanadi.
"""

from __future__ import annotations

import argparse
import logging
import time
from pathlib import Path

import cv2
import numpy as np

from kamerachi.camera import _default_opener
from kamerachi.config import load_config
from kamerachi.env_file import load_env
from kamerachi.faces import OpenCvFaceEngine
from kamerachi.frame_analysis import FaceContext, recognize_faces
from kamerachi.storage import Storage

logger = logging.getLogger("live_recognize")


def _grab_frame(url: str, warmup: int = 20) -> np.ndarray | None:
    """RTSP'dan bir nechta kadr o'qib, oxirgi to'liq kadrni oladi (keyframe muammosi uchun)."""
    capture = _default_opener(url)
    if not capture.isOpened():
        return None
    frame = None
    try:
        for _ in range(warmup):
            ok, img = capture.read()
            if ok and img is not None:
                frame = img
    finally:
        capture.release()
    return frame


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(description="Jonli kamerada yuz tanishni sinash")
    parser.add_argument("--config", type=Path, default=Path("config.yaml"))
    parser.add_argument("--room", default="demo")
    parser.add_argument("--out", type=Path, default=Path("data/snapshots/live_recognize.jpg"))
    args = parser.parse_args(argv)

    config = load_config(args.config, load_env(args.config.parent / ".env"))
    room = config.room(args.room)
    engine = OpenCvFaceEngine(config.faces)
    with Storage(config.database) as storage:
        gallery = storage.face_gallery()
    logger.info("Bazada %d o'qituvchi", len(gallery))

    frame = _grab_frame(room.camera_url)
    if frame is None:
        logger.error("Kadr olinmadi")
        return 1
    height, width = frame.shape[:2]
    logger.info("Kadr: %dx%d", width, height)

    # Diagnostika: zona cheklovisiz BARCHA yuzlar va o'lchamlari
    all_faces = engine.detect(frame)
    logger.info("Kadrda jami yuz: %d, o'lchamlar: %s",
                len(all_faces), sorted(round(f.size) for f in all_faces) or "—")

    views = recognize_faces(room, frame, FaceContext(engine, gallery, config.faces))

    # Chizish: dars zonasi (sariq), tanilgan (yashil+ism), tanilmаган (qizil)
    poly = np.array([[int(x * width), int(y * height)] for x, y in room.teacher_zone], np.int32)
    cv2.polylines(frame, [poly], True, (0, 215, 255), 2)
    for face in all_faces:
        cv2.rectangle(frame, (int(face.x), int(face.y)),
                      (int(face.x + face.w), int(face.y + face.h)), (0, 0, 255), 2)
    named = 0
    for view in views:
        b = view.box
        color = (0, 200, 0) if view.name else (0, 165, 255)
        cv2.rectangle(frame, (int(b.x), int(b.y)), (int(b.x + b.w), int(b.y + b.h)), color, 3)
        if view.name:
            named += 1
            label = f"{view.name} {view.similarity:.2f}"
            cv2.putText(frame, label, (int(b.x), max(0, int(b.y) - 8)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 200, 0), 2)
            logger.info("TANILDI: %s (%.2f)", view.name, view.similarity)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(args.out), frame)
    logger.info("Natija: zonada %d yuz tekshirildi, %d tanildi -> %s", len(views), named, args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
