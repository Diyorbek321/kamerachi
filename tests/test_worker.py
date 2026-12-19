import logging
import threading

import numpy as np

from kamerachi.camera import Frame
from kamerachi.config import AppConfig
from kamerachi.geometry import Box
from kamerachi.storage import Storage
from kamerachi.worker import analyze_frame, collect_once, log_status_changes, run_worker

IMAGE = np.zeros((100, 200, 3), dtype=np.uint8)


class FakeDetector:
    def __init__(self, boxes=(), fail_rooms=()) -> None:
        self.boxes = boxes
        self.calls = 0

    def detect(self, frame):
        self.calls += 1
        return self.boxes


class BrokenDetector:
    def detect(self, frame):
        raise RuntimeError("boom")


class FakeReader:
    def __init__(self, room_id: str, url: str, frame: Frame | None = None) -> None:
        self.room_id = room_id
        self.frame = frame
        self.started = self.stopped = False

    def start(self) -> None:
        self.started = True

    def stop(self, timeout: float = 5.0) -> None:
        self.stopped = True

    def latest(self):
        return self.frame


def test_analyze_frame_counts_zone(app_config: AppConfig) -> None:
    # room-101 zonasi — kadrning yuqori yarmi
    boxes = (Box(10, 5, 30, 40, 0.9), Box(10, 60, 30, 95, 0.9))
    sample = analyze_frame(app_config.rooms[0], Frame(IMAGE, 5.0), FakeDetector(boxes)).sample
    assert (sample.persons_total, sample.persons_in_zone, sample.ts) == (2, 1, 5.0)


def test_collect_once_skips_offline_and_stale(app_config: AppConfig) -> None:
    readers = {
        "room-101": FakeReader("room-101", "", Frame(IMAGE, 100.0)),
        "room-102": FakeReader("room-102", "", Frame(IMAGE, 50.0)),  # eskirgan
    }
    detector = FakeDetector()
    with Storage(":memory:") as storage:
        status, last_ts = collect_once(app_config.rooms, readers, detector, storage, 105.0, {})
        assert status == {"room-101": True, "room-102": False}
        assert last_ts == {"room-101": 100.0}
        assert detector.calls == 1
        assert len(storage.presence_between("room-101", 0, 200)) == 1


def test_collect_once_survives_detector_error(app_config: AppConfig, caplog) -> None:
    readers = {r.id: FakeReader(r.id, "", Frame(IMAGE, 100.0)) for r in app_config.rooms}
    with Storage(":memory:") as storage, caplog.at_level(logging.ERROR):
        status, _ = collect_once(app_config.rooms, readers, BrokenDetector(), storage, 100.0, {})
    assert status == {"room-101": True, "room-102": True}
    assert "xato" in caplog.text


def test_log_status_changes(caplog) -> None:
    with caplog.at_level(logging.INFO):
        log_status_changes({"a": True}, {"a": True, "b": False})
    assert "[b] kamera OFLAYN" in caplog.text
    assert "[a]" not in caplog.text


def test_run_worker_starts_and_stops_readers(app_config: AppConfig) -> None:
    created: list[FakeReader] = []
    stop = threading.Event()
    detector = FakeDetector()

    def factory(room_id: str, url: str) -> FakeReader:
        reader = FakeReader(room_id, url, Frame(IMAGE, 0.0))
        created.append(reader)
        return reader

    ticks = iter(range(1000))

    def clock() -> float:
        if detector.calls >= 2:
            stop.set()
        now = float(next(ticks))
        for reader in created:
            reader.frame = Frame(IMAGE, now)
        return now

    with Storage(":memory:") as storage:
        run_worker(app_config, storage, detector, stop, reader_factory=factory, clock=clock)
    assert len(created) == 2
    assert all(r.started and r.stopped for r in created)
    assert detector.calls >= 2


def test_collect_once_skips_already_processed_frame(app_config: AppConfig) -> None:
    readers = {r.id: FakeReader(r.id, "", Frame(IMAGE, 100.0)) for r in app_config.rooms}
    detector = FakeDetector()
    previous = {"room-101": 100.0}
    with Storage(":memory:") as storage:
        status, last_ts = collect_once(app_config.rooms, readers, detector, storage, 101.0, previous)
        assert status == {"room-101": True, "room-102": True}
        assert detector.calls == 1  # faqat room-102
        assert previous == {"room-101": 100.0}  # kirish o'zgarmagan
        assert last_ts == {"room-101": 100.0, "room-102": 100.0}
