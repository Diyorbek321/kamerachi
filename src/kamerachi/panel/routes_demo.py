"""Panel: sotuv demosi — ssenariy tugmalari (Telegram ulangan bo'lsa telefonga ham yuboriladi)."""

from __future__ import annotations

import base64
import logging
from datetime import datetime
from typing import Any

from fastapi import FastAPI

from ..config import AppConfig
from ..i18n import use_language
from ..storage import Storage
from .context import PanelContext, envelope, fail

logger = logging.getLogger("kamerachi.panel")


def is_demo(raw: dict[str, Any]) -> bool:
    return raw.get("demo") is True


def send_to_telegram(config: AppConfig, text: str, photo: bytes | None, clip: bytes | None) -> None:
    from ..report import chunk_message
    from ..telegram import send_animation, send_message, send_photo

    telegram = config.telegram
    assert telegram is not None
    if clip is not None:
        send_animation(telegram.bot_token, telegram.chat_id, clip, text)
    elif photo is not None:
        send_photo(telegram.bot_token, telegram.chat_id, photo, text)
    else:
        for chunk in chunk_message(text):
            send_message(telegram.bot_token, telegram.chat_id, chunk)


def mount_demo(app: FastAPI, ctx: PanelContext) -> None:
    from ..demo.scenario import SCENARIOS, build

    @app.get("/api/demo")
    def state() -> dict[str, Any]:
        raw = ctx.raw()
        if not is_demo(raw):
            return envelope({"demo": False})
        config = ctx.config()
        return envelope({
            "demo": True,
            "telegram": config.telegram is not None,
            "scenarios": [{"id": key, "title": title} for key, title in SCENARIOS.items()],
        })

    @app.post("/api/demo-reset")
    def reset() -> dict[str, Any]:
        """Demoni asl holiga qaytarish (bugungi sanaga, Telegram sozlamasi saqlanadi)."""
        raw = ctx.raw()
        if not is_demo(raw):
            raise fail(404, "Demo rejimi emas")
        from ..demo.setup import create_demo

        shop = raw.get("shop") if isinstance(raw.get("shop"), dict) else {}
        config = ctx.config()
        try:
            create_demo(ctx.config_file.path.parent, str(shop.get("sector", "restaurant")), datetime.now(config.tz), reset=True)
        except ValueError as exc:
            raise fail(409, str(exc)) from exc
        ctx.snapshots.clear()
        return envelope({"reset": True})

    @app.post("/api/demo/{scenario}")
    def run(scenario: str) -> dict[str, Any]:
        if not is_demo(ctx.raw()):
            raise fail(404, "Demo rejimi emas")
        if scenario not in SCENARIOS:
            raise fail(404, "Noma'lum ssenariy")
        config = ctx.config()
        if config.telegram is not None:
            use_language(config.telegram.language)  # shu so'rov oqimi uchun; panel matni o'zbekcha qoladi
        try:
            with Storage(config.database) as storage:
                message = build(config, storage, scenario, datetime.now(config.tz))
        except (ValueError, RuntimeError) as exc:  # demo zonalari panelda o'zgartirilgan
            logger.warning("Demo ssenariy: %s", exc)
            raise fail(409, "Demo kameralari yoki zonalari o'zgartirilgan — \"Demoni tiklash\" tugmasini bosing") from exc
        sent, error = False, None
        if config.telegram is not None:
            try:
                (ctx.send_demo or send_to_telegram)(config, message.text, message.photo, message.clip)
                sent = True
            except Exception:  # noqa: BLE001 — demo ko'rsatilsin, xato foydalanuvchiga matn bilan
                logger.exception("Demo xabarini Telegram'ga yuborib bo'lmadi")
                error = "Telegram'ga yuborib bo'lmadi: bot token va chat id ni tekshiring (Sozlamalar)"
        media = message.clip or message.photo
        return envelope({
            "text": message.text,
            "image": None if media is None else
            f"data:{'image/gif' if message.clip else 'image/jpeg'};base64,{base64.b64encode(media).decode()}",
            "sent": sent, "error": error,
        })
