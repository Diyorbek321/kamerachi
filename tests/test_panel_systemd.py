import subprocess
from pathlib import Path

import pytest

from kamerachi.panel import service
from kamerachi.panel.service import ServiceError, SystemdController, make_controller


def done(code: int = 0, out: str = "") -> subprocess.CompletedProcess:
    return subprocess.CompletedProcess([], code, stdout=out, stderr="")


def test_systemd_status_start_stop() -> None:
    calls = []

    def run(cmd, **_):
        calls.append(cmd)
        return done(0, "active\n") if "is-active" in cmd else done(0)

    controller = SystemdController(run=run)
    assert controller.exists() and controller.status() == "running"
    controller.start()
    controller.stop()
    assert ["systemctl", "--user", "start", "kamerachi.service"] in calls
    assert ["systemctl", "--user", "stop", "kamerachi.service"] in calls


@pytest.mark.parametrize(("out", "state"), [("inactive\n", "stopped"), ("failed\n", "stopped"),
                                             ("activating\n", "running"), ("", "unknown")])
def test_systemd_states(out: str, state: str) -> None:
    controller = SystemdController(run=lambda cmd, **_: done(3 if out != "active\n" else 0, out))
    assert controller.status() == state


def test_systemd_missing_or_failing() -> None:
    assert SystemdController(run=lambda cmd, **_: done(1)).exists() is False

    def broken(cmd, **_):
        raise FileNotFoundError("systemctl")

    assert SystemdController(run=broken).exists() is False
    with pytest.raises(ServiceError):
        SystemdController(run=lambda cmd, **_: done(1)).start()


def test_make_controller_prefers_systemd_on_linux(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(service.sys, "platform", "linux")
    monkeypatch.setattr(SystemdController, "exists", lambda self: True)
    assert isinstance(make_controller(tmp_path / "config.yaml", tmp_path / "log"), SystemdController)
    monkeypatch.setattr(SystemdController, "exists", lambda self: False)
    assert not isinstance(make_controller(tmp_path / "config.yaml", tmp_path / "log"), SystemdController)
