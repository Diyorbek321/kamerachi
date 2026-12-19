"""Yuz tanish buyruqlari: enroll (ro'yxatdan o'tkazish), teachers (ro'yxat / o'chirish)."""

from __future__ import annotations

import argparse
import logging
import time

from .config import AppConfig

logger = logging.getLogger("kamerachi")

ENROLL_TIMEOUT_SEC = 60.0


def _source_url(config: AppConfig, args: argparse.Namespace) -> str:
    return config.room(args.room).camera_url if args.room else args.camera


def _warn_if_not_in_schedule(config: AppConfig, name: str) -> None:
    from .schedule import ScheduleError, load_schedule

    try:
        teachers = {lesson.teacher.casefold() for lesson in load_schedule(config.schedule_file)}
    except ScheduleError:
        return
    if name.strip().casefold() not in teachers:
        logger.warning(
            "'%s' dars jadvalida yo'q. Hisobotda tanilishi uchun ism jadvaldagi bilan bir xil bo'lsin.", name
        )


def cmd_enroll(config: AppConfig, args: argparse.Namespace) -> int:
    from .camera import _default_opener
    from .enroll import collect_embeddings, enroll_embeddings
    from .faces import OpenCvFaceEngine
    from .storage import Storage

    name = args.name.strip()
    if not 1 <= len(name) <= 80:
        raise ValueError("Ism 1–80 belgi bo'lishi kerak")
    engine = OpenCvFaceEngine(config.faces)
    capture = _default_opener(_source_url(config, args))
    if not capture.isOpened():
        logger.error("Kamera ochilmadi")
        return 1
    logger.info("'%s': kameraga qarang, boshingizni sekin chapga-o'ngga buring (%d namuna)", name, args.samples)
    try:
        raw = collect_embeddings(
            lambda: (lambda ok, img: img if ok else None)(*capture.read()),
            engine, args.samples, ENROLL_TIMEOUT_SEC, min_face_px=config.faces.min_face_px,
        )
    finally:
        capture.release()
    embeddings = enroll_embeddings(raw)
    with Storage(config.database) as storage:
        storage.add_teacher_faces(name, embeddings, time.time())
    logger.info("'%s' ro'yxatga olindi: %d namuna (rasm saqlanmadi, faqat raqamli iz)", name, len(embeddings))
    _warn_if_not_in_schedule(config, name)
    return 0


def cmd_teachers(config: AppConfig, args: argparse.Namespace) -> int:
    from .storage import Storage

    with Storage(config.database) as storage:
        if args.delete:
            removed = storage.delete_teacher(args.delete)
            logger.info("'%s': %d namuna o'chirildi", args.delete, removed)
            return 0 if removed else 1
        teachers = storage.list_teachers()
    if not teachers:
        logger.info("Hali hech kim ro'yxatdan o'tmagan: kamerachi enroll --name \"Ism Familiya\"")
    for name, count in teachers:
        logger.info("%s — %d namuna", name, count)
    return 0


def add_parsers(sub: argparse._SubParsersAction) -> None:
    enroll = sub.add_parser("enroll", help="O'qituvchi yuzini ro'yxatdan o'tkazish")
    enroll.add_argument("--name", required=True, help="Dars jadvalidagi ism bilan bir xil")
    source = enroll.add_mutually_exclusive_group()
    source.add_argument("--camera", default="0", help="Veb-kamera raqami yoki RTSP manzil (standart: 0)")
    source.add_argument("--room", help="config.yaml dagi xona kamerasi")
    enroll.add_argument("--samples", type=int, default=15)
    teachers = sub.add_parser("teachers", help="Ro'yxatdagi o'qituvchilar")
    teachers.add_argument("--delete", metavar="ISM", help="O'qituvchi yuz ma'lumotini o'chirish")


COMMANDS = {"enroll": cmd_enroll, "teachers": cmd_teachers}
