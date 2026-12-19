"""Fotodan o'qituvchi yuzini enroll qilish (jonli kamera o'rniga rasm fayllardan).

Har o'qituvchi uchun papka yoki fayllar ro'yxati beriladi. Har rasmdan eng katta
yuz olinadi, 128 o'lchamli embedding hisoblanadi va bazaga yoziladi.
Rasm saqlanmaydi — faqat raqamli iz (mavjud enroll bilan bir xil maxfiylik).

Ishlatish:
    .venv/bin/python tools/enroll_photos.py --name "Aliyev Anvar" --dir data/enroll/aliyev_anvar
    .venv/bin/python tools/enroll_photos.py --name "Aliyev Anvar" --files a.jpg b.jpg c.jpg
"""

from __future__ import annotations

import argparse
import logging
import time
from pathlib import Path

import cv2
import numpy as np

from kamerachi.config import load_config
from kamerachi.enroll import filter_consistent
from kamerachi.env_file import load_env
from kamerachi.faces import OpenCvFaceEngine
from kamerachi.photo_enroll import ENROLL_DETECTION_SCORE, embeddings_from_images

logger = logging.getLogger("enroll_photos")

IMAGE_SUFFIXES = frozenset({".jpg", ".jpeg", ".png", ".bmp", ".webp"})


def _embeddings_from_photos(engine: OpenCvFaceEngine, paths: list[Path], min_face_px: float) -> list[np.ndarray]:
    images = ((path.name, cv2.imread(str(path))) for path in paths)
    collected, results = embeddings_from_images(engine, images, min_face_px)
    for result in results:
        (logger.info if result.ok else logger.warning)("%s %s: %s", "OK" if result.ok else "--", result.label, result.note)
    return collected


def _collect_paths(args: argparse.Namespace) -> list[Path]:
    if args.dir:
        folder = Path(args.dir)
        if not folder.is_dir():
            return []
        return sorted(p for p in folder.iterdir() if p.suffix.lower() in IMAGE_SUFFIXES)
    return [Path(f) for f in args.files]


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(description="Fotodan o'qituvchi yuzini enroll qilish")
    parser.add_argument("--name", required=True, help="Dars jadvalidagi ism bilan bir xil")
    parser.add_argument("--config", type=Path, default=Path("config.yaml"))
    parser.add_argument(
        "--min-samples", type=int, default=3,
        help="Kamida shuncha toza namuna kerak (standart 3; ko'proq = ishonchliroq)",
    )
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--dir", help="Rasmlar papkasi")
    source.add_argument("--files", nargs="+", help="Rasm fayllari ro'yxati")
    args = parser.parse_args(argv)

    name = args.name.strip()
    if not 1 <= len(name) <= 80:
        logger.error("Ism 1–80 belgi bo'lishi kerak")
        return 1

    env = load_env(args.config.parent / ".env")
    config = load_config(args.config, env)
    # Enroll uchun pasaytirilgan chegara (jonli config 0.8 da qoladi).
    enroll_faces = config.faces.model_copy(update={"detection_score": ENROLL_DETECTION_SCORE})
    engine = OpenCvFaceEngine(enroll_faces)

    paths = _collect_paths(args)
    if not paths:
        logger.error("Rasm topilmadi (papka bo'sh yoki fayllar yo'q)")
        return 1
    logger.info("'%s' uchun %d ta rasm topildi", name, len(paths))

    raw = _embeddings_from_photos(engine, paths, config.faces.min_face_px)
    embeddings = filter_consistent(raw)  # xira / boshqa odam namunalarini chiqaradi
    if len(embeddings) < args.min_samples:
        logger.error(
            "Enroll bo'lmadi: sifatli namuna yetarli emas (%d/%d). "
            "Ko'proq toza, to'g'ri qaragan foto qo'shing.",
            len(embeddings), args.min_samples,
        )
        return 1

    from kamerachi.storage import Storage

    with Storage(config.database) as storage:
        storage.add_teacher_faces(name, embeddings, time.time())
    logger.info("'%s' ro'yxatga olindi: %d sifatli namuna (rasm saqlanmadi)", name, len(embeddings))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
