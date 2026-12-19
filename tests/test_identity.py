"""2-bosqich: o'qituvchini yuzidan tanish — tahlil va worker qismi."""

from datetime import date, time
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pytest

from kamerachi.analyzer import (
    analyze_lesson,
    lesson_window,
    other_teacher,
    recognized_minutes,
    require_identity,
)
from kamerachi.camera import Frame
from kamerachi.config import AnalysisConfig, AppConfig, FacesConfig
from kamerachi.faces import FaceBox, FaceError, OpenCvFaceEngine, best_match, normalize
from kamerachi.geometry import Box
from kamerachi.report import format_lesson
from kamerachi.schedule import Lesson
from kamerachi.storage import PresenceSample, Storage
from kamerachi.worker import FaceContext, analyze_frame, identify_teacher

TZ = ZoneInfo("Asia/Tashkent")
DAY = date(2026, 11, 9)
LESSON = Lesson("room-101", 1, time(14, 0), time(14, 30), "Aliyev Anvar", "IELTS-3")
CFG = AnalysisConfig()
START = lesson_window(LESSON, DAY, TZ)[0]


def unit(*values: float) -> np.ndarray:
    vector = np.zeros(128, dtype=np.float32)
    vector[: len(values)] = values
    return normalize(vector)


def samples(zone_minutes: set[int], teacher_minutes: dict[int, str], total: int = 30) -> list[PresenceSample]:
    return [
        PresenceSample(
            "room-101", START + m * 60 + s, 20, int(m in zone_minutes),
            teacher=teacher_minutes.get(m) if s == 5 else None,
        )
        for m in range(total)
        for s in (5, 25, 45)
    ]


# --- best_match ---------------------------------------------------------------

GALLERY = {"Aliyev Anvar": np.stack([unit(1, 0), unit(1, 0.1)]), "Karimova": np.stack([unit(0, 1)])}


def test_best_match_picks_closest() -> None:
    match = best_match(unit(1, 0.05), GALLERY, threshold=0.4, margin=0.05)
    assert match is not None and match.name == "Aliyev Anvar"
    assert match.similarity == pytest.approx(1.0, abs=0.01)


def test_best_match_rejects_unknown_face() -> None:
    assert best_match(unit(0, 0, 1), GALLERY, threshold=0.4, margin=0.05) is None


def test_best_match_rejects_ambiguous() -> None:
    """Ikki o'qituvchiga deyarli bir xil o'xshash — ishonchsiz, tanilmaydi."""
    # Aliyev bilan ~0.743, Karimova bilan ~0.740 — farq 0.05 dan kichik
    assert best_match(unit(1, 1.1), GALLERY, threshold=0.4, margin=0.05) is None


def test_best_match_empty_gallery() -> None:
    assert best_match(unit(1), {}, 0.4, 0.05) is None


def test_normalize_zero_vector() -> None:
    assert not normalize(np.zeros(4)).any()


def test_face_engine_missing_model(tmp_path: Path) -> None:
    with pytest.raises(FaceError, match="download-model"):
        OpenCvFaceEngine(FacesConfig(detector_model=tmp_path / "x.onnx"))


# --- tahlil -------------------------------------------------------------------

def test_recognized_minutes_case_insensitive() -> None:
    data = samples(set(), {3: "aliyev anvar ", 7: "Karimova"})
    assert recognized_minutes(data, START, 30, "Aliyev Anvar") == frozenset({3})


def test_require_identity_window() -> None:
    zone = (True, True, True, None, True, False)
    assert require_identity(zone, frozenset({0}), window=2) == (True, True, True, None, False, False)


def test_student_at_board_is_not_teacher() -> None:
    """Zonada doim kimdir bor, lekin o'qituvchi yuzi hech tanilmadi."""
    report = analyze_lesson(LESSON, DAY, TZ, samples(set(range(30)), {}), [], CFG, identity_window=5)
    assert report.late_min is None
    assert report.zone_minutes == 30
    assert report.identified_minutes == 0
    assert "O'qituvchi yuzi tanilmadi — zonada boshqa odam bo'lgan" in report.alerts


def test_teacher_recognized_occasionally_counts_whole_lesson() -> None:
    """Yuz har 8 daqiqada bir ko'rinadi (doskaga o'girilgan) — butun dars hisobga o'tadi."""
    seen = {m: "Aliyev Anvar" for m in (2, 10, 18, 26)}
    report = analyze_lesson(LESSON, DAY, TZ, samples(set(range(30)), seen), [], CFG, identity_window=5)
    assert report.late_min == 0
    assert report.presence_pct == 100.0
    assert report.identified_minutes == 4


def test_identity_reveals_real_lateness() -> None:
    """0–11 daqiqa doskada o'quvchi, o'qituvchi 12-daqiqada keldi."""
    seen = {12: "Aliyev Anvar", 20: "Aliyev Anvar", 28: "Aliyev Anvar"}
    report = analyze_lesson(LESSON, DAY, TZ, samples(set(range(30)), seen), [], CFG, identity_window=5)
    assert report.late_min == 7  # 7-daqiqadan boshlab oyna ichida (12 - 5)
    assert "7 daqiqa kechikdi" in report.alerts


def test_substitute_teacher_detected() -> None:
    seen = {m: "Karimova" for m in range(0, 30, 3)}
    report = analyze_lesson(LESSON, DAY, TZ, samples(set(range(30)), seen), [], CFG, identity_window=5)
    assert report.other_teacher == "Karimova"
    assert "Darsda boshqa o'qituvchi tanildi: Karimova" in report.alerts


def test_other_teacher_needs_several_samples() -> None:
    assert other_teacher(samples(set(), {1: "Karimova"}), "Aliyev Anvar") is None


def test_without_identity_window_behaves_like_phase1() -> None:
    report = analyze_lesson(LESSON, DAY, TZ, samples(set(range(30)), {}), [], CFG)
    assert report.late_min == 0
    assert report.identified_minutes is None


def test_report_shows_identified_line() -> None:
    seen = {m: "Aliyev Anvar" for m in (2, 10)}
    report = analyze_lesson(LESSON, DAY, TZ, samples(set(range(15)), seen), [], CFG, identity_window=5)
    assert "🪪 Yuzi tanildi: 2 daqiqada" in format_lesson(report, "101-xona")


# --- worker -------------------------------------------------------------------

IMAGE = np.zeros((100, 200, 3), dtype=np.uint8)


class FakeFaceEngine:
    def __init__(self, faces: tuple[FaceBox, ...], vectors: dict[float, np.ndarray]) -> None:
        self.faces = faces
        self.vectors = vectors
        self.embedded: list[FaceBox] = []

    def detect(self, frame):
        return self.faces

    def embed(self, frame, face):
        self.embedded.append(face)
        return self.vectors[face.x]


class OnePersonInZone:
    def detect(self, frame):
        return (Box(10, 5, 30, 40, 0.9),)


def face_at(x: float, y: float, size: float = 50) -> FaceBox:
    return FaceBox(x, y, size, size, 0.9, ())


def test_identify_only_faces_in_zone(app_config: AppConfig) -> None:
    room = app_config.rooms[0]  # zona — kadrning yuqori yarmi
    teacher_face, student_face = face_at(0, 0), face_at(100, 50)
    engine = FakeFaceEngine((teacher_face, student_face), {0: unit(1, 0), 100: unit(0, 1)})
    match = identify_teacher(room, IMAGE, FaceContext(engine, GALLERY, FacesConfig()))
    assert match is not None and match.name == "Aliyev Anvar"
    assert engine.embedded == [teacher_face]  # o'quvchi yuzi qayta ishlanmadi


def test_identify_skips_when_gallery_empty(app_config: AppConfig) -> None:
    engine = FakeFaceEngine((face_at(0, 0),), {0: unit(1)})
    assert identify_teacher(app_config.rooms[0], IMAGE, FaceContext(engine, {}, FacesConfig())) is None
    assert engine.embedded == []


def test_analyze_frame_records_teacher(app_config: AppConfig) -> None:
    engine = FakeFaceEngine((face_at(0, 0),), {0: unit(1, 0)})
    ctx = FaceContext(engine, GALLERY, FacesConfig())
    sample = analyze_frame(app_config.rooms[0], Frame(IMAGE, 1.0), OnePersonInZone(), ctx).sample
    assert sample.teacher == "Aliyev Anvar"
    assert sample.similarity == pytest.approx(1.0, abs=0.01)


# --- ombor --------------------------------------------------------------------

def test_teacher_faces_crud(tmp_path: Path) -> None:
    with Storage(tmp_path / "db.sqlite") as storage:
        storage.add_teacher_faces("Aliyev Anvar", [unit(1), unit(1, 0.1)], 1.0)
        storage.add_teacher_faces("Karimova", [unit(0, 1)], 2.0)
        gallery = storage.face_gallery()
        assert gallery["Aliyev Anvar"].shape == (2, 128)
        assert np.allclose(gallery["Karimova"][0], unit(0, 1))
        assert storage.list_teachers() == (("Aliyev Anvar", 2), ("Karimova", 1))
        assert storage.delete_teacher("Karimova") == 1
        assert list(storage.face_gallery()) == ["Aliyev Anvar"]


def test_presence_roundtrip_with_teacher(tmp_path: Path) -> None:
    with Storage(tmp_path / "db.sqlite") as storage:
        storage.add_presence(PresenceSample("r", 1.0, 3, 1, "Aliyev Anvar", 0.71))
        assert storage.presence_between("r", 0, 10)[0].teacher == "Aliyev Anvar"


def test_migrates_phase1_database(tmp_path: Path) -> None:
    import sqlite3

    path = tmp_path / "old.db"
    conn = sqlite3.connect(path)
    conn.execute(
        "CREATE TABLE presence_samples (id INTEGER PRIMARY KEY, room_id TEXT NOT NULL, ts REAL NOT NULL, "
        "persons_total INTEGER NOT NULL, persons_in_zone INTEGER NOT NULL)"
    )
    conn.execute("INSERT INTO presence_samples (room_id, ts, persons_total, persons_in_zone) VALUES ('r', 1, 2, 1)")
    conn.commit()
    conn.close()
    with Storage(path) as storage:
        old = storage.presence_between("r", 0, 10)[0]
        assert old.teacher is None and old.persons_in_zone == 1


def test_small_faces_are_not_embedded(app_config: AppConfig) -> None:
    """Kichik (uzoqdagi) yuz ishonchsiz — raqamli izga aylantirilmaydi."""
    engine = FakeFaceEngine((face_at(0, 0, size=20),), {0: unit(1, 0)})
    assert identify_teacher(app_config.rooms[0], IMAGE, FaceContext(engine, GALLERY, FacesConfig())) is None
    assert engine.embedded == []


def test_explains_why_not_recognized(app_config: AppConfig, caplog) -> None:
    """Debug logda: nechta yuz, qanchasi zonada, qanchasi kichik, eng yaqin o'xshashlik."""
    import logging

    faces = (face_at(0, 0), face_at(0, 0, size=20), face_at(100, 50))
    engine = FakeFaceEngine(faces, {0: unit(0, 0, 1)})
    with caplog.at_level(logging.DEBUG, logger="kamerachi.worker"):
        identify_teacher(app_config.rooms[0], IMAGE, FaceContext(engine, GALLERY, FacesConfig()))
    assert "yuzlar: 3, zonada: 2, kichik: 1" in caplog.text
    assert "eng yaqin: " in caplog.text and "0.00" in caplog.text
