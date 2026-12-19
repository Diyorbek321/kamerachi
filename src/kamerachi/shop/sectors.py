"""Soha shablonlari: bitta "zona + qoida" mexanizmi turli bizneslarga moslashadi.

Tahlil hamma sohada bir xil (post — joyida odam bo'lishi kerak, queue — navbat, traffic —
gavjumlik). Sohadan faqat so'zlar va tayyor zona shablonlari farq qiladi.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

SectorId = Literal["shop", "pharmacy", "restaurant", "autoservice", "clinic", "warehouse"]
ZoneKindName = Literal["post", "queue", "traffic", "door"]


@dataclass(frozen=True)
class ZoneTemplate:
    name: str
    kind: ZoneKindName
    hint: str
    max_empty_min: int | None = None
    max_people: int | None = None
    anchor: Literal["center", "bottom"] = "bottom"


@dataclass(frozen=True)
class Sector:
    id: str
    title: str
    icon: str
    worker: str  # hisobot va xabarlarda: "xodim", "kassir", "usta" ...
    present_label: str  # post zonasi hisobotda: "Xodim joyida"
    templates: tuple[ZoneTemplate, ...]


_DOOR = ZoneTemplate("Kirish", "door", "Eshik: necha kishi kirdi/chiqdi (anonim). Kamera eshikka yaqin, tepadan-yondan")
_QUEUE = ZoneTemplate("Navbat", "queue", "Navbat turadigan joy — uzayib ketsa xabar", max_people=4)

SECTORS: dict[str, Sector] = {
    "shop": Sector(
        "shop", "Do'kon / market", "🛒", "kassir", "Kassir joyida",
        (
            ZoneTemplate("Kassa", "post", "Kassir turadigan joy — bo'sh qolsa xabar", max_empty_min=5, anchor="center"),
            _QUEUE,
            ZoneTemplate("Savdo zali", "traffic", "Xaridorlar — qaysi soatda gavjum"),
            _DOOR,
        ),
    ),
    "pharmacy": Sector(
        "pharmacy", "Apteka", "💊", "farmatsevt", "Farmatsevt joyida",
        (
            ZoneTemplate("Prilavka", "post", "Farmatsevt turadigan joy", max_empty_min=3, anchor="center"),
            ZoneTemplate("Navbat", "queue", "Xaridorlar navbati", max_people=3),
            ZoneTemplate("Zal", "traffic", "Kirgan xaridorlar — gavjum soatlar"),
            _DOOR,
        ),
    ),
    "restaurant": Sector(
        "restaurant", "Restoran / kafe", "🍽", "xodim", "Xodim joyida",
        (
            ZoneTemplate("Kassa", "post", "Kassir / buyurtma qabul qiluvchi", max_empty_min=5, anchor="center"),
            ZoneTemplate("Tarqatish", "post", "Ovqat beriladigan joy", max_empty_min=5, anchor="center"),
            ZoneTemplate("Navbat", "queue", "Buyurtma navbati", max_people=5),
            ZoneTemplate("Zal", "traffic", "Mehmonlar — qaysi soatda to'la"),
            _DOOR,
        ),
    ),
    "autoservice": Sector(
        "autoservice", "Avtoservis / avtomoyka", "🔧", "usta", "Postda usta bor",
        (
            ZoneTemplate("Post 1", "post", "Ko'targich / moyka posti — usta yo'q bo'lsa xabar", max_empty_min=15),
            ZoneTemplate("Qabul", "post", "Mijozni qabul qiluvchi joy", max_empty_min=10, anchor="center"),
            ZoneTemplate("Kutish joyi", "queue", "Kutayotgan mijozlar", max_people=4),
        ),
    ),
    "clinic": Sector(
        "clinic", "Klinika / qabulxona", "🏥", "registrator", "Registrator joyida",
        (
            ZoneTemplate("Registratura", "post", "Qabul stoli — bo'sh qolsa xabar", max_empty_min=5, anchor="center"),
            ZoneTemplate("Kutish zali", "queue", "Navbat kutayotganlar", max_people=8),
            ZoneTemplate("Koridor", "traffic", "Gavjum soatlar"),
            _DOOR,
        ),
    ),
    "warehouse": Sector(
        "warehouse", "Sklad / ishlab chiqarish", "🏭", "ishchi", "Ishchi joyida",
        (
            ZoneTemplate("Ish joyi 1", "post", "Stanok / liniya — ishchi uzoq yo'q bo'lsa xabar", max_empty_min=10),
            ZoneTemplate("Yuklash joyi", "traffic", "Yuklash-tushirish — band soatlar"),
            ZoneTemplate("Kirish", "traffic", "Kirish-chiqish gavjumligi"),
        ),
    ),
}

DEFAULT_SECTOR = "shop"

# Panel uchun: soha tanlash ro'yxati (o'quv markaz alohida rejim — xonalar va dars jadvali).
EDUCATION = {"id": "education", "title": "O'quv markaz", "icon": "🎓"}


def sector(sector_id: str) -> Sector:
    return SECTORS.get(sector_id, SECTORS[DEFAULT_SECTOR])
