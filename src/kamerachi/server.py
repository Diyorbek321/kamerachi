"""HTTP server: sinf kompyuteri agentlaridan "faol oyna" ma'lumotini qabul qiladi.

Har bir xonaning o'z tokeni bor (X-Agent-Token sarlavhasida). Vaqt serverniki
olinadi — sinf kompyuterlarining soati ko'pincha noto'g'ri bo'ladi.
"""

from __future__ import annotations

import hmac
import threading
import time
from collections.abc import Callable
from typing import Any

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException as StarletteHTTPException

from .agent_rules import classify
from .config import AppConfig
from .storage import AgentSample, Storage

MAX_PROCESS_LEN = 128
MAX_TITLE_LEN = 200
MAX_BODY_BYTES = 4096


class Heartbeat(BaseModel):
    room_id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]{0,31}$")
    process: str = Field(default="", max_length=MAX_PROCESS_LEN)
    title: str = Field(default="", max_length=1000)


def _envelope(data: Any = None, error: str | None = None) -> dict[str, Any]:
    return {"success": error is None, "data": data, "error": error}


class _RateLimiter:
    """Xona bo'yicha minimal oraliq. Monotonik soat — NTP soatni surib yuborsa ham to'g'ri ishlaydi."""

    def __init__(self, min_interval: float, monotonic: Callable[[], float]) -> None:
        self._min_interval = min_interval
        self._monotonic = monotonic
        self._last: dict[str, float] = {}
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        with self._lock:
            now = self._monotonic()
            if now - self._last.get(key, float("-inf")) < self._min_interval:
                return False
            self._last[key] = now
            return True


def create_app(
    config: AppConfig,
    storage: Storage,
    clock: Callable[[], float] = time.time,
    monotonic: Callable[[], float] = time.monotonic,
) -> FastAPI:
    app = FastAPI(title="Kamerachi", docs_url=None, redoc_url=None, openapi_url=None)
    tokens = {room.id: room.agent_token for room in config.rooms if room.agent_token}
    limiter = _RateLimiter(config.server.min_heartbeat_interval_sec, monotonic)

    @app.middleware("http")
    async def _limit_body(request: Request, call_next: Callable[[Request], Any]) -> Response:
        length = request.headers.get("content-length", "0")
        if not length.isdigit() or int(length) > MAX_BODY_BYTES:
            return JSONResponse(_envelope(error="So'rov juda katta"), status_code=413)
        return await call_next(request)

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        return JSONResponse(_envelope(error=str(exc.detail)), status_code=exc.status_code)

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        fields = sorted({".".join(map(str, e["loc"][1:])) for e in exc.errors()})
        return JSONResponse(_envelope(error=f"Noto'g'ri maydonlar: {', '.join(fields)}"), status_code=422)

    @app.get("/health")
    def health() -> dict[str, Any]:
        return _envelope({"status": "ok"})

    @app.post("/api/agent/heartbeat")
    def heartbeat(
        payload: Heartbeat, x_agent_token: str = Header(default="", max_length=256)
    ) -> dict[str, Any]:
        expected = tokens.get(payload.room_id)
        if expected is None or not hmac.compare_digest(x_agent_token.encode(), expected.encode()):
            raise HTTPException(status_code=401, detail="Token noto'g'ri")
        if not limiter.allow(payload.room_id):
            raise HTTPException(status_code=429, detail="Juda tez-tez so'rov")

        category = classify(payload.process, payload.title)
        storage.add_agent(
            AgentSample(
                room_id=payload.room_id,
                ts=clock(),
                process=payload.process,
                title=payload.title[:MAX_TITLE_LEN],
                category=category,
            )
        )
        return _envelope({"category": category})

    if config.dashboard.enabled:
        from .dashboard import mount_dashboard

        mount_dashboard(app, config, storage, clock, monotonic)
    return app
