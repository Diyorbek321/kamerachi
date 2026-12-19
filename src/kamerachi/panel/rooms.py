"""Xona/kamera yozuvlari: kamera manzilini qurish va ajratish, config `rooms:` ro'yxatini o'zgartirish.

Barcha funksiyalar sof: kirgan ma'lumotni o'zgartirmaydi, yangi nusxa qaytaradi.
Parol config.yaml'ga yozilmaydi — URL ichida `${CAM_<ID>_PASSWORD}`, qiymati esa .env'da.
"""

from __future__ import annotations

import re
import secrets
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal
from urllib.parse import quote

CameraKind = Literal["rtsp", "snapshot", "custom"]

ROOM_ID = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")
_RTSP = re.compile(
    r"^rtsp://(?P<user>[^:@/]*):(?P<pw>\$\{[A-Z0-9_]+(?::-[^}]*)?\}|[^@]*)@(?P<host>[^:/]+)"
    r"(?::(?P<port>\d+))?/Streaming/Channels/(?P<stream>\d+)/?$",
    re.IGNORECASE,
)
_SNAPSHOT = re.compile(
    r"^http://(?P<user>[^:@/]*):(?P<pw>\$\{[A-Z0-9_]+(?::-[^}]*)?\}|[^@]*)@(?P<host>[^:/]+)"
    r"(?::(?P<port>\d+))?/ISAPI/Streaming/channels/(?P<stream>\d+)/picture$",
    re.IGNORECASE,
)
_ENV_REF = re.compile(r"^\$\{(?P<name>CAM_[A-Z0-9_]*PASSWORD)\}$")
_ANY_REF = re.compile(r"\$\{([^}]*)\}")
_ALLOWED_REF = re.compile(r"^CAM_[A-Z0-9_]*PASSWORD$")
_CUSTOM_SCHEMES = ("rtsp://", "rtsps://", "http://", "https://")
_HOST = re.compile(r"^[A-Za-z0-9.-]{1,253}$")
_USER = re.compile(r"^[A-Za-z0-9._-]{1,64}$")

DEFAULT_ZONE: tuple[tuple[float, float], ...] = ((0.1, 0.1), (0.9, 0.1), (0.9, 0.6), (0.1, 0.6))


class RoomError(ValueError):
    """Xona ma'lumoti noto'g'ri (foydalanuvchiga ko'rsatiladigan xabar)."""


@dataclass(frozen=True)
class CameraAddress:
    kind: CameraKind
    host: str = ""
    user: str = "admin"
    port: int = 554
    stream_id: int = 101
    password_var: str = ""  # .env dagi o'zgaruvchi nomi
    raw: str = ""  # kind == "custom" bo'lsa — to'liq manzil


def password_var(room_id: str) -> str:
    return f"CAM_{re.sub(r'[^A-Z0-9]', '_', room_id.upper())}_PASSWORD"


def validate_address(address: CameraAddress) -> None:
    if address.kind == "custom":
        validate_custom_url(address.raw)
        return
    if not _HOST.match(address.host):
        raise RoomError("Kamera IP manzili noto'g'ri")
    if not _USER.match(address.user):
        raise RoomError("Login faqat lotin harf, raqam, . _ - bo'lishi mumkin")
    if not 1 <= address.port <= 65535:
        raise RoomError("Port 1..65535 oralig'ida bo'lishi kerak")
    if not 1 <= address.stream_id <= 99999:
        raise RoomError("Kanal raqami noto'g'ri (masalan 101)")


def validate_custom_url(url: str) -> None:
    """Qo'lda manzil: faqat kamera protokollari; faqat CAM_..._PASSWORD havolasi (boshqa sirlar chiqib ketmasin)."""
    url = url.strip()
    if not url:
        raise RoomError("Kamera manzili bo'sh")
    if url.isdigit() and len(url) <= 2:  # sinov uchun veb-kamera raqami
        return
    if not url.lower().startswith(_CUSTOM_SCHEMES) or any(ch in url for ch in " |\r\n\t\\"):
        raise RoomError("Manzil rtsp://, http:// yoki https:// bilan boshlanishi kerak")
    for name in _ANY_REF.findall(url):
        if not _ALLOWED_REF.match(name):
            raise RoomError("Manzilda faqat ${CAM_..._PASSWORD} havolasi bo'lishi mumkin")


def build_url(address: CameraAddress) -> str:
    """config.yaml uchun manzil: parol o'rnida `${...}` havola."""
    validate_address(address)
    if address.kind == "custom":
        return address.raw.strip()
    secret = f"${{{address.password_var}}}"
    if address.kind == "snapshot":
        port = "" if address.port in (80, 554) else f":{address.port}"
        return (
            f"http://{address.user}:{secret}@{address.host}{port}"
            f"/ISAPI/Streaming/channels/{address.stream_id}/picture"
        )
    return f"rtsp://{address.user}:{secret}@{address.host}:{address.port}/Streaming/Channels/{address.stream_id}"


def live_url(address: CameraAddress, password: str) -> str:
    """Tekshirish uchun haqiqiy parol bilan manzil (logga yozilmaydi). Parol URL-kodlanadi."""
    validate_address(address)
    if address.kind == "custom":
        return address.raw.strip()
    user, secret = quote(address.user, safe=""), quote(password, safe="")
    if address.kind == "snapshot":
        port = "" if address.port in (80, 554) else f":{address.port}"
        return f"http://{user}:{secret}@{address.host}{port}/ISAPI/Streaming/channels/{address.stream_id}/picture"
    return f"rtsp://{user}:{secret}@{address.host}:{address.port}/Streaming/Channels/{address.stream_id}"


def parse_url(url: str) -> CameraAddress:
    """config.yaml'dagi manzildan forma maydonlari. Tanilmasa — "custom"."""
    for kind, pattern in (("rtsp", _RTSP), ("snapshot", _SNAPSHOT)):
        match = pattern.match(url.strip())
        if not match:
            continue
        ref = _ENV_REF.match(match["pw"])
        default_port = 554 if kind == "rtsp" else 80
        return CameraAddress(
            kind=kind,  # type: ignore[arg-type]
            host=match["host"],
            user=match["user"],
            port=int(match["port"] or default_port),
            stream_id=int(match["stream"]),
            password_var=ref["name"] if ref else "",
        )
    return CameraAddress(kind="custom", raw=url)


def _rooms(raw: Mapping[str, Any]) -> list[dict[str, Any]]:
    rooms = raw.get("rooms") or []
    if not isinstance(rooms, list):
        raise RoomError("config.yaml: rooms ro'yxat bo'lishi kerak")
    return [dict(room) for room in rooms if isinstance(room, Mapping)]


def list_rooms(raw: Mapping[str, Any]) -> tuple[dict[str, Any], ...]:
    return tuple(_rooms(raw))


def validate_zone(zone: Sequence[Sequence[float]]) -> tuple[tuple[float, float], ...]:
    try:
        points = tuple((round(float(x), 4), round(float(y), 4)) for x, y in zone)
    except (TypeError, ValueError) as exc:
        raise RoomError("Zona nuqtalari noto'g'ri") from exc
    if not 3 <= len(points) <= 32:
        raise RoomError("Zona 3 dan 32 tagacha nuqtadan iborat bo'lishi kerak")
    if any(not (0 <= x <= 1 and 0 <= y <= 1) for x, y in points):
        raise RoomError("Zona kadr ichida bo'lishi kerak")
    return points


def upsert_room(
    raw: Mapping[str, Any],
    room_id: str,
    name: str,
    camera_url: str,
    old_id: str | None = None,
) -> dict[str, Any]:
    """Yangi xona qo'shadi yoki `old_id` xonani yangilaydi (zona va agent token saqlanadi)."""
    room_id, name = room_id.strip(), name.strip()
    if not ROOM_ID.match(room_id):
        raise RoomError("Xona id: kichik lotin harf, raqam, - yoki _ (masalan f2-201), 32 belgigacha")
    if not 1 <= len(name) <= 64:
        raise RoomError("Xona nomi 1–64 belgi bo'lishi kerak")
    if "$" in name or any(ord(ch) < 32 for ch in name):
        raise RoomError("Xona nomida $ va boshqaruv belgilari bo'lmasin")
    rooms = _rooms(raw)
    ids = [room.get("id") for room in rooms]
    if room_id != old_id and room_id in ids:
        raise RoomError(f"'{room_id}' id bilan xona allaqachon bor")
    if old_id is not None and old_id not in ids:
        raise RoomError(f"Xona topilmadi: {old_id}")

    if old_id is None:
        entry = {
            "id": room_id,
            "name": name,
            "camera_url": camera_url,
            "teacher_zone": [list(p) for p in DEFAULT_ZONE],
            "agent_token": secrets.token_urlsafe(18),
        }
        rooms = [*rooms, entry]
    else:
        rooms = [
            {**room, "id": room_id, "name": name, "camera_url": camera_url} if room.get("id") == old_id else room
            for room in rooms
        ]
    return {**raw, "rooms": rooms}


def delete_room(raw: Mapping[str, Any], room_id: str) -> dict[str, Any]:
    rooms = _rooms(raw)
    remaining = [room for room in rooms if room.get("id") != room_id]
    if len(remaining) == len(rooms):
        raise RoomError(f"Xona topilmadi: {room_id}")
    return {**raw, "rooms": remaining}


def set_zone(raw: Mapping[str, Any], room_id: str, zone: Sequence[Sequence[float]]) -> dict[str, Any]:
    points = validate_zone(zone)
    rooms = _rooms(raw)
    if room_id not in [room.get("id") for room in rooms]:
        raise RoomError(f"Xona topilmadi: {room_id}")
    updated = [
        {**room, "teacher_zone": [list(p) for p in points]} if room.get("id") == room_id else room
        for room in rooms
    ]
    return {**raw, "rooms": updated}


def find_room(raw: Mapping[str, Any], room_id: str) -> dict[str, Any]:
    for room in _rooms(raw):
        if room.get("id") == room_id:
            return room
    raise RoomError(f"Xona topilmadi: {room_id}")
