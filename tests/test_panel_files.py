from pathlib import Path

import pytest
import yaml

from kamerachi.config import ConfigError
from kamerachi.panel.auth import AuthError, PasswordStore, Sessions
from kamerachi.panel.files import BASE_CONFIG, ConfigFile, EnvFile
from kamerachi.panel.rooms import upsert_room
from kamerachi.panel.service import SubprocessController, WindowsTaskController, mask_secrets, tail_log


def test_env_update_preserves_comments_and_order(tmp_path: Path) -> None:
    path = tmp_path / ".env"
    path.write_text("# izoh\nA=1\nB=2\n", encoding="utf-8")
    env = EnvFile(path)
    env.update({"B": "x", "C": "y"})
    assert path.read_text(encoding="utf-8") == "# izoh\nA=1\nB=x\nC=y\n"
    assert env.values() == {"A": "1", "B": "x", "C": "y"}


@pytest.mark.parametrize(("key", "value"), [("bad-key", "1"), ("A", "x\ny"), ("A", "x" * 600)])
def test_env_rejects_bad_input(tmp_path: Path, key: str, value: str) -> None:
    with pytest.raises(ValueError):
        EnvFile(tmp_path / ".env").update({key: value})


def test_env_ensure_token(tmp_path: Path) -> None:
    env = EnvFile(tmp_path / ".env")
    token = env.ensure_token("DASHBOARD_TOKEN")
    assert len(token) >= 16 and env.ensure_token("DASHBOARD_TOKEN") == token


def test_config_missing_file_gives_base(tmp_path: Path) -> None:
    cfg = ConfigFile(tmp_path / "config.yaml", EnvFile(tmp_path / ".env"))
    assert cfg.read_raw()["rooms"] == []
    assert cfg.load() is None


def test_config_save_validates_and_backs_up(tmp_path: Path) -> None:
    env = EnvFile(tmp_path / ".env")
    env.update({"DASHBOARD_TOKEN": "dash-token-aaaaaaaaaaaa"})
    cfg = ConfigFile(tmp_path / "config.yaml", env)
    cfg.save(BASE_CONFIG)  # xonasiz ham saqlanadi
    raw = upsert_room(cfg.read_raw(), "r1", "Xona", "0")
    cfg.save(raw)
    assert (tmp_path / "config.yaml.bak").is_file()
    loaded = cfg.load()
    assert loaded is not None and loaded.rooms[0].id == "r1"
    assert loaded.autoreport.daily_at.hour == 21  # "21:00" qo'shtirnoqda saqlangan

    with pytest.raises(ConfigError):
        cfg.save({**raw, "sample_interval_sec": 0})
    assert yaml.safe_load((tmp_path / "config.yaml").read_text())["sample_interval_sec"] == 5


def test_config_missing_env_is_error(tmp_path: Path) -> None:
    cfg = ConfigFile(tmp_path / "config.yaml", EnvFile(tmp_path / ".env"))
    raw = upsert_room(BASE_CONFIG, "r1", "Xona", "rtsp://a:${CAM_NOPE_PASSWORD}@h:554/Streaming/Channels/101")
    with pytest.raises(ConfigError):
        cfg.save({**raw, "dashboard": {"enabled": False}})
    assert cfg.load_or_none() is None


def test_bad_yaml(tmp_path: Path) -> None:
    (tmp_path / "config.yaml").write_text("a: [", encoding="utf-8")
    with pytest.raises(ConfigError):
        ConfigFile(tmp_path / "config.yaml", EnvFile(tmp_path / ".env")).read_raw()


def test_password_store(tmp_path: Path) -> None:
    store = PasswordStore(tmp_path / "auth.json")
    assert not store.is_set() and not store.verify("anything1")
    with pytest.raises(AuthError):
        store.set_password("short")
    store.set_password("yaxshi-parol")
    assert store.verify("yaxshi-parol") and not store.verify("boshqa-parol")
    assert "yaxshi-parol" not in (tmp_path / "auth.json").read_text()


def test_sessions_expire_and_lockout() -> None:
    now = [0.0]
    sessions = Sessions(clock=lambda: now[0])
    token = sessions.create()
    assert sessions.valid(token) and not sessions.valid("") and not sessions.valid("x")
    now[0] = 13 * 3600
    assert not sessions.valid(token)
    for _ in range(5):
        sessions.record_failure("ip")
    assert sessions.locked("ip")
    now[0] += 61
    assert not sessions.locked("ip")
    sessions.record_success("ip")
    assert not sessions.locked("ip")


def test_mask_secrets() -> None:
    text = "rtsp://admin:p4ss@1.2.3.4 bot123456:AAAAAAAAAAAAAAAAAAAAAAAA ?token=abc"
    masked = mask_secrets(text)
    assert "p4ss" not in masked and "AAAA" not in masked and "abc" not in masked


def test_tail_log(tmp_path: Path) -> None:
    path = tmp_path / "x.log"
    assert tail_log(path) == ""
    path.write_text("\n".join(f"line {i}" for i in range(500)), encoding="utf-8")
    assert tail_log(path, 3) == "line 497\nline 498\nline 499"


class Proc:
    def __init__(self) -> None:
        self.alive = True

    def poll(self):  # noqa: ANN201
        return None if self.alive else 0

    def terminate(self) -> None:
        self.alive = False

    def wait(self, timeout: float) -> int:
        return 0


def test_subprocess_controller(tmp_path: Path) -> None:
    started = []
    controller = SubprocessController(["x"], tmp_path, popen=lambda *a, **k: started.append(1) or Proc())
    assert controller.status() == "stopped"
    controller.start()
    controller.start()
    assert controller.status() == "running" and len(started) == 1
    controller.stop()
    assert controller.status() == "stopped"


class Done:
    def __init__(self, code: int, out: str = "") -> None:
        self.returncode, self.stdout = code, out


def test_windows_task_controller() -> None:
    calls = []

    def run(cmd, **_):  # noqa: ANN001, ANN202
        calls.append(cmd)
        if "/Query" in cmd:
            return Done(0, '"\\Kamerachi","N/A","Running"\n')
        return Done(0)

    controller = WindowsTaskController(run=run)
    assert controller.exists() and controller.status() == "running"
    controller.start()
    controller.stop()
    assert ["schtasks", "/Run", "/TN", "Kamerachi"] in calls
    assert WindowsTaskController(run=lambda cmd, **_: Done(1)).status() == "unknown"
