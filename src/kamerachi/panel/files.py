"""config.yaml va .env fayllarini panel orqali xavfsiz o'qish/yozish.

- Saqlashdan oldin config to'liq tekshiriladi: buzuq config xizmatni to'xtatib qo'ymasin.
- Oldingi nusxa `.bak` ga saqlanadi.
- Fayl joyida qayta yoziladi (o'chirib-yaratilmaydi) — Windows'dagi .env ruxsatlari (ACL) saqlanadi.
"""

from __future__ import annotations

import re
import secrets
import shutil
import threading
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import yaml

from ..config import AppConfig, ConfigError, parse_config
from ..env_file import parse_env

ENV_KEY = re.compile(r"^[A-Z][A-Z0-9_]{0,63}$")
MAX_ENV_VALUE = 512

# Yangi o'rnatish uchun boshlang'ich sozlama (xonalar panel orqali qo'shiladi).
BASE_CONFIG: dict[str, Any] = {
    "timezone": "Asia/Tashkent",
    "database": "data/kamerachi.db",
    "schedule_file": "schedule.csv",
    "sample_interval_sec": 5,
    "detector": {"model_path": "models/yolox_s.onnx", "threads": 4},
    "server": {"host": "0.0.0.0", "port": 8080},
    "faces": {"enabled": True},
    "posture": {"enabled": True},
    "badge": {"enabled": False, "color": "yellow"},
    "autoreport": {"enabled": True, "daily_at": "21:00", "weekly_rating_weekday": 1},
    "dashboard": {"enabled": True, "token": "${DASHBOARD_TOKEN}"},
    "live": {"enabled": True, "host": "127.0.0.1", "port": 8090, "token": "${LIVE_TOKEN:-}"},
    "telegram": {"bot_token": "${TELEGRAM_BOT_TOKEN:-}", "chat_id": "${TELEGRAM_CHAT_ID:-}"},
    "rooms": [],
}

_PLACEHOLDER_ROOM = {
    "id": "panel-placeholder",
    "name": "placeholder",
    "camera_url": "0",
    "teacher_zone": [[0, 0], [1, 0], [1, 1]],
}


PLACEHOLDER_ID = "panel-placeholder"
_PLACEHOLDER_CAMERA = {
    "id": PLACEHOLDER_ID,
    "name": "placeholder",
    "camera_url": "0",
    "zones": [{"id": "z", "name": "z", "kind": "traffic", "polygon": [[0, 0], [1, 0], [1, 1]]}],
}


class EnvFile:
    """`.env` — kalitlarni yangilaydi, izoh va tartibni saqlaydi."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = threading.Lock()

    def values(self) -> dict[str, str]:
        if not self.path.is_file():
            return {}
        return parse_env(self.path.read_text(encoding="utf-8-sig"))

    def is_set(self, key: str) -> bool:
        return bool(self.values().get(key))

    def update(self, changes: Mapping[str, str]) -> None:
        for key, value in changes.items():
            if not ENV_KEY.match(key):
                raise ValueError(f"Noto'g'ri kalit: {key}")
            if len(value) > MAX_ENV_VALUE or any(ch in value for ch in "\r\n\0"):
                raise ValueError(f"{key}: qiymat juda uzun yoki noto'g'ri belgilar bor")
        with self._lock:
            text = self.path.read_text(encoding="utf-8-sig") if self.path.is_file() else ""
            self._write(_apply_env(text, changes))

    def ensure_token(self, key: str) -> str:
        """Kalit bo'sh bo'lsa tasodifiy token yaratadi. Qiymatni qaytaradi."""
        current = self.values().get(key, "")
        if current:
            return current
        token = secrets.token_urlsafe(18)
        self.update({key: token})
        return token

    def _write(self, text: str) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        restrict(self.path)


def restrict(path: Path) -> None:
    """Faqat egasi o'qiy olsin (Linux). Windows'da ruxsatlarni o'rnatuvchi (icacls) beradi."""
    import os

    if os.name == "posix":
        os.chmod(path, 0o600)


def _apply_env(text: str, changes: Mapping[str, str]) -> str:
    pending = dict(changes)
    lines = []
    for line in text.splitlines():
        key = line.strip().removeprefix("export ").partition("=")[0].strip()
        if key in pending and "=" in line and not line.lstrip().startswith("#"):
            lines.append(f"{key}={pending.pop(key)}")
        else:
            lines.append(line)
    lines += [f"{key}={value}" for key, value in pending.items()]
    return "\n".join(lines) + "\n"


class ConfigFile:
    """config.yaml — `${...}` havolalari bilan "xom" ko'rinishda o'qiladi va yoziladi."""

    def __init__(self, path: Path, env_file: EnvFile) -> None:
        self.path = path
        self.env_file = env_file
        self._lock = threading.Lock()

    @property
    def base(self) -> Path:
        return self.path.parent.resolve()

    def exists(self) -> bool:
        return self.path.is_file()

    def read_raw(self) -> dict[str, Any]:
        if not self.path.is_file():
            return dict(BASE_CONFIG)
        try:
            data = yaml.safe_load(self.path.read_text(encoding="utf-8"))
        except yaml.YAMLError as exc:
            raise ConfigError(f"config.yaml o'qib bo'lmadi: {exc}") from exc
        if not isinstance(data, Mapping):
            raise ConfigError("config.yaml YAML obyekt bo'lishi kerak")
        return dict(data)

    def env(self) -> dict[str, str]:
        import os

        return {**self.env_file.values(), **os.environ}

    def validate(self, raw: Mapping[str, Any]) -> AppConfig:
        """Xatoni `ConfigError` sifatida qaytaradi. Xona hali yo'q bo'lsa ham tekshirish o'tadi."""
        data = dict(raw)
        if data.get("business", "education") == "education" and not data.get("rooms"):
            data = {**data, "rooms": [_PLACEHOLDER_ROOM]}
        shop = data.get("shop")
        if data.get("business") == "shop" and isinstance(shop, Mapping) and not shop.get("cameras"):
            data = {**data, "shop": {**shop, "cameras": [_PLACEHOLDER_CAMERA]}}
        return parse_config(data, self.base, self.env())

    def load(self) -> AppConfig | None:
        """Ishlaydigan (xonasi bor) config yoki None."""
        raw = self.read_raw()
        if not raw.get("rooms") and raw.get("business", "education") == "education":
            return None
        shop = raw.get("shop")
        if raw.get("business") == "shop" and not (isinstance(shop, Mapping) and shop.get("cameras")):
            return None
        return parse_config(raw, self.base, self.env())

    def load_or_none(self) -> AppConfig | None:
        try:
            return self.load()
        except ConfigError:
            return None

    def save(self, raw: Mapping[str, Any]) -> None:
        self.validate(raw)
        text = yaml.safe_dump(dict(raw), allow_unicode=True, sort_keys=False, default_flow_style=None)
        header = "# Kamerachi sozlamalari. Boshqaruv paneli orqali o'zgartirish tavsiya etiladi.\n"
        with self._lock:
            if self.path.is_file():
                shutil.copyfile(self.path, self.path.with_name(self.path.name + ".bak"))
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("w", encoding="utf-8", newline="\n") as fh:
                fh.write(header + text)


def safe_config_error(exc: Exception) -> str:
    return str(exc) if isinstance(exc, ConfigError) else "Sozlamani o'qib bo'lmadi"
