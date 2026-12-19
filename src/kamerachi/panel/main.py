"""`kamerachi panel` — boshqaruv panelini ishga tushirish (config.yaml bo'lmasa ham ishlaydi)."""

from __future__ import annotations

import argparse
import logging
import webbrowser
from pathlib import Path

from .auth import PasswordStore
from .cameras import default_opener
from .context import PanelContext
from .files import ConfigFile, EnvFile
from .service import make_controller

logger = logging.getLogger("kamerachi.panel")

LOOPBACK = frozenset({"127.0.0.1", "localhost", "::1"})


def build_context(config_path: Path) -> PanelContext:
    root = config_path.resolve().parent
    env_file = EnvFile(root / ".env")
    log_path = root / "data" / "kamerachi.log"
    return PanelContext(
        config_file=ConfigFile(config_path.resolve(), env_file),
        env_file=env_file,
        passwords=PasswordStore(root / "data" / "panel_auth.json"),
        service=make_controller(config_path.resolve(), log_path),
        log_path=log_path,
        opener=default_opener,
    )


def run_panel(config_path: Path, args: argparse.Namespace) -> int:
    import uvicorn

    from .app import create_panel

    ctx = build_context(config_path)
    # Yangi o'rnatish: dashboard va jonli monitor tokenlari bo'sh bo'lsa — yaratiladi.
    for key in ("DASHBOARD_TOKEN", "LIVE_TOKEN"):
        ctx.env_file.ensure_token(key)
    if args.host not in LOOPBACK and not ctx.passwords.is_set():
        logger.error("Tarmoqqa ochishdan oldin parol o'rnating: avval `kamerachi panel` (localhost) bilan oching")
        return 2
    url = f"http://{'127.0.0.1' if args.host in ('0.0.0.0', '::') else args.host}:{args.port}/"
    logger.info("Boshqaruv paneli: %s", url)
    if args.open:
        webbrowser.open(url)
    # Faqat shu kompyuter uchun ochilganda — begona Host (DNS-rebinding) rad etiladi.
    hosts = frozenset({"localhost", "127.0.0.1", "[::1]", "::1"}) if args.host in LOOPBACK else None
    uvicorn.run(create_panel(ctx, hosts), host=args.host, port=args.port, log_level="warning")
    return 0


def add_parser(sub: argparse._SubParsersAction) -> None:
    panel = sub.add_parser("panel", help="Boshqaruv paneli (brauzerda): kameralar, zona, o'qituvchilar, jadval")
    panel.add_argument("--host", default="127.0.0.1", help="0.0.0.0 — tarmoqdagi boshqa kompyuterlardan ham")
    panel.add_argument("--port", type=int, default=8070)
    panel.add_argument("--open", action="store_true", help="brauzerni o'zi ochish")
