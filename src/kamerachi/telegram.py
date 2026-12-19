"""Telegram'ga xabar yuborish."""

from __future__ import annotations

import httpx

from .report import chunk_message


PHOTO_CAPTION_LIMIT = 1024


class TelegramError(RuntimeError):
    """Telegram xabarni qabul qilmadi."""


def send_message(
    bot_token: str, chat_id: str, text: str, client: httpx.Client | None = None
) -> None:
    owned = client is None
    http = client or httpx.Client(timeout=15)
    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    try:
        for chunk in chunk_message(text):
            try:
                response = http.post(
                    url, json={"chat_id": chat_id, "text": chunk, "disable_web_page_preview": True}
                )
            except httpx.HTTPError as exc:
                # Xato matnida URL (token bilan) bo'lishi mumkin — faqat turini ko'rsatamiz.
                raise TelegramError(f"Telegram'ga ulanib bo'lmadi: {type(exc).__name__}") from None
            body = _json_body(response)
            if response.status_code != 200 or not body.get("ok"):
                description = body.get("description", "noma'lum xato")
                raise TelegramError(f"Telegram xatosi ({response.status_code}): {description}")
    finally:
        if owned:
            http.close()


def send_photo(
    bot_token: str, chat_id: str, photo: bytes, caption: str, client: httpx.Client | None = None
) -> None:
    owned = client is None
    http = client or httpx.Client(timeout=30)
    url = f"https://api.telegram.org/bot{bot_token}/sendPhoto"
    try:
        try:
            response = http.post(
                url,
                data={"chat_id": chat_id, "caption": caption[:PHOTO_CAPTION_LIMIT]},
                files={"photo": ("kamerachi.jpg", photo, "image/jpeg")},
            )
        except httpx.HTTPError as exc:
            raise TelegramError(f"Telegram'ga ulanib bo'lmadi: {type(exc).__name__}") from None
        body = _json_body(response)
        if response.status_code != 200 or not body.get("ok"):
            raise TelegramError(f"Telegram xatosi ({response.status_code}): {body.get('description', 'noma`lum xato')}")
    finally:
        if owned:
            http.close()


def send_animation(
    bot_token: str, chat_id: str, gif: bytes, caption: str, client: httpx.Client | None = None
) -> None:
    """GIF → Telegram uni ovozsiz videoga aylantirib, telefonda o'z-o'zidan o'ynaydi."""
    owned = client is None
    http = client or httpx.Client(timeout=60)
    url = f"https://api.telegram.org/bot{bot_token}/sendAnimation"
    try:
        try:
            response = http.post(
                url,
                data={"chat_id": chat_id, "caption": caption[:PHOTO_CAPTION_LIMIT]},
                files={"animation": ("kamerachi.gif", gif, "image/gif")},
            )
        except httpx.HTTPError as exc:
            raise TelegramError(f"Telegram'ga ulanib bo'lmadi: {type(exc).__name__}") from None
        body = _json_body(response)
        if response.status_code != 200 or not body.get("ok"):
            raise TelegramError(f"Telegram xatosi ({response.status_code}): {body.get('description', 'noma`lum xato')}")
    finally:
        if owned:
            http.close()


def get_updates(
    bot_token: str, offset: int | None, timeout: int, client: httpx.Client
) -> list[dict]:
    """Uzun so'rov (long polling). Faqat oddiy xabarlar."""
    params: dict[str, object] = {"timeout": timeout, "allowed_updates": '["message"]'}
    if offset is not None:
        params["offset"] = offset
    try:
        response = client.get(f"https://api.telegram.org/bot{bot_token}/getUpdates", params=params)
    except httpx.HTTPError as exc:
        raise TelegramError(f"Telegram'ga ulanib bo'lmadi: {type(exc).__name__}") from None
    body = _json_body(response)
    if response.status_code != 200 or not body.get("ok"):
        raise TelegramError(f"Telegram xatosi ({response.status_code}): {body.get('description', 'noma`lum xato')}")
    result = body.get("result")
    return [item for item in result if isinstance(item, dict)] if isinstance(result, list) else []


def _json_body(response: httpx.Response) -> dict:
    try:
        body = response.json()
    except ValueError:
        return {}
    return body if isinstance(body, dict) else {}
