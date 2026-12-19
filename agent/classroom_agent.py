#!/usr/bin/env python3
"""Sinf kompyuteri agenti (Windows). Faqat standart kutubxona — o'rnatish shart emas.

Har N soniyada faol oynadagi dastur nomi va sarlavhasini serverga yuboradi.
Server shu orqali prezentatsiya/video/PDF ishlatilganini aniqlaydi.

Ishga tushirish:
    set KAMERACHI_AGENT_TOKEN=...
    python classroom_agent.py --server http://192.168.1.10:8080 --room room-101

Bitta .exe qilish:  pyinstaller --onefile --noconsole classroom_agent.py
"""

from __future__ import annotations

import argparse
import json
import logging
import ntpath
import os
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any

MAX_PROCESS = 128
MAX_TITLE = 200
DEFAULT_INTERVAL = 15.0
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

logger = logging.getLogger("classroom_agent")


def build_payload(room_id: str, process: str, title: str) -> dict[str, str]:
    return {"room_id": room_id, "process": process[:MAX_PROCESS], "title": title[:MAX_TITLE]}


def foreground_window() -> tuple[str, str]:
    """(dastur.exe, oyna sarlavhasi). Windows bo'lmasa — bo'sh."""
    if sys.platform != "win32":
        return "", ""
    import ctypes
    from ctypes import wintypes

    user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
    user32.GetForegroundWindow.restype = wintypes.HWND
    kernel32.OpenProcess.restype = wintypes.HANDLE

    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return "", ""
    length = user32.GetWindowTextLengthW(hwnd)
    title_buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, title_buf, length + 1)

    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
    process = ""
    if handle:
        size = wintypes.DWORD(1024)
        path_buf = ctypes.create_unicode_buffer(1024)
        if kernel32.QueryFullProcessImageNameW(handle, 0, path_buf, ctypes.byref(size)):
            process = ntpath.basename(path_buf.value)
        kernel32.CloseHandle(handle)
    return process, title_buf.value


def send(
    server: str,
    token: str,
    payload: dict[str, str],
    opener: Callable[..., Any] = urllib.request.urlopen,
    timeout: float = 5.0,
) -> bool:
    request = urllib.request.Request(
        url=server.rstrip("/") + "/api/agent/heartbeat",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "X-Agent-Token": token},
        method="POST",
    )
    try:
        with opener(request, timeout=timeout) as response:
            return 200 <= response.status < 300
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        logger.warning("Serverga yuborilmadi: %s", exc)
        return False


def tick(
    args: argparse.Namespace,
    window: Callable[[], tuple[str, str]] = foreground_window,
    sender: Callable[..., bool] = send,
) -> bool:
    """Bitta yuborish. Har qanday xato yutiladi va logga yoziladi — agent (--noconsole) o'lmasligi kerak."""
    try:
        process, title = window()
        return sender(args.server, args.token, build_payload(args.room, process, title))
    except Exception:
        logger.exception("Agent siklida kutilmagan xato")
        return False


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Kamerachi sinf kompyuteri agenti")
    parser.add_argument("--server", required=True, help="masalan http://192.168.1.10:8080")
    parser.add_argument("--room", required=True, help="config.yaml dagi xona id")
    parser.add_argument("--token", default=os.environ.get("KAMERACHI_AGENT_TOKEN", ""))
    parser.add_argument("--interval", type=float, default=DEFAULT_INTERVAL)
    args = parser.parse_args(argv)
    if not args.server.startswith(("http://", "https://")):
        parser.error("--server http:// yoki https:// bilan boshlanishi kerak")
    if len(args.token) < 16:
        parser.error("token kamida 16 belgi (--token yoki KAMERACHI_AGENT_TOKEN)")
    if args.interval < 5:
        parser.error("--interval kamida 5 soniya")
    if args.server.startswith("http://"):
        logger.warning("HTTP shifrlanmagan: token va oyna nomlari faqat ishonchli lokal tarmoqda yuborilsin")
    return args


def main(argv: list[str] | None = None) -> int:  # pragma: no cover - cheksiz sikl
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    args = parse_args(argv)
    logger.info("Agent ishga tushdi: xona=%s server=%s", args.room, args.server)
    while True:
        tick(args)
        time.sleep(args.interval)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
