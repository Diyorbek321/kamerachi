"""Panel bog'liqliklari (testlarda soxtasi bilan almashtiriladi) va umumiy yordamchilar."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from fastapi import HTTPException

from ..config import AppConfig, ConfigError
from .auth import PasswordStore, Sessions
from .cameras import Opener, ScanJob
from .files import ConfigFile, EnvFile
from .networks import system_networks
from .service import ServiceController


def envelope(data: Any = None, error: str | None = None) -> dict[str, Any]:
    return {"success": error is None, "data": data, "error": error}


def fail(status: int, message: str) -> HTTPException:
    return HTTPException(status_code=status, detail=message)


@dataclass
class PanelContext:
    config_file: ConfigFile
    env_file: EnvFile
    passwords: PasswordStore
    service: ServiceController
    log_path: Path
    opener: Opener
    sessions: Sessions = field(default_factory=Sessions)
    scan: ScanJob = field(default_factory=ScanJob)
    face_engine: Callable[[AppConfig], Any] | None = None
    send_telegram: Callable[[str, str, str], None] | None = None
    live_get: Callable[..., Any] | None = None
    send_demo: Callable[..., None] | None = None  # testlarda: (config, matn, rasm, klip)
    clock: Callable[[], float] = time.time
    networks: Callable[[], list[dict[str, Any]]] = system_networks
    snapshots: dict[str, bytes] = field(default_factory=dict)
    scan_password: str = field(default="", repr=False)

    def raw(self) -> dict[str, Any]:
        try:
            return self.config_file.read_raw()
        except ConfigError as exc:
            raise fail(409, str(exc)) from exc

    def save(self, raw: dict[str, Any]) -> None:
        try:
            self.config_file.save(raw)
        except ConfigError as exc:
            raise fail(422, str(exc)) from exc

    def config(self) -> AppConfig:
        """Tekshirilgan config (xona bo'lmasa ham). Xato bo'lsa 409."""
        try:
            return self.config_file.validate(self.config_file.read_raw())
        except ConfigError as exc:
            raise fail(409, str(exc)) from exc

    def database(self) -> Path:
        return self.config().database
