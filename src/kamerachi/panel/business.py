"""Soha va "zona + qoida" rejimi (do'kon, restoran, apteka ...) uchun config o'zgarishlari.

Sof funksiyalar: kirgan ma'lumotni o'zgartirmaydi, yangi nusxa qaytaradi.
O'quv markaz rejimidan boshqa sohaga o'tilganda xonalar o'chirilmaydi (qaytib kelish mumkin).
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any

from ..shop.sectors import EDUCATION, SECTORS, sector
from .rooms import ROOM_ID, RoomError, find_room, validate_zone

DEFAULT_RECT = ((0.1, 0.1), (0.9, 0.1), (0.9, 0.9), (0.1, 0.9))
_TIME = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
ZONE_KINDS = ("post", "queue", "traffic", "door")
MAX_ZONES = 12


def business_of(raw: Mapping[str, Any]) -> str:
    """"education" yoki soha id (shop, restaurant ...)."""
    if raw.get("business", "education") != "shop":
        return "education"
    shop = raw.get("shop") if isinstance(raw.get("shop"), Mapping) else {}
    value = str(shop.get("sector", "shop"))
    return value if value in SECTORS else "shop"


def _shop(raw: Mapping[str, Any]) -> dict[str, Any]:
    shop = raw.get("shop")
    return dict(shop) if isinstance(shop, Mapping) else {}


def _cameras(raw: Mapping[str, Any]) -> list[dict[str, Any]]:
    cameras = _shop(raw).get("cameras") or []
    return [dict(c) for c in cameras if isinstance(c, Mapping)]


def _with_cameras(raw: Mapping[str, Any], cameras: list[dict[str, Any]]) -> dict[str, Any]:
    return {**raw, "shop": {**_shop(raw), "cameras": cameras}}


def set_business(raw: Mapping[str, Any], business: str) -> dict[str, Any]:
    if business == EDUCATION["id"]:
        return {**raw, "business": "education"}
    if business not in SECTORS:
        raise RoomError("Noma'lum soha")
    shop = _shop(raw)
    previous = sector(str(shop.get("sector", "shop")))
    name = shop.get("name")
    if not name or name == previous.title:  # foydalanuvchi o'z nomini bermagan bo'lsa — soha nomi
        name = SECTORS[business].title
    return {
        **raw,
        "business": "shop",
        "shop": {
            "open_at": "09:00", "close_at": "21:00", **shop,
            "sector": business, "name": name, "cameras": shop.get("cameras") or [],
        },
    }


def list_cameras(raw: Mapping[str, Any]) -> tuple[dict[str, Any], ...]:
    return tuple(_cameras(raw))


def find_camera(raw: Mapping[str, Any], camera_id: str) -> dict[str, Any]:
    for camera in _cameras(raw):
        if camera.get("id") == camera_id:
            return camera
    raise RoomError(f"Kamera topilmadi: {camera_id}")


def camera_url(raw: Mapping[str, Any], camera_id: str) -> str:
    """Xona yoki do'kon kamerasi manzili (surat/tekshirish uchun)."""
    try:
        return str(find_room(raw, camera_id).get("camera_url", ""))
    except RoomError:
        return str(find_camera(raw, camera_id).get("camera_url", ""))


def _first_zone(raw: Mapping[str, Any]) -> dict[str, Any]:
    template = sector(business_of(raw)).templates[0]
    return _zone_from_template(template, "z1")


def _zone_from_template(template: Any, zone_id: str) -> dict[str, Any]:
    zone = {
        "id": zone_id, "name": template.name, "kind": template.kind,
        "polygon": [list(p) for p in DEFAULT_RECT], "anchor": template.anchor,
    }
    if template.max_empty_min:
        zone["max_empty_min"] = template.max_empty_min
    if template.max_people:
        zone["max_people"] = template.max_people
    return zone


def upsert_camera(
    raw: Mapping[str, Any], camera_id: str, name: str, url: str, old_id: str | None = None
) -> dict[str, Any]:
    camera_id, name = camera_id.strip(), name.strip()
    if not ROOM_ID.match(camera_id):
        raise RoomError("Kamera id: kichik lotin harf, raqam, - yoki _ (masalan kassa-1)")
    if not 1 <= len(name) <= 64 or "$" in name or any(ord(ch) < 32 for ch in name):
        raise RoomError("Kamera nomi 1–64 belgi, $ belgisisiz bo'lishi kerak")
    cameras = _cameras(raw)
    ids = [c.get("id") for c in cameras]
    if camera_id != old_id and camera_id in ids:
        raise RoomError(f"'{camera_id}' id bilan kamera allaqachon bor")
    if old_id is None:
        cameras = [*cameras, {"id": camera_id, "name": name, "camera_url": url, "zones": [_first_zone(raw)]}]
    elif old_id not in ids:
        raise RoomError(f"Kamera topilmadi: {old_id}")
    else:
        cameras = [
            {**c, "id": camera_id, "name": name, "camera_url": url} if c.get("id") == old_id else c
            for c in cameras
        ]
    return _with_cameras(raw, cameras)


def delete_camera(raw: Mapping[str, Any], camera_id: str) -> dict[str, Any]:
    cameras = _cameras(raw)
    remaining = [c for c in cameras if c.get("id") != camera_id]
    if len(remaining) == len(cameras):
        raise RoomError(f"Kamera topilmadi: {camera_id}")
    return _with_cameras(raw, remaining)


def _clean_zone(zone: Mapping[str, Any], zone_id: str) -> dict[str, Any]:
    name = str(zone.get("name", "")).strip()
    if not 1 <= len(name) <= 64 or "$" in name:
        raise RoomError("Zona nomi 1–64 belgi bo'lishi kerak")
    kind = zone.get("kind")
    if kind not in ZONE_KINDS:
        raise RoomError("Zona turi noto'g'ri")
    anchor = zone.get("anchor", "bottom")
    if anchor not in ("center", "bottom"):
        raise RoomError("Zona nuqtasi noto'g'ri")
    clean: dict[str, Any] = {
        "id": zone_id, "name": name, "kind": kind,
        "polygon": [list(p) for p in validate_zone(zone.get("polygon") or [])], "anchor": anchor,
    }
    if zone.get("identify"):
        clean["identify"] = True
    if kind == "door":
        inward = zone.get("inward", "down")
        if inward not in ("up", "down", "left", "right"):
            raise RoomError("Eshik yo'nalishi noto'g'ri")
        clean["inward"] = inward
    if kind == "post":
        minutes = int(zone.get("max_empty_min") or 5)
        if not 1 <= minutes <= 240:
            raise RoomError("Bo'sh qolish chegarasi 1–240 daqiqa")
        clean["max_empty_min"] = minutes
        serves = zone.get("serves") or []
        if not isinstance(serves, list | tuple) or not all(isinstance(z, str) and z for z in serves):
            raise RoomError("Post xizmat qiladigan navbatlar ro'yxati noto'g'ri")
        if serves:
            clean["serves"] = list(serves)
    if kind == "queue":
        people = int(zone.get("max_people") or 4)
        if not 1 <= people <= 100:
            raise RoomError("Navbat chegarasi 1–100 kishi")
        clean["max_people"] = people
    return clean


def _prune_serves(zones: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """O'chirilgan yoki turi o'zgargan navbatga havola olib tashlanadi — aks holda config yuklanmay qoladi."""
    queues = {z["id"] for z in zones if z["kind"] == "queue"}
    pruned = []
    for zone in zones:
        serves = [q for q in zone.get("serves", []) if q in queues]
        rest = {k: v for k, v in zone.items() if k != "serves"}
        pruned.append({**rest, "serves": serves} if serves else rest)
    return pruned


def set_zones(raw: Mapping[str, Any], camera_id: str, zones: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Kameraning barcha zonalarini almashtiradi. Mavjud zona id saqlanadi (hisobot tarixi uzilmasin)."""
    if not 1 <= len(zones) <= MAX_ZONES:
        raise RoomError(f"Kamerada 1 dan {MAX_ZONES} tagacha zona bo'lishi kerak")
    find_camera(raw, camera_id)
    used = {str(z.get("id")) for z in zones if z.get("id") and ROOM_ID.match(str(z.get("id")))}
    if len(used) != len([z for z in zones if z.get("id")]):
        raise RoomError("Zona id takrorlangan yoki noto'g'ri")
    counter = 1
    cleaned = []
    for zone in zones:
        zone_id = str(zone.get("id") or "")
        if not zone_id:
            while f"z{counter}" in used:
                counter += 1
            zone_id = f"z{counter}"
            used.add(zone_id)
        cleaned.append(_clean_zone(zone, zone_id))
    cleaned = _prune_serves(cleaned)
    cameras = [{**c, "zones": cleaned} if c.get("id") == camera_id else c for c in _cameras(raw)]
    return _with_cameras(raw, cameras)


def set_hours(
    raw: Mapping[str, Any], *, name: str, open_at: str, close_at: str, closed_weekdays: Sequence[int],
    queue_alert_after_min: int, alert_cooldown_min: int,
    alert_photos: bool = True, after_hours_alert: bool = True, after_hours_grace_min: int = 30,
    alert_clips: bool = True,
) -> dict[str, Any]:
    name = name.strip()
    if not 1 <= len(name) <= 80 or "$" in name:
        raise RoomError("Biznes nomi 1–80 belgi bo'lishi kerak")
    if not (_TIME.match(open_at) and _TIME.match(close_at)) or open_at >= close_at:
        raise RoomError("Ish vaqti noto'g'ri: ochilish yopilishdan oldin bo'lsin")
    days = sorted({int(d) for d in closed_weekdays})
    if any(not 1 <= d <= 7 for d in days):
        raise RoomError("Dam olish kunlari 1..7")
    shop = {
        **_shop(raw), "name": name, "open_at": open_at, "close_at": close_at, "closed_weekdays": days,
        "queue_alert_after_min": queue_alert_after_min, "alert_cooldown_min": alert_cooldown_min,
        "alert_photos": bool(alert_photos), "alert_clips": bool(alert_clips),
        "after_hours_alert": bool(after_hours_alert),
        "after_hours_grace_min": int(after_hours_grace_min),
    }
    return {**raw, "shop": shop}


def catalog() -> list[dict[str, Any]]:
    """Panel uchun sohalar va ularning zona shablonlari."""
    items: list[dict[str, Any]] = [{**EDUCATION, "templates": []}]
    for item in SECTORS.values():
        items.append({
            "id": item.id, "title": item.title, "icon": item.icon,
            "templates": [
                {"name": t.name, "kind": t.kind, "hint": t.hint, "max_empty_min": t.max_empty_min,
                 "max_people": t.max_people, "anchor": t.anchor}
                for t in item.templates
            ],
        })
    return items
