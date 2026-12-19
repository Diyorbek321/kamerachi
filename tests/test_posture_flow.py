"""Tik turish: kadr tahlilidan hisobotgacha."""

from datetime import date, time
from zoneinfo import ZoneInfo

import numpy as np

from kamerachi.analyzer import analyze_lesson, lesson_window, posture_share
from kamerachi.camera import Frame
from kamerachi.config import AnalysisConfig, AppConfig
from kamerachi.faces import FaceBox
from kamerachi.frame_analysis import FaceView, analyze_frame, choose_teacher_box
from kamerachi.geometry import Box
from kamerachi.report import format_lesson
from kamerachi.schedule import Lesson
from kamerachi.storage import PresenceSample

from .test_posture import STANDING, skeleton

IMAGE = np.zeros((100, 200, 3), dtype=np.uint8)
SMALL = Box(10, 5, 30, 40, 0.9)       # zonada, kichik
BIG = Box(100, 0, 190, 45, 0.9)       # zonada, katta
OUTSIDE = Box(10, 60, 30, 95, 0.9)    # zonadan tashqarida


def face_in(box: Box, name: str | None) -> FaceView:
    return FaceView(FaceBox(box.x1 + 2, box.y1 + 2, 5, 5, 0.9, ()), name, 0.8 if name else None)


def test_teacher_box_prefers_recognized_face() -> None:
    boxes = (SMALL, BIG, OUTSIDE)
    in_zone = (True, True, False)
    assert choose_teacher_box(boxes, in_zone, [face_in(SMALL, "Aliyev")]) == SMALL
    assert choose_teacher_box(boxes, in_zone, [face_in(SMALL, None)]) == BIG  # tanilmagan — eng katta
    assert choose_teacher_box(boxes, (False, False, False), []) is None


class Detector:
    def __init__(self, *boxes: Box) -> None:
        self.boxes = boxes

    def detect(self, frame):
        return self.boxes


class FakePose:
    def __init__(self) -> None:
        self.boxes: list[Box] = []

    def estimate(self, image, box):
        self.boxes.append(box)
        return skeleton(STANDING)


def test_analyze_frame_estimates_posture_of_teacher_only(app_config: AppConfig) -> None:
    pose = FakePose()
    result = analyze_frame(app_config.rooms[0], Frame(IMAGE, 1.0), Detector(SMALL, OUTSIDE), pose=pose)
    assert pose.boxes == [SMALL]  # zonadan tashqaridagi odam tekshirilmadi
    assert result.sample.posture == "standing"
    assert result.teacher_box == SMALL
    assert result.in_zone == (True, False)


def test_no_pose_when_zone_empty(app_config: AppConfig) -> None:
    pose = FakePose()
    result = analyze_frame(app_config.rooms[0], Frame(IMAGE, 1.0), Detector(OUTSIDE), pose=pose)
    assert pose.boxes == [] and result.sample.posture is None


# --- tahlil --------------------------------------------------------------------

TZ = ZoneInfo("Asia/Tashkent")
DAY = date(2026, 11, 9)
LESSON = Lesson("room-101", 1, time(14, 0), time(14, 30), "Aliyev", "G")
START = lesson_window(LESSON, DAY, TZ)[0]


def samples(postures: dict[int, str | None], present: set[int] = set(range(30))) -> list[PresenceSample]:
    return [
        PresenceSample("room-101", START + m * 60 + s, 10, int(m in present), posture=postures.get(m))
        for m in range(30) for s in (5, 25, 45)
    ]


def test_posture_share_counts_only_present_minutes() -> None:
    data = samples({m: "standing" for m in range(10)} | {m: "sitting" for m in range(10, 20)},
                   present=set(range(15)))
    pct, n = posture_share(data, START, frozenset(range(15)), 30)
    assert n == 45 and pct == round(100 * 30 / 45, 1)


def test_posture_share_without_data() -> None:
    assert posture_share(samples({}), START, frozenset(range(30)), 30) == (None, 0)


def test_mostly_sitting_alert_and_report_line() -> None:
    postures = {m: "sitting" for m in range(25)} | {m: "standing" for m in range(25, 30)}
    report = analyze_lesson(LESSON, DAY, TZ, samples(postures), [], AnalysisConfig())
    assert report.standing_pct == round(100 * 15 / 90, 1)
    assert "Darsning ko'p qismida o'tirdi (tik turib: 17%)" in report.alerts
    assert "🧍 Tik turib: 17% · O'tirib: 83%" in format_lesson(report, "101-xona")


def test_mostly_standing_no_alert() -> None:
    report = analyze_lesson(LESSON, DAY, TZ, samples({m: "standing" for m in range(30)}), [], AnalysisConfig())
    assert report.standing_pct == 100.0
    assert not any("o'tirdi" in a for a in report.alerts)


def test_too_few_posture_samples_no_alert() -> None:
    report = analyze_lesson(LESSON, DAY, TZ, samples({0: "sitting"}), [], AnalysisConfig())
    assert report.posture_samples == 3
    assert not any("o'tirdi" in a for a in report.alerts)
