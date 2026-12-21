from pathlib import Path

import numpy as np
import pytest

from kamerachi.config import QualityConfig, RoomConfig
from kamerachi.evaluate import (
    EvalError,
    Score,
    capture_frames,
    evaluate,
    format_report,
    load_labels,
)
from kamerachi.geometry import Box

ZONE = ((0.25, 0.25), (0.5, 0.25), (0.5, 0.5), (0.25, 0.5))
ROOM = RoomConfig(id="r1", name="R", camera_url="0", teacher_zone=ZONE)


class FakeCapture:
    def __init__(self, frames) -> None:
        self.frames = list(frames)

    def isOpened(self) -> bool:
        return True

    def read(self):
        return (True, self.frames.pop(0)) if self.frames else (False, None)

    def release(self) -> None:
        pass


def test_capture_writes_frames_and_label_template(tmp_path: Path) -> None:
    frames = [np.full((20, 40, 3), i, dtype=np.uint8) for i in range(3)]
    sleeps: list[float] = []
    written = capture_frames(
        "0", tmp_path / "r1", count=3, every_sec=5,
        opener=lambda url: FakeCapture(frames), sleep=sleeps.append, clock=iter(range(100, 200)).__next__,
    )
    assert len(written) == 3 and all(p.is_file() for p in written)
    assert sleeps == [5, 5]
    lines = (tmp_path / "r1" / "labels.csv").read_text(encoding="utf-8").splitlines()
    assert lines[0] == "file,teacher"
    assert lines[1].endswith(",") and len(lines) == 4


def test_capture_appends_to_existing_labels(tmp_path: Path) -> None:
    out = tmp_path / "r1"
    out.mkdir()
    (out / "labels.csv").write_text("file,teacher\nold.jpg,1\n", encoding="utf-8")
    frame = np.zeros((10, 10, 3), dtype=np.uint8)
    capture_frames("0", out, 1, 1, opener=lambda url: FakeCapture([frame]), sleep=lambda s: None, clock=lambda: 7)
    lines = (out / "labels.csv").read_text(encoding="utf-8").splitlines()
    assert lines[1] == "old.jpg,1" and len(lines) == 3


def test_load_labels_skips_unlabelled_and_validates(tmp_path: Path) -> None:
    csv = tmp_path / "labels.csv"
    csv.write_text("file,teacher\na.jpg,1\nb.jpg,\nc.jpg,0\nd.jpg,ha\n", encoding="utf-8")
    assert load_labels(csv) == [(tmp_path / "a.jpg", True), (tmp_path / "c.jpg", False), (tmp_path / "d.jpg", True)]
    csv.write_text("file,teacher\na.jpg,talvas\n", encoding="utf-8")
    with pytest.raises(EvalError):
        load_labels(csv)
    with pytest.raises(EvalError):
        load_labels(tmp_path / "missing.csv")


class ZoneOnlyInCrop:
    """Butun kadrda o'qituvchi ko'rinmaydi, kesilgan zonada — ko'rinadi (uzoqdagi odam)."""

    def detect(self, frame):
        return (Box(10, 10, 40, 40, 0.9),) if frame.shape[1] < 400 else ()


def test_evaluate_compares_variants() -> None:
    image = np.zeros((200, 400, 3), dtype=np.uint8)
    samples = [(image, True), (image, True)]
    plain = evaluate(samples, ROOM, ZoneOnlyInCrop(), QualityConfig())
    focused = evaluate(samples, ROOM, ZoneOnlyInCrop(), QualityConfig(zone_focus=True, zone_focus_margin=0))
    assert plain == Score(total=2, correct=0, missed=2, false_alarm=0)
    assert focused == Score(total=2, correct=2, missed=0, false_alarm=0)
    assert focused.accuracy == 100.0 and plain.accuracy == 0.0


def test_format_report_shows_both_rows() -> None:
    text = format_report({"Oddiy": Score(10, 7, 3, 0), "Aniq zona": Score(10, 9, 1, 0)})
    assert "Oddiy" in text and "70%" in text and "90%" in text
    assert Score(0, 0, 0, 0).accuracy is None


def test_cli_eval_without_labels_fails(tmp_path: Path) -> None:
    import argparse

    from kamerachi import cli
    from kamerachi.config import AppConfig

    from .conftest import config_dict

    config = AppConfig.model_validate(config_dict(database=str(tmp_path / "k.db")))
    assert cli._cmd_eval(config, argparse.Namespace(room="room-101")) == 1


def test_cli_eval_capture_saves_into_data_dir(tmp_path: Path, monkeypatch) -> None:
    import argparse

    from kamerachi import camera, cli
    from kamerachi import evaluate as ev
    from kamerachi.config import AppConfig

    from .conftest import config_dict

    frame = np.zeros((10, 10, 3), dtype=np.uint8)
    monkeypatch.setattr(camera, "_default_opener", lambda url: FakeCapture([frame, frame]))
    monkeypatch.setattr(ev.time, "sleep", lambda s: None)
    config = AppConfig.model_validate(config_dict(database=str(tmp_path / "k.db")))
    assert cli._cmd_eval_capture(config, argparse.Namespace(room="room-101", count=2, every=1)) == 0
    assert len(list((tmp_path / "eval" / "room-101").glob("*.jpg"))) == 2


def test_eval_capture_rejects_bad_interval() -> None:
    from kamerachi import cli

    with pytest.raises(SystemExit):
        cli.build_parser().parse_args(["eval-capture", "--room", "r", "--every", "-1"])
