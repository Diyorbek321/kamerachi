"""`kamerachi demo` — sotuv demosi: alohida papka, sun'iy ma'lumot, panel brauzerda ochiladi.

Haqiqiy config.yaml va bazaga tegmaydi.
"""

from __future__ import annotations

import argparse
import logging
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from ..shop.sectors import SECTORS

logger = logging.getLogger("kamerachi.demo")
DEMO_DIR = "kamerachi-demo"
DEMO_PORT = 8071  # haqiqiy panel (8070) bilan bir vaqtda ochilishi mumkin


def add_parser(sub: argparse._SubParsersAction) -> None:
    demo = sub.add_parser("demo", help="Sotuv demosi: kamerasiz, tayyor ma'lumot bilan panel (mijozga ko'rsatish)")
    demo.add_argument("--sector", choices=sorted(SECTORS), default="restaurant", help="qaysi soha ko'rsatiladi")
    demo.add_argument("--dir", type=Path, default=None, help=f"demo papkasi (standart: config yonida {DEMO_DIR}/)")
    demo.add_argument("--reset", action="store_true", help="demo ma'lumotlarini yangidan yaratish (bugungi sanaga)")
    demo.add_argument("--port", type=int, default=DEMO_PORT)
    demo.add_argument("--no-open", dest="open", action="store_false", help="brauzerni o'zi ochmasin")


def run_demo(config_path: Path, args: argparse.Namespace) -> int:
    from ..panel.main import run_panel
    from .setup import DEMO_PASSWORD, create_demo

    root = (args.dir or config_path.resolve().parent / DEMO_DIR).resolve()
    try:
        demo_config = create_demo(root, args.sector, datetime.now(ZoneInfo("Asia/Tashkent")), reset=args.reset)
    except ValueError as exc:
        logger.error("%s", exc)
        return 2
    logger.info("DEMO: %s (soha: %s). Panel paroli: %s", root, args.sector, DEMO_PASSWORD)
    logger.info("Sana eskirgan bo'lsa (kecha/hafta hisobotlari): `kamerachi demo --reset`")
    panel_args = argparse.Namespace(host="127.0.0.1", port=args.port, open=args.open)
    return run_panel(demo_config, panel_args)
