import numpy as np

from kamerachi.geometry import Box
from kamerachi.zone_focus import detect_focused, merge_boxes, zone_rect

ZONE = ((0.25, 0.25), (0.5, 0.25), (0.5, 0.5), (0.25, 0.5))


class RecordingDetector:
    """Butun kadr va kesilgan bo'lak uchun alohida javob beradi."""

    def __init__(self, full=(), crop=()) -> None:
        self.full, self.crop = tuple(full), tuple(crop)
        self.shapes: list[tuple[int, int]] = []

    def detect(self, frame):
        self.shapes.append(frame.shape[:2])
        return self.full if len(self.shapes) == 1 else self.crop


def test_zone_rect_adds_margin_and_clips() -> None:
    assert zone_rect(ZONE, 400, 200, margin=0.0, max_area=0.9) == (100, 50, 200, 100)
    # 10% chekka — zona o'lchamiga nisbatan (100x50 -> 10 va 5 px)
    assert zone_rect(ZONE, 400, 200, margin=0.1, max_area=0.9) == (90, 45, 210, 105)
    edge = ((0.0, 0.0), (0.3, 0.0), (0.3, 0.3))
    assert zone_rect(edge, 400, 200, margin=0.5, max_area=0.9) == (0, 0, 180, 90)


def test_zone_rect_skips_big_zones() -> None:
    whole = ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))
    assert zone_rect(whole, 400, 200, margin=0.0, max_area=0.6) is None


def test_merge_prefers_stronger_duplicate() -> None:
    full = (Box(10, 10, 50, 90, 0.5),)
    crop = (Box(12, 11, 51, 88, 0.9),)
    merged = merge_boxes(full, crop, (0, 0, 100, 100), 400, 200)
    assert merged == crop


def test_merge_keeps_person_only_crop_found() -> None:
    full = (Box(300, 10, 340, 90, 0.8),)
    crop = (Box(20, 20, 40, 60, 0.7),)
    merged = merge_boxes(full, crop, (0, 0, 100, 100), 400, 200)
    assert set(merged) == {full[0], crop[0]}


def test_merge_drops_crop_box_cut_by_crop_edge() -> None:
    # Bo'lak chetida kesilgan odam butun kadrda yaxshiroq ko'rinadi — dublikat bo'lmasin.
    full = (Box(80, 10, 140, 90, 0.8),)
    cut = (Box(85, 12, 100, 88, 0.9),)
    merged = merge_boxes(full, cut, (50, 0, 100, 100), 400, 200)
    assert merged == full


def test_merge_keeps_crop_box_on_frame_edge() -> None:
    # Bo'lak chegarasi kadr chegarasi bilan bir xil bo'lsa — kesilgan emas.
    crop = (Box(0, 10, 20, 90, 0.9),)
    assert merge_boxes((), crop, (0, 0, 100, 100), 400, 200) == crop


def test_detect_focused_shifts_crop_boxes_to_frame_coords() -> None:
    image = np.zeros((200, 400, 3), dtype=np.uint8)
    detector = RecordingDetector(full=(), crop=(Box(10, 10, 40, 40, 0.9),))
    boxes = detect_focused(detector, image, ZONE, margin=0.0, max_area=0.9)
    assert detector.shapes == [(200, 400), (50, 100)]
    assert boxes == (Box(110, 60, 140, 90, 0.9),)


def test_detect_focused_falls_back_for_big_zone() -> None:
    image = np.zeros((200, 400, 3), dtype=np.uint8)
    full = (Box(1, 1, 5, 5, 0.9),)
    detector = RecordingDetector(full=full)
    whole = ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))
    assert detect_focused(detector, image, whole, margin=0.0, max_area=0.6) == full
    assert len(detector.shapes) == 1


def test_analyze_frame_uses_zone_focus_only_when_enabled() -> None:
    from kamerachi.camera import Frame
    from kamerachi.config import QualityConfig, RoomConfig
    from kamerachi.frame_analysis import analyze_frame

    room = RoomConfig(id="r1", name="R", camera_url="0", teacher_zone=ZONE)
    frame = Frame(np.zeros((200, 400, 3), dtype=np.uint8), 1.0)
    plain = RecordingDetector(crop=(Box(10, 10, 40, 40, 0.9),))
    assert analyze_frame(room, frame, plain).sample.persons_in_zone == 0
    assert len(plain.shapes) == 1

    focused = RecordingDetector(crop=(Box(10, 10, 40, 40, 0.9),))
    result = analyze_frame(room, frame, focused, quality=QualityConfig(zone_focus=True, zone_focus_margin=0))
    assert result.sample.persons_in_zone == 1
    assert len(focused.shapes) == 2


def test_collect_once_passes_quality(tmp_path) -> None:
    from kamerachi.camera import Frame
    from kamerachi.config import QualityConfig, RoomConfig
    from kamerachi.storage import Storage
    from kamerachi.worker import collect_once

    room = RoomConfig(id="r1", name="R", camera_url="0", teacher_zone=ZONE)

    class Reader:
        room_id = "r1"

        def latest(self):
            return Frame(np.zeros((200, 400, 3), dtype=np.uint8), 100.0)

    detector = RecordingDetector(crop=(Box(10, 10, 40, 40, 0.9),))
    storage = Storage(tmp_path / "k.db")
    collect_once([room], {"r1": Reader()}, detector, storage, 100.0, {},
                 quality=QualityConfig(zone_focus=True, zone_focus_margin=0))
    assert len(detector.shapes) == 2


def test_merge_drops_loose_duplicate_of_same_person() -> None:
    # Uzoqdagi odam: butun kadrda bo'sh (keng) quti, bo'lakda — ichidagi tor quti. IoU < 0.45, lekin bitta odam.
    loose = (Box(100, 50, 160, 150, 0.6),)
    tight = (Box(115, 60, 140, 130, 0.9),)
    assert merge_boxes(loose, tight, (90, 40, 200, 180), 400, 200) == tight


def test_zone_rect_rejects_sliver_zone() -> None:
    sliver = ((0.5, 0.0), (0.502, 0.0), (0.502, 1.0), (0.5, 1.0))
    assert zone_rect(sliver, 400, 1400, margin=0.0, max_area=0.9) is None
