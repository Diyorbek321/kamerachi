"""O'qituvchilar (fotodan yuz qo'shish, o'chirish) va dars jadvali."""

from __future__ import annotations

import base64
import binascii
import csv
import io
import logging
import time
from typing import Any

from fastapi import FastAPI
from pydantic import BaseModel, Field

from ..schedule import REQUIRED_COLUMNS, ScheduleError, parse_schedule
from .context import PanelContext, envelope, fail

logger = logging.getLogger("kamerachi.panel")

MAX_PHOTOS = 10
MAX_PHOTO_BYTES = 4_000_000


class Photo(BaseModel):
    name: str = Field(default="foto", max_length=120)
    data: str = Field(max_length=MAX_PHOTO_BYTES * 4 // 3 + 64)  # base64 yoki data: URL


class EnrollIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    photos: list[Photo] = Field(min_length=1, max_length=MAX_PHOTOS)


class LessonRow(BaseModel):
    room_id: str = Field(max_length=32)
    weekday: str = Field(max_length=12)
    start: str = Field(max_length=5)
    end: str = Field(max_length=5)
    teacher: str = Field(max_length=80)
    group: str = Field(default="", max_length=64)


class ScheduleIn(BaseModel):
    rows: list[LessonRow] = Field(max_length=2000)


def _decode(data: str) -> bytes:
    payload = data.split(",", 1)[1] if data.startswith("data:") else data
    try:
        raw = base64.b64decode(payload, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise fail(422, "Rasm noto'g'ri yuborildi") from exc
    if len(raw) > MAX_PHOTO_BYTES:
        raise fail(413, "Rasm juda katta (4 MB gacha)")
    return raw


def rows_to_csv(rows: list[LessonRow]) -> str:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(REQUIRED_COLUMNS)
    for row in rows:
        values = [row.room_id, row.weekday, row.start, row.end, row.teacher, row.group]
        if any(v.strip() for v in values):
            writer.writerow([v.strip() for v in values])
    return out.getvalue()


def _default_engine(config: Any) -> Any:
    from ..faces import OpenCvFaceEngine
    from ..photo_enroll import ENROLL_DETECTION_SCORE

    return OpenCvFaceEngine(config.faces.model_copy(update={"detection_score": ENROLL_DETECTION_SCORE}))


def mount_people(app: FastAPI, ctx: PanelContext) -> None:
    from ..storage import Storage

    @app.get("/api/teachers")
    def teachers() -> dict[str, Any]:
        with Storage(ctx.database()) as storage:
            rows = storage.list_teachers()
        return envelope([{"name": name, "samples": count} for name, count in rows])

    @app.delete("/api/teachers/{name}")
    def delete_teacher(name: str) -> dict[str, Any]:
        with Storage(ctx.database()) as storage:
            removed = storage.delete_teacher(name)
        if not removed:
            raise fail(404, "O'qituvchi topilmadi")
        return envelope({"deleted": name, "samples": removed})

    @app.post("/api/teachers")
    def enroll(body: EnrollIn) -> dict[str, Any]:
        from ..faces import FaceError
        from ..photo_enroll import consistent_or_none, decode_image, embeddings_from_images

        name = body.name.strip()
        if not name:
            raise fail(422, "Ismni kiriting")
        config = ctx.config()
        images = [(photo.name, decode_image(_decode(photo.data))) for photo in body.photos]
        try:
            engine = (ctx.face_engine or _default_engine)(config)
        except FaceError as exc:
            raise fail(409, f"Yuz modeli yuklanmadi: {exc}") from exc
        embeddings, results = embeddings_from_images(engine, images, config.faces.min_face_px)
        report = [{"photo": r.label, "ok": r.ok, "note": r.note} for r in results]
        consistent = consistent_or_none(embeddings)
        if consistent is None:
            return envelope({"enrolled": False, "photos": report,
                             "message": "Sifatli yuz yetarli emas — kamida 3 ta toza, to'g'ri qaragan foto kerak"})
        with Storage(config.database) as storage:
            storage.add_teacher_faces(name, consistent, time.time())
        logger.info("Panel: '%s' ro'yxatga olindi (%d namuna)", name, len(consistent))
        return envelope({"enrolled": True, "samples": len(consistent), "photos": report})

    @app.get("/api/schedule")
    def schedule() -> dict[str, Any]:
        config = ctx.config()
        path = config.schedule_file
        rows: list[dict[str, str]] = []
        if path.is_file():
            reader = csv.DictReader(io.StringIO(path.read_text(encoding="utf-8-sig")))
            rows = [{col: (row.get(col) or "").strip() for col in REQUIRED_COLUMNS} for row in reader]
        with Storage(config.database) as storage:
            known = [name for name, _ in storage.list_teachers()]
        rooms = [{"id": r.id, "name": r.name} for r in config.rooms if r.id != "panel-placeholder"]
        return envelope({"rows": rows, "teachers": known, "rooms": rooms})

    @app.put("/api/schedule")
    def save_schedule(body: ScheduleIn) -> dict[str, Any]:
        config = ctx.config()
        text = rows_to_csv(body.rows)
        rooms = [r.id for r in config.rooms if r.id != "panel-placeholder"]
        try:
            lessons = parse_schedule(text, rooms)
        except ScheduleError as exc:
            raise fail(422, str(exc)) from exc
        path = config.schedule_file
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.is_file():
            path.with_name(path.name + ".bak").write_bytes(path.read_bytes())
        path.write_text(text, encoding="utf-8")
        return envelope({"lessons": len(lessons)})
