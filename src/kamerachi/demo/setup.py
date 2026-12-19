"""`kamerachi demo` uchun alohida papka: config (demo: true), parol, to'ldirilgan baza."""

from __future__ import annotations

import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

from ..config import load_config
from ..panel.auth import PasswordStore
from ..shop.sectors import SECTORS, sector
from ..storage import Storage
from .scene import DOOR_ZONE, HALL_ZONE, POST_ZONE, QUEUE_ZONE
from .seed import seed

DEMO_PASSWORD = "demo1234"  # faqat shu kompyuterda (127.0.0.1) ochiladigan demo — maxfiy emas
MARKER = "demo: true"


def _zone(zone_id: str, name: str, kind: str, polygon: Any, **extra: Any) -> dict[str, Any]:
    return {"id": zone_id, "name": name, "kind": kind, "polygon": [list(p) for p in polygon], **extra}


def demo_raw(sector_id: str) -> dict[str, Any]:
    item = sector(sector_id)
    names = {t.kind: t.name for t in reversed(item.templates)}  # birinchi uchragan shablon nomi
    post = next(t for t in item.templates if t.kind == "post")
    return {
        "demo": True,
        "business": "shop",
        "timezone": "Asia/Tashkent",
        "database": "data/kamerachi.db",
        "dashboard": {"enabled": False},
        "autoreport": {"enabled": False},
        "telegram": {"bot_token": "${TELEGRAM_BOT_TOKEN:-}", "chat_id": "${TELEGRAM_CHAT_ID:-}"},
        "shop": {
            "sector": item.id, "name": f"{item.title} (demo)", "open_at": "09:00", "close_at": "21:00",
            "closed_weekdays": [],
            "cameras": [
                {"id": "kassa", "name": f"{post.name} kamerasi", "camera_url": "demo://kassa", "zones": [
                    _zone("z1", post.name, "post", POST_ZONE, anchor="center", identify=True,
                          max_empty_min=post.max_empty_min or 5),
                    _zone("z2", names.get("queue", "Navbat"), "queue", QUEUE_ZONE, max_people=4),
                ]},
                {"id": "zal", "name": "Zal kamerasi", "camera_url": "demo://zal", "zones": [
                    _zone("z1", names.get("traffic", "Zal"), "traffic", HALL_ZONE),
                ]},
                {"id": "eshik", "name": "Kirish kamerasi", "camera_url": "demo://eshik", "zones": [
                    _zone("z1", names.get("door", "Kirish"), "door", DOOR_ZONE, inward="down"),
                ]},
            ],
        },
    }


def is_demo_dir(root: Path) -> bool:
    config = root / "config.yaml"
    return config.is_file() and MARKER in config.read_text(encoding="utf-8")


def _kept_settings(root: Path) -> tuple[str, dict[str, Any]]:
    """Qayta yaratishda demo Telegram sozlamasi (token .env da, til config'da) saqlanadi."""
    env = root / ".env"
    try:
        raw = yaml.safe_load((root / "config.yaml").read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        raw = {}
    telegram = raw.get("telegram") if isinstance(raw.get("telegram"), dict) else {}
    kept = {k: telegram[k] for k in ("language", "commands") if k in telegram}
    return (env.read_text(encoding="utf-8") if env.is_file() else ""), kept


def create_demo(root: Path, sector_id: str, now: datetime, reset: bool = False) -> Path:
    """Demo papkasini yaratadi (bor bo'lsa — tegmaydi, `reset` bilan qayta yaratadi). config.yaml yo'lini qaytaradi."""
    if sector_id not in SECTORS:
        raise ValueError(f"Noma'lum soha: {sector_id}. Mavjud: {', '.join(SECTORS)}")
    config_path = root / "config.yaml"
    if root.exists() and any(root.iterdir()):
        if not is_demo_dir(root):
            raise ValueError(f"{root} — demo papkasi emas (ichida boshqa fayllar bor). Boshqa --dir tanlang.")
        if not reset:
            return config_path
        kept_env, kept_telegram = _kept_settings(root)
        shutil.rmtree(root)
    else:
        kept_env, kept_telegram = "", {}
    (root / "data").mkdir(parents=True)
    raw = demo_raw(sector_id)
    raw["telegram"] = {**raw["telegram"], **kept_telegram}
    config_path.write_text("# Kamerachi DEMO — sun'iy ma'lumot, real kamera yo'q\n"
                           + yaml.safe_dump(raw, allow_unicode=True, sort_keys=False), encoding="utf-8")
    (root / ".env").write_text(kept_env, encoding="utf-8")
    PasswordStore(root / "data" / "panel_auth.json").set_password(DEMO_PASSWORD)
    config = load_config(config_path, env={})
    with Storage(config.database) as storage:
        seed(config, storage, now.astimezone(config.tz))
    return config_path
