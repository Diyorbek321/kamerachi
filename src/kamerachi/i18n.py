"""Telegram matnlari tili: o'zbekcha (asl) yoki ruscha.

Matn o'zbekcha shablon bilan yoziladi: `tr("Kirdi: {n} kishi", n=5)`. Til "ru" bo'lsa shablon
`i18n_ru.RU` lug'atidan olinadi; lug'atda yo'q bo'lsa — o'zbekcha qoladi (xabar yo'qolmaydi).

Til ContextVar'da: faqat Telegram'ga matn yasaydigan oqimlar (kuzatuv, hisobot, bot) `bound()`
bilan ishga tushadi — o'sha jarayondagi dashboard/panel o'zbekcha qoladi.
"""

from __future__ import annotations

from collections.abc import Callable
from contextvars import ContextVar
from typing import Any, Literal, TypeVar

Language = Literal["uz", "ru"]
LANGUAGES: tuple[Language, ...] = ("uz", "ru")

_LANG: ContextVar[str] = ContextVar("kamerachi_language", default="uz")
T = TypeVar("T")


def language() -> str:
    return _LANG.get()


def use_language(lang: str) -> None:
    """Joriy oqim (thread) uchun til. Noma'lum til — o'zbekcha."""
    _LANG.set(lang if lang in LANGUAGES else "uz")


def bound(lang: str, fn: Callable[..., T]) -> Callable[..., T]:
    """Yangi oqimda shu tilda ishlaydigan funksiya (oqimlar ContextVar'ni meros olmaydi)."""

    def run(*args: Any, **kwargs: Any) -> T:
        use_language(lang)
        return fn(*args, **kwargs)

    return run


def tr(text: str, /, **values: Any) -> str:
    template = text
    if _LANG.get() == "ru":
        from .i18n_ru import RU

        template = RU.get(text, text)
    return template.format(**values) if values else template
