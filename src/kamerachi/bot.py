"""Telegram buyruqlari: /hozir, /bugun, /yordam.

Xavfsizlik: faqat `telegram.chat_id` dagi chatdan kelgan buyruqqa javob beriladi —
bot tokenini bilgan begona odam ham kameralarni ko'ra olmaydi. Boshqa chatlar jim e'tiborsiz.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass

import httpx

from .i18n import tr
from .telegram import TelegramError, get_updates

logger = logging.getLogger("kamerachi.bot")

POLL_TIMEOUT_SEC = 25
COMMAND_COOLDOWN_SEC = 10.0
MAX_BACKOFF_SEC = 60.0

HELP = (
    "Kamerachi buyruqlari:\n"
    "/hozir — kameralar holati va hozirgi kadr\n"
    "/bugun — bugungi hisobot (hozirgacha)\n"
    "/hafta — oxirgi 7 kun (o'tgan hafta bilan solishtirish)\n"
    "/oy — joriy oy (hozirgacha)\n"
    "/yordam — shu ro'yxat"
)
# Inglizcha nomlar ham ishlaydi (ruscha matnda shular ko'rsatiladi: /now, /today ...)
ALIASES = {"now": "hozir", "today": "bugun", "week": "hafta", "month": "oy", "help": "yordam", "start": "yordam"}


def help_text() -> str:
    return tr(HELP)


@dataclass(frozen=True)
class Reply:
    text: str
    photo: bytes | None = None


Handler = Callable[[], Sequence[Reply]]
Send = Callable[[str, bytes | None], None]


def parse_command(message: dict, chat_id: str) -> str | None:
    """Ruxsat etilgan chatdagi buyruq nomi (`/hozir@KamerachiBot` → "hozir") yoki None."""
    chat = message.get("chat") if isinstance(message.get("chat"), dict) else {}
    if str(chat.get("id")) != str(chat_id):
        return None
    text = message.get("text")
    if not isinstance(text, str) or not text.startswith("/"):
        return None
    return text.split()[0][1:].split("@")[0].lower()


class CommandBot:
    def __init__(self, chat_id: str, handlers: dict[str, Handler], send: Send,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self._chat_id = chat_id
        self._handlers = {"yordam": lambda: [Reply(help_text())], **handlers}
        self._send = send
        self._clock = clock
        self._last: dict[str, float] = {}

    def handle(self, update: dict) -> None:
        message = update.get("message")
        if not isinstance(message, dict):
            return
        command = parse_command(message, self._chat_id)
        if command is None:
            return
        command = ALIASES.get(command, command)
        handler = self._handlers.get(command)
        if handler is None:
            self._send(tr("Noma'lum buyruq: /{command}", command=command) + f"\n\n{help_text()}", None)
            return
        now = self._clock()
        if now - self._last.get(command, float("-inf")) < COMMAND_COOLDOWN_SEC:
            return  # tez-tez bosilsa (yoki ikki marta) — kamera/baza ortiqcha yuklanmasin
        self._last[command] = now
        logger.info("Telegram buyrug'i: /%s", command)
        try:
            replies = handler()
        except Exception:
            logger.exception("/%s buyrug'ini bajarib bo'lmadi", command)
            self._send(tr("Xatolik: buyruqni bajarib bo'lmadi. Logni ko'ring."), None)
            return
        for reply in replies:
            try:
                self._send(reply.text, reply.photo)
            except Exception:
                logger.exception("Javobni yuborib bo'lmadi")


def run_bot(bot_token: str, bot: CommandBot, stop: threading.Event,
            client: httpx.Client | None = None) -> None:
    """Uzun so'rov sikli. Ishga tushishdan oldingi eski buyruqlar bajarilmaydi."""
    http = client or httpx.Client(timeout=POLL_TIMEOUT_SEC + 10)
    offset: int | None = -1  # -1: faqat eng oxirgisi — undan oldingilari tashlanadi
    backoff = 1.0
    skip_old = True
    try:
        while not stop.is_set():
            try:
                updates = get_updates(bot_token, offset, 0 if skip_old else POLL_TIMEOUT_SEC, http)
            except TelegramError as exc:
                logger.warning("Telegram buyruqlari: %s (%.0f s dan keyin qayta)", exc, backoff)
                stop.wait(backoff)
                backoff = min(backoff * 2, MAX_BACKOFF_SEC)
                continue
            backoff = 1.0
            for update in updates:
                update_id = update.get("update_id")
                if isinstance(update_id, int):
                    offset = update_id + 1
                if not skip_old:
                    bot.handle(update)
            skip_old = False
    finally:
        if client is None:
            http.close()
