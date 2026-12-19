"""agent/classroom_agent.py — paketdan tashqaridagi alohida skript."""

import importlib.util
import json
import urllib.error
from pathlib import Path

import pytest

AGENT_PATH = Path(__file__).resolve().parents[1] / "agent" / "classroom_agent.py"
_spec = importlib.util.spec_from_file_location("classroom_agent", AGENT_PATH)
agent = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(agent)


class FakeResponse:
    def __init__(self, status: int) -> None:
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *exc) -> None:
        return None


def test_build_payload_truncates() -> None:
    payload = agent.build_payload("room-101", "p" * 500, "t" * 500)
    assert len(payload["process"]) == agent.MAX_PROCESS
    assert len(payload["title"]) == agent.MAX_TITLE


def test_send_builds_request() -> None:
    captured = {}

    def opener(request, timeout):
        captured["request"] = request
        return FakeResponse(200)

    ok = agent.send("http://srv:8080/", "tok", {"room_id": "r"}, opener=opener)
    request = captured["request"]
    assert ok
    assert request.full_url == "http://srv:8080/api/agent/heartbeat"
    assert request.get_header("X-agent-token") == "tok"
    assert json.loads(request.data) == {"room_id": "r"}


def test_send_handles_network_error() -> None:
    def opener(request, timeout):
        raise urllib.error.URLError("down")

    assert agent.send("http://srv", "tok", {}, opener=opener) is False


def test_foreground_window_non_windows() -> None:
    assert agent.foreground_window() == ("", "")


def test_parse_args_validation() -> None:
    good = agent.parse_args(["--server", "http://s", "--room", "room-101", "--token", "x" * 16])
    assert good.interval == agent.DEFAULT_INTERVAL
    for bad in (
        ["--server", "s", "--room", "r", "--token", "x" * 16],
        ["--server", "http://s", "--room", "r", "--token", "short"],
        ["--server", "http://s", "--room", "r", "--token", "x" * 16, "--interval", "1"],
    ):
        with pytest.raises(SystemExit):
            agent.parse_args(bad)


def test_tick_survives_window_error() -> None:
    args = agent.parse_args(["--server", "http://s", "--room", "room-101", "--token", "x" * 16])

    def broken():
        raise OSError("ctypes")

    assert agent.tick(args, window=broken, sender=lambda *a: True) is False
    assert agent.tick(args, window=lambda: ("vlc.exe", "a"), sender=lambda *a: True) is True
