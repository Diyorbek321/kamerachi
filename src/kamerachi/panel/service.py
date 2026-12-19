"""Asosiy xizmatni (`kamerachi run`) boshqarish: holat, yoqish, o'chirish, log.

Windows'da o'rnatuvchi "Kamerachi" nomli Rejalashtirilgan vazifa yaratadi — panel shuni boshqaradi.
Linux'da `setup.sh service` "kamerachi.service" (systemd --user) yaratadi — panel shuni boshqaradi.
Boshqa holatda (sinov) panel `run` ni o'zi bola jarayon sifatida ishga tushiradi.
"""

from __future__ import annotations

import csv
import io
import re
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any, Protocol

TASK_NAME = "Kamerachi"
LOG_TAIL_BYTES = 64_000

Runner = Callable[..., subprocess.CompletedProcess]

_SECRETS = (
    (re.compile(r"(://[^:/@\s]+:)[^@\s]+@"), r"\1***@"),
    (re.compile(r"bot\d+:[A-Za-z0-9_-]{20,}"), "bot***"),
    (re.compile(r"(token=)[^&\s]+"), r"\1***"),
)


class ServiceError(RuntimeError):
    """Xizmatni boshqarib bo'lmadi."""


class ServiceController(Protocol):
    def status(self) -> str: ...  # "running" | "stopped" | "unknown"
    def start(self) -> None: ...
    def stop(self) -> None: ...


def mask_secrets(text: str) -> str:
    for pattern, repl in _SECRETS:
        text = pattern.sub(repl, text)
    return text


def tail_log(path: Path, lines: int = 200) -> str:
    if not path.is_file():
        return ""
    with path.open("rb") as fh:
        fh.seek(0, 2)
        size = fh.tell()
        fh.seek(max(0, size - LOG_TAIL_BYTES))
        data = fh.read().decode("utf-8", "replace")
    return mask_secrets("\n".join(data.splitlines()[-lines:]))


class WindowsTaskController:
    def __init__(self, task: str = TASK_NAME, run: Runner = subprocess.run) -> None:
        self._task = task
        self._run = run

    def _schtasks(self, *args: str) -> subprocess.CompletedProcess:
        return self._run(["schtasks", *args, "/TN", self._task], capture_output=True, text=True, timeout=20)

    def exists(self) -> bool:
        return self._schtasks("/Query").returncode == 0

    def status(self) -> str:
        result = self._schtasks("/Query", "/FO", "CSV", "/NH")
        if result.returncode != 0:
            return "unknown"
        rows = list(csv.reader(io.StringIO(result.stdout.strip())))
        state = rows[0][-1].strip().lower() if rows and rows[0] else ""
        return "running" if state in ("running", "выполняется") else "stopped"

    def start(self) -> None:
        if self._schtasks("/Run").returncode != 0:
            raise ServiceError("Vazifani ishga tushirib bo'lmadi (panel Administrator sifatida ishlayaptimi?)")

    def stop(self) -> None:
        result = self._schtasks("/End")
        if result.returncode != 0 and self.status() == "running":
            raise ServiceError("Vazifani to'xtatib bo'lmadi")


SYSTEMD_UNIT = "kamerachi.service"


class SystemdController:
    """Linux: `systemctl --user` orqali — kompyuter qayta yoqilganda ham kuzatuv o'zi ishlaydi."""

    def __init__(self, unit: str = SYSTEMD_UNIT, run: Runner = subprocess.run) -> None:
        self._unit = unit
        self._run = run

    def _systemctl(self, *args: str) -> subprocess.CompletedProcess | None:
        try:
            return self._run(["systemctl", "--user", *args, self._unit], capture_output=True, text=True, timeout=20)
        except (OSError, subprocess.SubprocessError):
            return None

    def exists(self) -> bool:
        result = self._systemctl("cat")
        return result is not None and result.returncode == 0

    def status(self) -> str:
        result = self._systemctl("is-active")
        state = result.stdout.strip() if result is not None else ""
        if state in ("active", "activating", "reloading"):
            return "running"
        return "stopped" if state in ("inactive", "failed", "deactivating") else "unknown"

    def start(self) -> None:
        result = self._systemctl("start")
        if result is None or result.returncode != 0:
            raise ServiceError("Xizmatni ishga tushirib bo'lmadi (journalctl --user -u kamerachi ni ko'ring)")

    def stop(self) -> None:
        result = self._systemctl("stop")
        if (result is None or result.returncode != 0) and self.status() == "running":
            raise ServiceError("Xizmatni to'xtatib bo'lmadi")


class SubprocessController:
    def __init__(self, command: Sequence[str], cwd: Path, popen: Callable[..., Any] = subprocess.Popen) -> None:
        self._command = list(command)
        self._cwd = cwd
        self._popen = popen
        self._process: Any = None
        self._lock = threading.Lock()

    def status(self) -> str:
        with self._lock:
            return "running" if self._process is not None and self._process.poll() is None else "stopped"

    def start(self) -> None:
        with self._lock:
            if self._process is not None and self._process.poll() is None:
                return
            self._process = self._popen(
                self._command, cwd=self._cwd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
            )

    def stop(self) -> None:
        with self._lock:
            process, self._process = self._process, None
        if process is None or process.poll() is not None:
            return
        process.terminate()
        try:
            process.wait(timeout=15)
        except subprocess.TimeoutExpired:
            process.kill()


def run_command(config_path: Path, log_path: Path) -> list[str]:
    return [
        sys.executable, "-m", "kamerachi.cli", "--config", str(config_path),
        "--log-file", str(log_path), "run",
    ]


def make_controller(config_path: Path, log_path: Path) -> ServiceController:
    if sys.platform == "win32":
        windows = WindowsTaskController()
        if windows.exists():
            return windows
    elif sys.platform.startswith("linux"):
        systemd = SystemdController()
        if systemd.exists():
            return systemd
    return SubprocessController(run_command(config_path, log_path), config_path.parent)


def restart(
    controller: ServiceController, sleep: Callable[[float], None] = time.sleep, wait_sec: float = 15.0
) -> None:
    """To'xtashini kutib, keyin yoqadi (Windows vazifasi /End dan keyin bir zum ishlab turadi)."""
    controller.stop()
    for _ in range(int(wait_sec / 0.5)):
        if controller.status() != "running":
            break
        sleep(0.5)
    controller.start()
