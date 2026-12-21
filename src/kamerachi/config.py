"""Ilova konfiguratsiyasi: YAML o'qish, muhit o'zgaruvchilarini qo'yish, tekshirish.

Maxfiy qiymatlar (kamera paroli, tokenlar) YAML ichiga yozilmaydi —
`${NOM}` yoki `${NOM:-standart}` ko'rinishida muhit o'zgaruvchisidan olinadi.
"""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from datetime import time as dt_time
from pathlib import Path
from typing import Any, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import yaml
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    field_validator,
    model_validator,
)

from .shop.config import ShopConfig

Business = Literal["education", "shop"]

_ENV_PATTERN = re.compile(r"\$\{([A-Z0-9_]+)(?::-([^}]*))?\}")

Point = tuple[float, float]


class ConfigError(ValueError):
    """Konfiguratsiya noto'g'ri yoki to'liq emas."""


def expand_env(value: Any, env: Mapping[str, str]) -> Any:
    """Barcha satrlardagi `${NOM}` larni muhit qiymati bilan almashtirilgan nusxa qaytaradi."""
    if isinstance(value, str):
        return _ENV_PATTERN.sub(lambda m: _lookup(m, env), value)
    if isinstance(value, Mapping):
        return {key: expand_env(item, env) for key, item in value.items()}
    if isinstance(value, list):
        return [expand_env(item, env) for item in value]
    return value


def _lookup(match: re.Match[str], env: Mapping[str, str]) -> str:
    name, default = match.group(1), match.group(2)
    if name in env:
        return env[name]
    if default is not None:
        return default
    raise ConfigError(f"Muhit o'zgaruvchisi o'rnatilmagan: {name}")


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class DetectorConfig(_Frozen):
    model_path: Path = Path("models/yolox_s.onnx")
    input_size: int = Field(default=640, ge=320, le=1280)
    score_threshold: float = Field(default=0.45, gt=0, lt=1)
    nms_threshold: float = Field(default=0.45, gt=0, lt=1)
    threads: int = Field(default=2, ge=1, le=32)


class RoomConfig(_Frozen):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]{0,31}$")
    name: str = Field(min_length=1, max_length=64)
    camera_url: str = Field(min_length=1)
    teacher_zone: tuple[Point, ...]
    zone_anchor: Literal["center", "bottom"] = "center"
    agent_token: str | None = Field(default=None, min_length=16)

    @field_validator("agent_token", mode="before")
    @classmethod
    def _empty_token_is_none(cls, value: Any) -> Any:
        return None if value == "" else value

    @field_validator("teacher_zone")
    @classmethod
    def _check_zone(cls, zone: tuple[Point, ...]) -> tuple[Point, ...]:
        if len(zone) < 3:
            raise ValueError("teacher_zone kamida 3 nuqtadan iborat bo'lishi kerak")
        if any(not (0 <= x <= 1 and 0 <= y <= 1) for x, y in zone):
            raise ValueError("teacher_zone koordinatalari 0..1 oralig'ida bo'lishi kerak")
        return zone


class TelegramConfig(_Frozen):
    bot_token: str = Field(min_length=20)
    chat_id: str = Field(min_length=1)
    commands: bool = True  # /hozir, /bugun — faqat shu chat_id dan
    language: Literal["uz", "ru"] = "uz"  # Telegram xabarlari va hisobotlar tili (panel o'zbekcha qoladi)


class ServerConfig(_Frozen):
    host: str = "0.0.0.0"
    port: int = Field(default=8080, ge=1, le=65535)
    min_heartbeat_interval_sec: float = Field(default=5.0, ge=0)


class AnalysisConfig(_Frozen):
    presence_ratio_per_minute: float = Field(default=0.5, gt=0, le=1)
    late_alert_min: int = Field(default=5, ge=1)
    early_alert_min: int = Field(default=5, ge=1)
    absence_alert_min: int = Field(default=10, ge=1)
    min_coverage_ratio: float = Field(default=0.8, ge=0, le=1)
    standing_alert_pct: int = Field(default=30, ge=0, le=100)
    posture_min_samples: int = Field(default=10, ge=1)
    badge_alert_pct: int = Field(default=50, ge=0, le=100)
    badge_min_samples: int = Field(default=10, ge=1)


class FacesConfig(_Frozen):
    """O'qituvchini yuzidan tanish (2-bosqich). Yuzlar faqat dars zonasida tekshiriladi."""

    enabled: bool = False
    detector_model: Path = Path("models/face_detection_yunet_2023mar.onnx")
    recognizer_model: Path = Path("models/face_recognition_sface_2021dec.onnx")
    detection_score: float = Field(default=0.8, gt=0, lt=1)
    match_threshold: float = Field(default=0.40, gt=0, lt=1)
    match_margin: float = Field(default=0.05, ge=0, lt=1)
    min_face_px: int = Field(default=40, ge=16, le=400)
    max_faces_per_frame: int = Field(default=5, ge=1, le=50)
    identity_window_min: int = Field(default=5, ge=0, le=60)


class PostureConfig(_Frozen):
    """Tik turish / o'tirish (RTMPose). Faqat o'qituvchi (zonadagi asosiy odam) uchun hisoblanadi."""

    enabled: bool = False
    model_path: Path = Path("models/rtmpose-s.onnx")
    threads: int = Field(default=2, ge=1, le=32)


class BadgeConfig(_Frozen):
    """Bedjik — rangli lenta/bedjik o'qituvchi gavdasida bormi. Rang kiyimda kam uchraydigan bo'lsin."""

    enabled: bool = False
    color: Literal["yellow", "orange", "green", "blue", "pink", "red"] = "yellow"
    min_ratio: float = Field(default=0.01, gt=0, lt=1)   # gavdadagi rangli piksellar ulushi
    min_blob_px: int = Field(default=40, ge=1)          # eng katta rangli dog' (piksel)


class QualityConfig(_Frozen):
    """Tahlil aniqligi. `zone_focus` — dars zonasini asl o'lchamda kesib qo'shimcha tahlil (detektor 2 marta ishlaydi)."""

    zone_focus: bool = False
    zone_focus_margin: float = Field(default=0.15, ge=0, le=1)  # zona atrofiga qo'shiladigan chekka (zona o'lchamiga nisbatan)
    zone_focus_max_area: float = Field(default=0.6, gt=0, le=1)  # zona bundan katta bo'lsa — kesishdan foyda yo'q


_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


class PrivacyConfig(_Frozen):
    # Telegram'ga ketadigan rasmlarda odamlar boshi piksellanadi (mijoz, o'quvchi yuzi chiqmasin).
    blur_faces: bool = True


class LiveConfig(_Frozen):
    """Jonli ko'rinish (brauzerda MJPEG). Sinf videosi — maxfiy: standart faqat shu kompyuterdan."""

    enabled: bool = False
    host: str = "127.0.0.1"
    port: int = Field(default=8090, ge=0, le=65535)  # 0 — bo'sh portni o'zi tanlaydi
    token: str | None = Field(default=None, min_length=16)
    fps: float = Field(default=8.0, ge=1, le=25)
    jpeg_quality: int = Field(default=75, ge=30, le=95)
    max_streams: int = Field(default=4, ge=1, le=32)

    @field_validator("token", mode="before")
    @classmethod
    def _empty_token_is_none(cls, value: Any) -> Any:
        return None if value == "" else value

    @model_validator(mode="after")
    def _network_needs_token(self) -> LiveConfig:
        if self.host not in _LOOPBACK_HOSTS and self.token is None:
            raise ValueError("live.host tarmoqqa ochiq — sinf videosini himoyalash uchun live.token majburiy")
        return self


class ScoringConfig(_Frozen):
    """Dars bahosi (0–100). Og'irliklar yig'indisi 100 bo'lishi shart emas — normallashtiriladi."""

    punctuality: float = Field(default=25, ge=0)
    presence: float = Field(default=25, ge=0)
    standing: float = Field(default=15, ge=0)
    badge: float = Field(default=10, ge=0)
    material: float = Field(default=15, ge=0)
    late_zero_min: int = Field(default=15, ge=1)       # kechikish+erta ketish shuncha bo'lsa — 0 ball
    standing_target_pct: float = Field(default=60, gt=0, le=100)
    material_target_pct: float = Field(default=30, gt=0, le=100)


class AutoReportConfig(_Frozen):
    """`kamerachi run` ichida: har kuni hisobot, haftada bir marta reyting (Telegram)."""

    enabled: bool = True
    daily_at: dt_time = dt_time(21, 0)
    weekly_rating_weekday: int | None = Field(default=1, ge=1, le=7)  # 1 = dushanba; null — o'chiq
    monthly: bool = True  # har oyning 1-kuni o'tgan oy hisoboti

    @field_validator("daily_at", mode="before")
    @classmethod
    def _yaml_sexagesimal(cls, value: Any) -> Any:
        # YAML 1.1 qo'shtirnoqsiz 21:00 ni 60 lik son (1260) qilib o'qiydi.
        if isinstance(value, int) and not isinstance(value, bool) and 0 <= value < 24 * 60:
            return dt_time(value // 60, value % 60)
        return value


class DashboardConfig(_Frozen):
    """Server (port 8080) ichidagi /dashboard. Server tarmoqqa ochiq — token majburiy."""

    enabled: bool = False
    token: str | None = Field(default=None, min_length=16)

    @field_validator("token", mode="before")
    @classmethod
    def _empty_token_is_none(cls, value: Any) -> Any:
        return None if value == "" else value

    @model_validator(mode="after")
    def _enabled_needs_token(self) -> DashboardConfig:
        if self.enabled and self.token is None:
            raise ValueError("dashboard.enabled uchun dashboard.token (kamida 16 belgi) majburiy")
        return self


class AppConfig(_Frozen):
    # Qaysi soha: o'quv markaz (xonalar + dars jadvali) yoki do'kon (zonalar + ish vaqti).
    business: Business = "education"
    demo: bool = False  # `kamerachi demo`: sun'iy ma'lumot, kuzatuv ishga tushmaydi
    timezone: str = "Asia/Tashkent"
    database: Path = Path("data/kamerachi.db")
    schedule_file: Path = Path("schedule.csv")
    sample_interval_sec: float = Field(default=2.0, ge=0.2, le=60)
    detector: DetectorConfig = Field(default_factory=DetectorConfig)
    server: ServerConfig = Field(default_factory=ServerConfig)
    analysis: AnalysisConfig = Field(default_factory=AnalysisConfig)
    faces: FacesConfig = Field(default_factory=FacesConfig)
    posture: PostureConfig = Field(default_factory=PostureConfig)
    badge: BadgeConfig = Field(default_factory=BadgeConfig)
    quality: QualityConfig = Field(default_factory=QualityConfig)
    live: LiveConfig = Field(default_factory=LiveConfig)
    scoring: ScoringConfig = Field(default_factory=ScoringConfig)
    dashboard: DashboardConfig = Field(default_factory=DashboardConfig)
    autoreport: AutoReportConfig = Field(default_factory=AutoReportConfig)
    privacy: PrivacyConfig = Field(default_factory=PrivacyConfig)
    telegram: TelegramConfig | None = None
    rooms: tuple[RoomConfig, ...] = ()
    shop: ShopConfig | None = None

    @field_validator("telegram", mode="before")
    @classmethod
    def _unset_telegram_is_none(cls, value: Any) -> Any:
        # .env da TELEGRAM_* hali to'ldirilmagan bo'lsa — tizim ishlayveradi, faqat hisobot yuborilmaydi.
        if isinstance(value, Mapping) and not value.get("bot_token") and not value.get("chat_id"):
            return None
        return value

    @field_validator("timezone")
    @classmethod
    def _check_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError(f"noma'lum timezone: {value}") from exc
        return value

    @model_validator(mode="after")
    def _check_business(self) -> AppConfig:
        if self.business == "education" and not self.rooms:
            raise ValueError("o'quv markaz rejimida rooms bo'limida kamida 1 ta xona bo'lishi kerak")
        if self.business == "shop" and self.shop is None:
            raise ValueError("business: shop uchun shop bo'limi (kameralar va zonalar) majburiy")
        return self

    @property
    def is_shop(self) -> bool:
        return self.business == "shop"

    @model_validator(mode="after")
    def _check_unique(self) -> AppConfig:
        ids = [room.id for room in self.rooms]
        duplicates = sorted({room_id for room_id in ids if ids.count(room_id) > 1})
        if duplicates:
            raise ValueError(f"takrorlangan xona id: {duplicates}")
        tokens = [room.agent_token for room in self.rooms if room.agent_token]
        if len(tokens) != len(set(tokens)):
            raise ValueError("har bir xonaning agent_token'i alohida bo'lishi kerak")
        return self

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)

    def room(self, room_id: str) -> RoomConfig:
        for room in self.rooms:
            if room.id == room_id:
                return room
        raise KeyError(f"Xona topilmadi: {room_id}")


def load_config(path: Path | str, env: Mapping[str, str] | None = None) -> AppConfig:
    """YAML faylni o'qib, tekshirilgan `AppConfig` qaytaradi. Nisbiy yo'llar fayl papkasiga nisbatan."""
    config_path = Path(path)
    try:
        raw = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ConfigError(f"Konfiguratsiya fayli topilmadi: {config_path}") from exc
    except yaml.YAMLError as exc:
        raise ConfigError(f"YAML xatosi: {exc}") from exc
    return parse_config(raw, config_path.parent, env)


def parse_config(raw: Any, base: Path, env: Mapping[str, str] | None = None) -> AppConfig:
    """O'qilgan (hali `${...}` qo'yilmagan) YAML ma'lumotidan `AppConfig`. Panel ham shuni ishlatadi."""
    if not isinstance(raw, Mapping):
        raise ConfigError("Konfiguratsiya YAML obyekt (kalit: qiymat) bo'lishi kerak")

    data = expand_env(raw, os.environ if env is None else env)
    try:
        config = AppConfig.model_validate(data)
    except ValidationError as exc:
        raise ConfigError(_format_errors(exc)) from exc
    return _resolve_paths(config, base)


def _format_errors(exc: ValidationError) -> str:
    # Kiritilgan qiymat ataylab chiqarilmaydi — unda parol yoki token bo'lishi mumkin.
    lines = [f"- {'.'.join(map(str, err['loc']))}: {err['msg']}" for err in exc.errors()]
    return "Konfiguratsiya xatolari:\n" + "\n".join(lines)


def _resolve(path: Path, base: Path) -> Path:
    return path if path.is_absolute() else (base / path).resolve()


def _resolve_paths(config: AppConfig, base: Path) -> AppConfig:
    detector = config.detector.model_copy(
        update={"model_path": _resolve(config.detector.model_path, base)}
    )
    faces = config.faces.model_copy(
        update={
            "detector_model": _resolve(config.faces.detector_model, base),
            "recognizer_model": _resolve(config.faces.recognizer_model, base),
        }
    )
    posture = config.posture.model_copy(
        update={"model_path": _resolve(config.posture.model_path, base)}
    )
    return config.model_copy(
        update={
            "database": _resolve(config.database, base),
            "schedule_file": _resolve(config.schedule_file, base),
            "detector": detector,
            "faces": faces,
            "posture": posture,
        }
    )
