"""O'rnatish ustasi: qaysi qadamlar bajarilgan — config, .env va bazadan avtomatik aniqlanadi (sof funksiya).

Kamerachi mijoz joyida shu ro'yxat bo'yicha yuradi: hech narsa esdan chiqmaydi.
"""

from __future__ import annotations

import json
import time
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from ..shop.sectors import SECTORS
from .business import DEFAULT_RECT, business_of
from .rooms import DEFAULT_ZONE


@dataclass(frozen=True)
class Step:
    id: str
    title: str
    hint: str
    done: bool
    tab: str  # bajarish uchun ochiladigan bo'lim
    optional: bool = False


@dataclass(frozen=True)
class Facts:
    """Config'dan tashqari holat (baza, xizmat, sinov belgisi)."""
    staff: int = 0
    lessons: int = 0
    service_running: bool = False
    telegram_tested: bool = False


def _same(polygon: Any, default: Any) -> bool:
    try:
        return [[round(float(x), 4), round(float(y), 4)] for x, y in polygon] == [list(p) for p in default]
    except (TypeError, ValueError):
        return False


def _list(raw: Mapping[str, Any], *path: str) -> list[dict[str, Any]]:
    node: Any = raw
    for key in path:
        node = node.get(key) if isinstance(node, Mapping) else None
    return [dict(x) for x in node or [] if isinstance(x, Mapping)]


def steps(raw: Mapping[str, Any], env: Mapping[str, str], facts: Facts) -> tuple[Step, ...]:
    business = business_of(raw)
    telegram = bool(env.get("TELEGRAM_BOT_TOKEN") and env.get("TELEGRAM_CHAT_ID"))
    common_tail = (
        Step("telegram", "Telegram ulash", "Bot token va chat id (mijoz guruhi) — Sozlamalar → Telegram hisobot",
             telegram, "settings"),
        Step("test", "Sinov xabari", "\"Telegram'ni sinash\" tugmasi — xabar mijoz telefoniga kelganini ko'ring",
             facts.telegram_tested, "settings"),
        Step("service", "Kuzatuvni yoqish", "Umumiy → \"Yoqish\". Kompyuter qayta yonganda o'zi ishga tushadi",
             facts.service_running, "overview"),
    )
    if business == "education":
        rooms = _list(raw, "rooms")
        return (
            Step("sector", "Soha tanlash", "O'quv markaz", "business" in raw, "overview"),
            Step("camera", "Kamera qo'shish", "Kameralar → Tarmoqdan qidirish yoki + Kamera qo'shish",
                 bool(rooms), "cameras"),
            Step("zones", "Dars zonasini chizish", "Har xonada doska oldidagi joy (o'qituvchi turadigan)",
                 bool(rooms) and not any(_same(r.get("teacher_zone"), DEFAULT_ZONE) for r in rooms), "cameras"),
            Step("staff", "O'qituvchilarni qo'shish", "Fotosidan yuzini ro'yxatdan o'tkazish (yozma rozilik bilan)",
                 facts.staff > 0, "teachers"),
            Step("schedule", "Dars jadvali", "Qaysi xonada kim, qachon dars o'tadi", facts.lessons > 0, "schedule"),
            *common_tail,
        )
    shop = raw.get("shop") if isinstance(raw.get("shop"), Mapping) else {}
    cameras = _list(raw, "shop", "cameras")
    zones = [z for c in cameras for z in _list(c, "zones")]
    title = SECTORS[business].title
    identify = any(z.get("identify") for z in zones)
    return (
        Step("sector", "Soha tanlash", f"Tanlangan: {title}", True, "overview"),
        Step("hours", "Nom va ish vaqti", "Ish vaqti → biznes nomi, ochilish/yopilish, dam olish kunlari",
             bool(shop.get("name")) and shop.get("name") != title, "schedule"),
        Step("camera", "Kamera qo'shish", "Kameralar → Tarmoqdan qidirish yoki + Kamera qo'shish", bool(cameras), "cameras"),
        Step("zones", "Zonalarni chizish", "Har kamerada: kassa/post, navbat, eshik — rasm ustida chegarasi",
             bool(zones) and not any(_same(z.get("polygon"), DEFAULT_RECT) for z in zones), "cameras"),
        Step("staff", "Xodimlarni qo'shish", "Faqat \"yuzidan tanish\" yoqilgan zona bo'lsa (yozma rozilik bilan)",
             not identify or facts.staff > 0, "teachers", optional=not identify),
        *common_tail,
    )


def progress(items: tuple[Step, ...]) -> dict[str, Any]:
    required = [s for s in items if not s.optional]
    return {
        "steps": [asdict(s) for s in items],
        "done": sum(1 for s in required if s.done),
        "total": len(required),
        "complete": all(s.done for s in required),
    }


# --- "sinov xabari yuborildi" belgisi (config'da emas — panel holati) ---


def mark_tested(path: Path, clock: float | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"telegram_test": clock if clock is not None else time.time()}), encoding="utf-8")


def was_tested(path: Path) -> bool:
    try:
        return bool(json.loads(path.read_text(encoding="utf-8")).get("telegram_test"))
    except (OSError, ValueError, AttributeError):
        return False
