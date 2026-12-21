"""Do'kon sozlamalari (`config.yaml` dagi `shop:` bo'limi)."""

from __future__ import annotations

from datetime import time as dt_time
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .sectors import SectorId

Point = tuple[float, float]
ZoneKind = Literal["post", "queue", "traffic", "door"]
Inward = Literal["up", "down", "left", "right"]

DEFAULT_MAX_EMPTY_MIN = 5
DEFAULT_MAX_PEOPLE = 4
_ID_PATTERN = r"^[a-z0-9][a-z0-9_-]{0,31}$"


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


def _clock(value: Any) -> Any:
    # YAML 1.1 qo'shtirnoqsiz 09:00 ni 60 lik son (540) qilib o'qiydi.
    if isinstance(value, int) and not isinstance(value, bool) and 0 <= value < 24 * 60:
        return dt_time(value // 60, value % 60)
    return value


class ShopZone(_Frozen):
    """Kadrdagi zona.

    - `post`    — xodim doim turishi kerak bo'lgan joy (kassa, prilavka). Bo'sh qolsa — ogohlantirish.
    - `queue`   — navbat joyi. `max_people` dan ko'p odam uzoq tursa — ogohlantirish.
    - `traffic` — savdo zali. Faqat hisobot: qaysi soatda gavjum.
    - `door`    — kirish eshigi: necha kishi kirdi/chiqdi (anonim; kamera tezroq tahlil qilinadi).
    """

    id: str = Field(pattern=_ID_PATTERN)
    name: str = Field(min_length=1, max_length=64)
    kind: ZoneKind
    polygon: tuple[Point, ...]
    anchor: Literal["center", "bottom"] = "bottom"
    max_empty_min: int | None = Field(default=None, ge=1, le=240)
    max_people: int | None = Field(default=None, ge=1, le=100)
    # Xodimni yuzidan tanish. Yuz faqat shu zona ichida tekshiriladi (mijozlar yuzi qayta ishlanmaydi).
    identify: bool = False
    # `door`: kadrda qaysi tomonga yurish "ichkariga kirish" (down — kadr pastiga).
    inward: Inward = "down"
    # `post`: shu kameradagi qaysi navbat zonalariga xizmat qiladi ("mijoz kutyapti" xabari uchun).
    # Bo'sh bo'lsa va kamerada bitta post bo'lsa — kameradagi barcha navbatlar avtomatik.
    serves: tuple[str, ...] = ()

    @field_validator("polygon")
    @classmethod
    def _check_polygon(cls, polygon: tuple[Point, ...]) -> tuple[Point, ...]:
        if len(polygon) < 3:
            raise ValueError("polygon kamida 3 nuqtadan iborat bo'lishi kerak")
        if any(not (0 <= x <= 1 and 0 <= y <= 1) for x, y in polygon):
            raise ValueError("polygon koordinatalari 0..1 oralig'ida bo'lishi kerak")
        return polygon

    @model_validator(mode="before")
    @classmethod
    def _defaults_by_kind(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        kind = data.get("kind")
        if kind == "post" and data.get("max_empty_min") is None:
            return {**data, "max_empty_min": DEFAULT_MAX_EMPTY_MIN}
        if kind == "queue" and data.get("max_people") is None:
            return {**data, "max_people": DEFAULT_MAX_PEOPLE}
        return data


class ShopCamera(_Frozen):
    id: str = Field(pattern=_ID_PATTERN)
    name: str = Field(min_length=1, max_length=64)
    camera_url: str = Field(min_length=1)
    zones: tuple[ShopZone, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _unique_zones(self) -> ShopCamera:
        ids = [zone.id for zone in self.zones]
        duplicates = sorted({zone_id for zone_id in ids if ids.count(zone_id) > 1})
        if duplicates:
            raise ValueError(f"[{self.id}] takrorlangan zona id: {duplicates}")
        queues = {zone.id for zone in self.zones if zone.kind == "queue"}
        for zone in self.zones:
            if zone.serves and zone.kind != "post":
                raise ValueError(f"[{self.id}] {zone.id}: serves faqat post zonasida bo'ladi")
            unknown = sorted(set(zone.serves) - queues)
            if unknown:
                raise ValueError(f"[{self.id}] {zone.id}: serves — shu kamerada bunday navbat zonasi yo'q: {unknown}")
        return self


class ShopConfig(_Frozen):
    # Soha: so'zlar va zona shablonlari (sectors.py). Tahlil hamma sohada bir xil.
    sector: SectorId = "shop"
    name: str = Field(default="Do'kon", min_length=1, max_length=80)
    open_at: dt_time = dt_time(9, 0)
    close_at: dt_time = dt_time(22, 0)
    closed_weekdays: tuple[int, ...] = ()  # 1 = dushanba ... 7 = yakshanba
    queue_alert_after_min: int = Field(default=2, ge=1, le=60)  # navbat shuncha daqiqa uzun tursa
    alert_cooldown_min: int = Field(default=15, ge=1, le=240)  # bir xil navbat xabari takrorlanmasin
    alert_photos: bool = True  # ogohlantirish bilan kadr rasmi (zona chizilgan) yuboriladi
    alert_clips: bool = True  # "yopiq vaqtda odam" signaliga oxirgi ~10 soniya klip
    after_hours_alert: bool = True  # yopiq vaqtda kadrda odam ko'rinsa — signal
    after_hours_grace_min: int = Field(default=30, ge=0, le=180)  # ochilishdan oldin / yopilgandan keyin tinch oraliq
    # Post bo'sh, bog'langan navbatda esa mijoz bor — shuncha soniyadan keyin xabar.
    waiting_alert: bool = True
    waiting_alert_sec: int = Field(default=60, ge=15, le=600)
    door_fps: float = Field(default=4.0, ge=1.0, le=10.0)  # eshik kamerasi sekundiga shuncha kadr tahlil qilinadi
    cameras: tuple[ShopCamera, ...] = Field(min_length=1)

    _clock_fields = field_validator("open_at", "close_at", mode="before")(_clock)

    @field_validator("closed_weekdays")
    @classmethod
    def _check_weekdays(cls, days: tuple[int, ...]) -> tuple[int, ...]:
        if any(not 1 <= day <= 7 for day in days):
            raise ValueError("closed_weekdays: 1 (dushanba) .. 7 (yakshanba)")
        return days

    @model_validator(mode="after")
    def _check(self) -> ShopConfig:
        if self.open_at >= self.close_at:
            raise ValueError("open_at close_at dan oldin bo'lishi kerak")
        ids = [camera.id for camera in self.cameras]
        duplicates = sorted({camera_id for camera_id in ids if ids.count(camera_id) > 1})
        if duplicates:
            raise ValueError(f"takrorlangan kamera id: {duplicates}")
        return self

    def camera(self, camera_id: str) -> ShopCamera:
        for camera in self.cameras:
            if camera.id == camera_id:
                return camera
        raise KeyError(f"Kamera topilmadi: {camera_id}")


def served_queues(camera: ShopCamera, zone: ShopZone) -> tuple[str, ...]:
    """Post zonasi xizmat qiladigan navbat zonalari (aniq `serves` yoki yagona post bo'lsa — hammasi)."""
    if zone.kind != "post":
        return ()
    if zone.serves:
        return zone.serves
    posts = [z for z in camera.zones if z.kind == "post"]
    if len(posts) != 1:
        return ()  # bir nechta post — qaysi biri navbatga xizmat qilishini bilmaymiz
    return tuple(z.id for z in camera.zones if z.kind == "queue")
