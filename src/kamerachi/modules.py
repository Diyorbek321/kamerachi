"""Modullar: har bir biznes faqat o'ziga kerakli funksiyalarni yoqadi.

Asosiy tahlil (odam aniqlash + zona) doim ishlaydi. Qolgan har bir funksiya —
alohida modul: o'chirilgan modulning modeli xotiraga yuklanmaydi va kadrga
vaqt sarflamaydi. Bu fayl faqat config (YAML lug'ati) bilan ishlaydi:
sof funksiyalar, kirgan ma'lumotni o'zgartirmaydi — yangi nusxa qaytaradi.

Yuklama hisobi TAXMINIY: o'rtacha noutbuk CPU (Intel i5, 4 yadro / 8 oqim)
da o'lchangan qiymatlar asosida. Aniq raqam kamera ruxsati va sahnaga bog'liq.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Literal

Weight = Literal["light", "medium", "heavy"]
Kind = Literal["education", "shop"]

# Asosiy tahlil narxi (doim ishlaydi).
DETECT_MS = 90  # YOLOX-s, 640 px, 4MP kadr (i5-1155G7, 4 oqim: o'lchangan 93 ms)
DECODE_MS_PER_SEC = 60  # bitta kamera oqimini uzluksiz o'qish (H.264, 4MP)
CORE_RAM_MB = 150
CAMERA_RAM_MB = 40
DEFAULT_INTERVAL = 2.0
DEFAULT_DOOR_FPS = 4.0

LIGHT_MAX_PCT = 30
MEDIUM_MAX_PCT = 65


class ModuleError(ValueError):
    """Noma'lum modul yoki noto'g'ri qiymat."""


@dataclass(frozen=True)
class Module:
    id: str
    title: str
    summary: str
    icon: str
    weight: Weight
    businesses: tuple[Kind, ...]
    path: tuple[str, str]  # config bo'limi va kalit
    default: bool  # config'da yozilmagan bo'lsa
    frame_ms: int = 0  # har tahlil qilingan kadrga qo'shimcha vaqt
    ms_per_sec: int = 0  # uzluksiz ish (kadrdan qat'i nazar), har kameraga
    ram_mb: int = 0
    camera_ram_mb: int = 0
    note: str = ""


EDU: tuple[Kind, ...] = ("education",)
SHOP: tuple[Kind, ...] = ("shop",)
BOTH: tuple[Kind, ...] = ("education", "shop")

MODULES: tuple[Module, ...] = (
    Module(
        "zone_focus", "Aniq zona tahlili", "Dars zonasini asl o'lchamda qayta tekshiradi: uzoqdagi o'qituvchi "
        "2–3 marta aniqroq topiladi.", "🎯", "medium", EDU, ("quality", "zone_focus"), False,
        frame_ms=DETECT_MS, note="Detektor har kadrda 2 marta ishlaydi",
    ),
    Module(
        "faces", "Yuzidan tanish", "Zonadagi odam aynan jadvaldagi o'qituvchimi — yuzidan aniqlaydi.",
        "🙂", "medium", EDU, ("faces", "enabled"), False, frame_ms=25, ram_mb=40,
        note="O'qituvchilarni ro'yxatdan o'tkazish kerak",
    ),
    Module(
        "posture", "Tik turish / o'tirish", "O'qituvchi dars davomida qancha tik turib tushuntirdi.",
        "🧍", "medium", EDU, ("posture", "enabled"), False, frame_ms=20, ram_mb=60,
        note="Oyoqlar kadrda ko'rinishi kerak",
    ),
    Module(
        "badge", "Bedjik nazorati", "O'qituvchi gavdasida rangli bedjik/lenta bormi.",
        "🏷", "light", EDU, ("badge", "enabled"), False, frame_ms=2,
        note="Model kerak emas — rang bo'yicha",
    ),
    Module(
        "live", "Jonli monitor", "Brauzerda video ustida odamlar, zona va ismlar.",
        "🎥", "heavy", EDU, ("live", "enabled"), False, ms_per_sec=30, ram_mb=30,
        note="Faqat ochiq turganda kuchli yuklaydi",
    ),
    Module(
        "dashboard", "Rahbar dashboardi", "Rahbar uchun parolli hisobot sahifasi (kunlik + reyting).",
        "📊", "light", EDU, ("dashboard", "enabled"), False, ram_mb=10,
    ),
    Module(
        "alert_photos", "Rasmli ogohlantirish", "Signal bilan birga zona chizilgan kadr rasmi yuboriladi.",
        "🖼", "light", SHOP, ("shop", "alert_photos"), True,
    ),
    Module(
        "alert_clips", "Video klip", "\"Yopiq vaqtda odam\" signaliga oxirgi ~10 soniya klip qo'shiladi.",
        "🎞", "medium", SHOP, ("shop", "alert_clips"), True, ms_per_sec=6, camera_ram_mb=12,
        note="Har kamera uchun 10 soniyalik bufer",
    ),
    Module(
        "waiting", "Mijoz kutyapti", "Kassa bo'sh, navbatda esa mijoz turibdi — 1 daqiqada xabar va "
        "kunlik hisobotda mijoz necha daqiqa kutgani.", "🛎", "light", SHOP, ("shop", "waiting_alert"), True,
        note="Kassa va navbat zonasi bitta kamerada bo'lishi kerak",
    ),
    Module(
        "after_hours", "Yopiq vaqt nazorati", "Ish vaqtidan tashqari kadrda odam ko'rinsa — darhol signal.",
        "🌙", "light", SHOP, ("shop", "after_hours_alert"), True,
    ),
    Module(
        "autoreport", "Avtomatik hisobot", "Har kuni Telegram'ga hisobot, haftalik va oylik solishtirish.",
        "📨", "light", BOTH, ("autoreport", "enabled"), True,
    ),
    Module(
        "blur", "Yuzlarni xiralashtirish", "Telegram rasmlarida mijoz va o'quvchilar yuzi piksellanadi.",
        "🔒", "light", BOTH, ("privacy", "blur_faces"), True, note="Maxfiylik uchun yoqiq qoldiring",
    ),
)

_BY_ID = {module.id: module for module in MODULES}

PRESETS: dict[str, dict[str, Any]] = {
    "minimal": {
        "title": "Minimal", "hint": "Faqat asosiy tahlil — eng yengil",
        "education": ("autoreport", "blur"), "shop": ("autoreport", "blur"),
    },
    "recommended": {
        "title": "Tavsiya", "hint": "Ko'pchilik biznes uchun muvozanat",
        "education": ("autoreport", "blur", "faces", "badge", "dashboard", "zone_focus"),
        "shop": ("autoreport", "blur", "alert_photos", "after_hours", "waiting"),
    },
    "full": {
        "title": "To'liq", "hint": "Hammasi yoqilgan — kuchli kompyuter kerak",
        "education": tuple(m.id for m in MODULES if "education" in m.businesses),
        "shop": tuple(m.id for m in MODULES if "shop" in m.businesses),
    },
}


def business_kind(raw: Mapping[str, Any]) -> Kind:
    return "shop" if raw.get("business") == "shop" else "education"


def _section(raw: Mapping[str, Any], name: str) -> dict[str, Any]:
    value = raw.get(name)
    return dict(value) if isinstance(value, Mapping) else {}


def is_enabled(raw: Mapping[str, Any], module: Module) -> bool:
    section, key = module.path
    return bool(_section(raw, section).get(key, module.default))


def available(raw: Mapping[str, Any]) -> tuple[Module, ...]:
    kind = business_kind(raw)
    return tuple(m for m in MODULES if kind in m.businesses)


def module_states(raw: Mapping[str, Any]) -> list[dict[str, Any]]:
    return [
        {
            "id": m.id, "title": m.title, "summary": m.summary, "icon": m.icon, "weight": m.weight,
            "note": m.note, "enabled": is_enabled(raw, m),
        }
        for m in available(raw)
    ]


def _with_value(raw: Mapping[str, Any], module: Module, value: bool) -> dict[str, Any]:
    section, key = module.path
    current = _section(raw, section)
    updated = {**current, key: value}
    if module.id == "dashboard" and value and not current.get("token"):
        updated["token"] = "${DASHBOARD_TOKEN}"  # panel .env'da tokenni o'zi yaratadi
    return {**raw, section: updated}


def set_modules(raw: Mapping[str, Any], changes: Mapping[str, Any]) -> dict[str, Any]:
    allowed = {m.id for m in available(raw)}
    result = dict(raw)
    for module_id, value in changes.items():
        if module_id not in _BY_ID:
            raise ModuleError(f"Noma'lum modul: {module_id}")
        if module_id not in allowed:
            raise ModuleError(f"«{_BY_ID[module_id].title}» bu soha uchun emas")
        if not isinstance(value, bool):
            raise ModuleError(f"{module_id}: qiymat true yoki false bo'lishi kerak")
        result = _with_value(result, _BY_ID[module_id], value)
    return result


def apply_preset(raw: Mapping[str, Any], preset: str) -> dict[str, Any]:
    if preset not in PRESETS:
        raise ModuleError(f"Noma'lum to'plam: {preset}")
    chosen = set(PRESETS[preset][business_kind(raw)])
    return set_modules(raw, {m.id: m.id in chosen for m in available(raw)})


def _number(value: Any, default: float) -> float:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0 else default


def _camera_rates(raw: Mapping[str, Any]) -> list[float]:
    """Har kamera uchun sekundiga tahlil qilinadigan kadrlar soni."""
    interval = _number(raw.get("sample_interval_sec"), DEFAULT_INTERVAL)
    if business_kind(raw) == "education":
        rooms = raw.get("rooms") or []
        return [1 / interval for _ in rooms]
    shop = _section(raw, "shop")
    door_fps = _number(shop.get("door_fps"), DEFAULT_DOOR_FPS)
    rates = []
    for camera in shop.get("cameras") or []:
        zones = camera.get("zones") if isinstance(camera, Mapping) else None
        has_door = any(isinstance(z, Mapping) and z.get("kind") == "door" for z in zones or [])
        rates.append(max(door_fps, 1 / interval) if has_door else 1 / interval)
    return rates


def _level(pct: float) -> Weight:
    if pct < LIGHT_MAX_PCT:
        return "light"
    return "medium" if pct < MEDIUM_MAX_PCT else "heavy"


def estimate_load(raw: Mapping[str, Any], cores: int) -> dict[str, Any]:
    """Taxminiy CPU (barcha yadrolardan foiz) va RAM. Faqat yoqilgan modullar hisoblanadi."""
    enabled = [m for m in available(raw) if is_enabled(raw, m)]
    frame_ms = DETECT_MS + sum(m.frame_ms for m in enabled)
    steady_ms = DECODE_MS_PER_SEC + sum(m.ms_per_sec for m in enabled)
    rates = _camera_rates(raw)
    busy_ms = sum(steady_ms + frame_ms * rate for rate in rates)
    cpu_pct = busy_ms / (max(1, cores) * 1000) * 100
    ram_mb = (
        CORE_RAM_MB + sum(m.ram_mb for m in enabled)
        + len(rates) * (CAMERA_RAM_MB + sum(m.camera_ram_mb for m in enabled))
    )
    return {
        "cpu_pct": round(cpu_pct, 1),
        "ram_mb": int(ram_mb),
        "cameras": len(rates),
        "cores": cores,
        "frame_ms": frame_ms,
        "level": _level(cpu_pct),
        "enabled": len(enabled),
        "total": len(available(raw)),
    }
