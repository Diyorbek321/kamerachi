"""Panel paroli va sessiyalar.

- Parol scrypt bilan xeshlanadi, `data/panel_auth.json` da faqat xesh va tuz saqlanadi.
- Sessiya — tasodifiy token (xotirada); cookie HttpOnly + SameSite=Strict.
- Noto'g'ri parolda IP bo'yicha vaqtincha bloklash (taxmin qilib topishga qarshi).
"""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import threading
import time
from collections.abc import Callable
from pathlib import Path

MIN_PASSWORD_LEN = 8
MAX_PASSWORD_LEN = 128
SESSION_TTL_SEC = 12 * 3600
MAX_FAILURES = 5
LOCK_SEC = 60.0
_SCRYPT = {"n": 2**14, "r": 8, "p": 1}


class AuthError(ValueError):
    """Parol talablariga mos emas."""


def _hash(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, dklen=32, maxmem=64 * 1024 * 1024, **_SCRYPT)


def check_password_rules(password: str) -> None:
    if not MIN_PASSWORD_LEN <= len(password) <= MAX_PASSWORD_LEN:
        raise AuthError(f"Parol kamida {MIN_PASSWORD_LEN} belgi bo'lishi kerak")


class PasswordStore:
    def __init__(self, path: Path) -> None:
        self.path = path

    def is_set(self) -> bool:
        return self.path.is_file()

    def set_password(self, password: str) -> None:
        check_password_rules(password)
        salt = secrets.token_bytes(16)
        record = {"salt": salt.hex(), "hash": _hash(password, salt).hex(), "algo": "scrypt", **_SCRYPT}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(record), encoding="utf-8")
        from .files import restrict

        restrict(self.path)

    def verify(self, password: str) -> bool:
        if not self.is_set() or len(password) > MAX_PASSWORD_LEN:
            return False
        try:
            record = json.loads(self.path.read_text(encoding="utf-8"))
            expected = bytes.fromhex(record["hash"])
            salt = bytes.fromhex(record["salt"])
        except (OSError, ValueError, KeyError):
            return False
        return hmac.compare_digest(_hash(password, salt), expected)


class Sessions:
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._sessions: dict[str, float] = {}
        self._failures: dict[str, tuple[int, float]] = {}
        self._lock = threading.Lock()

    def create(self) -> str:
        token = secrets.token_urlsafe(32)
        with self._lock:
            now = self._clock()
            self._sessions = {t: exp for t, exp in self._sessions.items() if exp > now}
            self._sessions[token] = now + SESSION_TTL_SEC
        return token

    def valid(self, token: str) -> bool:
        if not token:
            return False
        with self._lock:
            expires = self._sessions.get(token)
            return expires is not None and expires > self._clock()

    def drop(self, token: str) -> None:
        with self._lock:
            self._sessions.pop(token, None)

    def drop_all(self) -> None:
        with self._lock:
            self._sessions.clear()

    def locked(self, client: str) -> bool:
        with self._lock:
            count, until = self._failures.get(client, (0, 0.0))
            return count >= MAX_FAILURES and until > self._clock()

    def record_failure(self, client: str) -> None:
        with self._lock:
            count, until = self._failures.get(client, (0, 0.0))
            if until and until <= self._clock() and count >= MAX_FAILURES:
                count = 0
            self._failures[client] = (count + 1, self._clock() + LOCK_SEC)

    def record_success(self, client: str) -> None:
        with self._lock:
            self._failures.pop(client, None)
