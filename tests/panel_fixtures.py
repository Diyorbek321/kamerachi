from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from fastapi.testclient import TestClient

from kamerachi.panel.app import create_panel
from kamerachi.panel.auth import PasswordStore
from kamerachi.panel.context import PanelContext
from kamerachi.panel.files import ConfigFile, EnvFile

PASSWORD = "panel-parol-123"
H = {"X-Kamerachi": "1"}


@dataclass
class FakeService:
    state: str = "stopped"
    calls: list[str] = field(default_factory=list)

    def status(self) -> str:
        return self.state

    def start(self) -> None:
        self.calls.append("start")
        self.state = "running"

    def stop(self) -> None:
        self.calls.append("stop")
        self.state = "stopped"


class FakeCapture:
    def __init__(self, image: np.ndarray | None) -> None:
        self.image = image

    def isOpened(self) -> bool:  # noqa: N802
        return self.image is not None

    def read(self):  # noqa: ANN201
        return (self.image is not None, self.image)

    def release(self) -> None:
        pass


@dataclass
class FakeOpener:
    image: np.ndarray | None = field(default_factory=lambda: np.zeros((360, 640, 3), dtype=np.uint8))
    urls: list[str] = field(default_factory=list)

    def __call__(self, url: str) -> FakeCapture:
        self.urls.append(url)
        return FakeCapture(self.image)


def make_ctx(tmp_path: Path, **kwargs) -> PanelContext:  # noqa: ANN003
    env_file = EnvFile(tmp_path / ".env")
    env_file.update({"DASHBOARD_TOKEN": "dash-token-aaaaaaaaaaaa"})
    return PanelContext(
        config_file=ConfigFile(tmp_path / "config.yaml", env_file),
        env_file=env_file,
        passwords=PasswordStore(tmp_path / "data" / "panel_auth.json"),
        service=kwargs.pop("service", FakeService()),
        log_path=tmp_path / "data" / "kamerachi.log",
        opener=kwargs.pop("opener", FakeOpener()),
        **kwargs,
    )


def logged_in(ctx: PanelContext) -> TestClient:
    client = TestClient(create_panel(ctx))
    if not ctx.passwords.is_set():
        ctx.passwords.set_password(PASSWORD)
    response = client.post("/api/auth/login", json={"password": PASSWORD}, headers=H)
    assert response.status_code == 200, response.text
    return client


ROOM = {
    "id": "f2-201", "name": "201-xona", "kind": "rtsp", "host": "192.168.1.21",
    "user": "admin", "port": 554, "stream_id": 101, "password": "p@ss#1",
}
