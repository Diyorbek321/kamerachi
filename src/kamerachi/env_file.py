"""`.env` faylini o'qish — Windows'da `source .env` yo'q, shuning uchun dastur o'zi o'qiydi.

Tizim muhit o'zgaruvchilari ustun turadi (fayldagi qiymat ularni bosib ketmaydi).
"""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from pathlib import Path

_KEY = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def parse_env(text: str) -> dict[str, str]:
    values: dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.removeprefix("export ").partition("=")
        key, value = key.strip(), value.strip()
        if not _KEY.match(key):
            continue
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        values[key] = value
    return values


def load_env(path: Path, environ: Mapping[str, str] | None = None) -> dict[str, str]:
    base = dict(os.environ if environ is None else environ)
    if not path.is_file():
        return base
    try:
        text = path.read_text(encoding="utf-8-sig")
    except PermissionError as exc:
        raise ValueError(
            f"{path.name} faylini o'qishga ruxsat yo'q — Administrator sifatida ishga tushiring"
        ) from exc
    return {**parse_env(text), **base}
