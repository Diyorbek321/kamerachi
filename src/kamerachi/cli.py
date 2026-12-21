"""Buyruqlar: kamerachi <buyruq> --config config.yaml"""

from __future__ import annotations

import argparse
import logging
import signal
import sys
import threading
from datetime import date, datetime
from pathlib import Path

from . import cli_faces
from .config import AppConfig, ConfigError, load_config
from .env_file import load_env
from .i18n import bound, use_language

logger = logging.getLogger("kamerachi")

MODEL_URL = "https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0/yolox_s.onnx"


def _download(url: str, target: Path, min_bytes: int) -> bool:
    import httpx

    if target.is_file() and target.stat().st_size >= min_bytes:
        logger.info("Allaqachon bor: %s", target.name)
        return True
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix(".part")
    logger.info("Yuklanmoqda: %s", url)
    with httpx.stream("GET", url, follow_redirects=True, timeout=60) as response:
        response.raise_for_status()
        with partial.open("wb") as fh:
            for chunk in response.iter_bytes():
                fh.write(chunk)
    if partial.stat().st_size < min_bytes:
        partial.unlink()
        logger.error("%s juda kichik — buzilgan bo'lishi mumkin", target.name)
        return False
    partial.replace(target)
    logger.info("Saqlandi: %s", target)
    return True


def _download_pose(config: AppConfig) -> bool:
    """RTMPose zip ichida keladi — faqat end2end.onnx olinadi."""
    import zipfile

    from .posture import MODEL_URL as POSE_URL

    target = config.posture.model_path
    if target.is_file():
        logger.info("Allaqachon bor: %s", target.name)
        return True
    archive = target.with_suffix(".zip")
    if not _download(POSE_URL, archive, 10_000_000):
        return False
    with zipfile.ZipFile(archive) as bundle:
        member = next((n for n in bundle.namelist() if n.endswith("end2end.onnx")), None)
        if member is None:
            logger.error("Arxivda end2end.onnx topilmadi")
            return False
        target.write_bytes(bundle.read(member))
    archive.unlink()
    logger.info("Saqlandi: %s", target)
    return True


def _cmd_download_model(config: AppConfig, _: argparse.Namespace) -> int:
    from .faces import DETECTOR_URL, RECOGNIZER_URL

    downloads = (
        (MODEL_URL, config.detector.model_path, 10_000_000),
        (DETECTOR_URL, config.faces.detector_model, 100_000),
        (RECOGNIZER_URL, config.faces.recognizer_model, 10_000_000),
    )
    ok = all([_download(url, path, size) for url, path, size in downloads])
    return 0 if ok and _download_pose(config) else 1


def _cmd_check_camera(config: AppConfig, args: argparse.Namespace) -> int:
    import cv2

    from .camera import _default_opener, mask_url
    from .detector import DetectorError, YoloxOnnxDetector
    from .overlay import draw_overlay

    camera_id, camera_url = _camera_target(config, args.room)
    capture = _default_opener(camera_url)
    ok, image = capture.read() if capture.isOpened() else (False, None)
    capture.release()
    if not ok or image is None:
        logger.error("[%s] kadr olinmadi: %s", camera_id, mask_url(camera_url))
        return 1
    logger.info("[%s] kadr olindi: %dx%d", camera_id, image.shape[1], image.shape[0])
    try:
        boxes = YoloxOnnxDetector(config.detector).detect(image)
        logger.info("Aniqlangan odamlar: %d", len(boxes))
    except DetectorError as exc:
        logger.warning("%s — faqat zona chiziladi", exc)
        boxes = ()
    out = config.database.parent / "snapshots" / f"{camera_id}.jpg"
    out.parent.mkdir(parents=True, exist_ok=True)
    if config.is_shop:
        from .overlay import draw_named_zones
        from .shop.runner import count_zones

        camera = config.shop.camera(camera_id)
        height, width = image.shape[:2]
        logger.info("Zonalardagi odamlar: %s", count_zones(camera, boxes, width, height))
        zones = [(z.name, z.kind, z.polygon, z.anchor) for z in camera.zones]
        cv2.imwrite(str(out), draw_named_zones(image, zones, boxes))
    else:
        room = config.room(camera_id)
        _log_faces(config, image)
        cv2.imwrite(str(out), draw_overlay(image, room.teacher_zone, boxes, room.zone_anchor))
    logger.info("Snapshot (zona va to'r bilan): %s", out)
    return 0


def _camera_target(config: AppConfig, camera_id: str) -> tuple[str, str]:
    """`--room` — o'quv markazda xona id, do'konda kamera id."""
    if config.is_shop:
        camera = config.shop.camera(camera_id)
        return camera.id, camera.camera_url
    room = config.room(camera_id)
    return room.id, room.camera_url


def _log_faces(config: AppConfig, image: object) -> None:
    """Kamera yuz tanish uchun yetarlicha yaqin/aniqmi — yuz o'lchamini ko'rsatadi."""
    from .faces import FaceError, OpenCvFaceEngine

    try:
        sizes = sorted(round(f.size) for f in OpenCvFaceEngine(config.faces).detect(image))
    except FaceError:
        return
    usable = sum(1 for size in sizes if size >= config.faces.min_face_px)
    logger.info(
        "Yuzlar: %d ta topildi, %d tasi tanish uchun yetarli (>= %d px). O'lchamlari: %s",
        len(sizes), usable, config.faces.min_face_px, sizes or "—",
    )


def _build_engines(config: AppConfig):  # noqa: ANN202 — (detector, yuz, holat)
    from .detector import YoloxOnnxDetector

    detector = YoloxOnnxDetector(config.detector)
    face_engine = None
    if config.faces.enabled:
        from .faces import OpenCvFaceEngine

        face_engine = OpenCvFaceEngine(config.faces)
    pose = None
    if config.posture.enabled:
        from .posture import RtmPoseEstimator

        pose = RtmPoseEstimator(config.posture.model_path, config.posture.threads)
    return detector, face_engine, pose


def _stop_on_signals() -> threading.Event:
    stop = threading.Event()
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    if hasattr(signal, "SIGBREAK"):  # Windows: konsol oynasi yopilganda
        signal.signal(signal.SIGBREAK, lambda *_: stop.set())
    return stop


def _run_worker_loop(config: AppConfig, storage, stop: threading.Event, box=None) -> None:  # noqa: ANN001
    if config.is_shop:
        _run_shop_loop(config, storage, stop, box)
        return
    from .worker import run_worker

    detector, face_engine, pose = _build_engines(config)
    if box is not None:
        box.detector = detector
    hub, live_server = _start_live(config)
    logger.info(
        "Worker ishga tushdi: %d xona, yuz tanish: %s, tik/o'tir: %s, bedjik: %s",
        len(config.rooms),
        "YOQILGAN" if face_engine else "o'chirilgan",
        "YOQILGAN" if pose else "o'chirilgan",
        config.badge.color if config.badge.enabled else "o'chirilgan",
    )
    if face_engine and not storage.list_teachers():
        logger.warning("Hech bir o'qituvchi ro'yxatdan o'tmagan: kamerachi enroll --name ...")
    try:
        run_worker(
            config, storage, detector, stop,
            face_engine=face_engine, pose=pose,
            publish=hub.publish if hub else None,
            on_readers=_chain_readers(hub.attach_readers if hub else None, box.attach if box else None),
            notify=_alert_sender(config),
        )
    finally:
        if live_server is not None:
            live_server.stop()


def _alert_sender(config: AppConfig):  # noqa: ANN202 — (matn, rasm) yuboruvchi funksiya
    from .telegram import send_animation, send_message, send_photo

    telegram = config.telegram
    if telegram is None:
        logger.warning("telegram bo'limi yo'q — ogohlantirishlar faqat logga yoziladi")
        return lambda _text, _photo=None, _clip=None: None

    def send(text: str, photo: bytes | None = None, clip: bytes | None = None) -> None:
        if clip is not None:
            send_animation(telegram.bot_token, telegram.chat_id, clip, text)
        elif photo is not None:
            send_photo(telegram.bot_token, telegram.chat_id, photo, text)
        else:
            send_message(telegram.bot_token, telegram.chat_id, text)

    return send


def _chain_readers(*targets):  # noqa: ANN002, ANN202 — bir nechta qabul qiluvchi (jonli monitor, bot)
    active = [t for t in targets if t is not None]
    if not active:
        return None
    return lambda readers: [target(readers) for target in active]


def _start_bot(config: AppConfig, storage, stop: threading.Event):  # noqa: ANN001, ANN202
    """Telegram buyruqlari oqimi. Qaytaradi: (ReaderBox | None, thread | None)."""
    telegram = config.telegram
    if telegram is None or not telegram.commands:
        return None, None
    from .bot import CommandBot, run_bot
    from .bot_status import ReaderBox, make_handlers

    box = ReaderBox()
    bot = CommandBot(telegram.chat_id, make_handlers(config, storage, box), _alert_sender(config))
    thread = threading.Thread(target=bound(telegram.language, run_bot), args=(telegram.bot_token, bot, stop),
                              name="telegram-bot", daemon=True)
    logger.info("Telegram buyruqlari yoqilgan: /hozir, /bugun (faqat sozlangan chatdan)")
    return box, thread


def _run_shop_loop(config: AppConfig, storage, stop: threading.Event, box=None) -> None:  # noqa: ANN001
    from .detector import YoloxOnnxDetector
    from .shop.runner import run_shop_worker
    from .shop.sectors import sector

    shop = config.shop
    logger.info(
        "Kuzatuv ishga tushdi (%s): %s, %d kamera, %d zona, ish vaqti %s–%s",
        sector(shop.sector).title, shop.name, len(shop.cameras), sum(len(c.zones) for c in shop.cameras),
        f"{shop.open_at:%H:%M}", f"{shop.close_at:%H:%M}",
    )
    if config.live.enabled:
        logger.info("Jonli monitor hozircha faqat o'quv markaz rejimida ishlaydi")
    detector = YoloxOnnxDetector(config.detector)
    if box is not None:
        box.detector = detector
    face_engine = None
    if config.faces.enabled and any(z.identify for c in shop.cameras for z in c.zones):
        from .faces import OpenCvFaceEngine

        face_engine = OpenCvFaceEngine(config.faces)
        logger.info("Xodimlarni yuzidan tanish: YOQILGAN (ro'yxatda %d kishi)", len(storage.list_teachers()))
    run_shop_worker(
        config, storage, detector, stop,
        notify=_alert_sender(config), face_engine=face_engine,
        on_readers=box.attach if box else None,
    )


def _cmd_worker(config: AppConfig, _: argparse.Namespace) -> int:
    from .storage import Storage

    stop = _stop_on_signals()
    with Storage(config.database) as storage:
        _run_worker_loop(config, storage, stop)
    return 0


def _cmd_run(config: AppConfig, _: argparse.Namespace) -> int:
    """Hammasi bitta jarayonda: worker + agent/dashboard server + avtomatik hisobotlar (monoblok uchun)."""
    import uvicorn

    from .autoreport import run_scheduler
    from .server import create_app
    from .storage import Storage
    from .telegram import send_message

    stop = _stop_on_signals()
    with Storage(config.database) as storage:
        server = uvicorn.Server(uvicorn.Config(
            create_app(config, storage), host=config.server.host, port=config.server.port,
            log_level="warning",
        ))
        # Agent/dashboard serveri — o'quv markaz uchun (sinf kompyuterlari, o'qituvchi bahosi).
        threads = [] if config.is_shop else [threading.Thread(target=server.run, name="server", daemon=True)]
        if config.autoreport.enabled and config.telegram is not None:
            telegram = config.telegram
            threads.append(threading.Thread(
                target=bound(telegram.language, run_scheduler), name="autoreport", daemon=True,
                args=(config, storage, stop, lambda text: send_message(telegram.bot_token, telegram.chat_id, text)),
            ))
            logger.info("Avtomatik hisobot: har kuni %s", f"{config.autoreport.daily_at:%H:%M}")
        elif config.autoreport.enabled:
            logger.warning("telegram bo'limi yo'q — avtomatik hisobot yuborilmaydi")
        box, bot_thread = _start_bot(config, storage, stop)
        if bot_thread is not None:
            threads.append(bot_thread)
        for thread in threads:
            thread.start()
        if not config.is_shop:
            logger.info("Server: http://%s:%d (dashboard: /dashboard)", config.server.host, config.server.port)
        try:
            _run_worker_loop(config, storage, stop, box)
        finally:
            stop.set()
            server.should_exit = True
            for thread in threads:
                thread.join(timeout=10)
    return 0


def _start_live(config: AppConfig):  # noqa: ANN202 — ixtiyoriy (hub, server) juftligi
    if not config.live.enabled:
        return None, None
    from .live import LiveHub
    from .live_server import LiveServer

    hub = LiveHub(config.rooms, jpeg_quality=config.live.jpeg_quality)
    server = LiveServer(hub, config.live)
    server.start()
    suffix = "?token=***" if config.live.token else ""
    logger.info("Jonli monitor: http://%s:%d/%s", config.live.host, server.port, suffix)
    return hub, server


def _cmd_server(config: AppConfig, _: argparse.Namespace) -> int:
    if not _education_only(config, "server"):
        return 2
    import uvicorn

    from .server import create_app
    from .storage import Storage

    with Storage(config.database) as storage:
        if config.dashboard.enabled:
            logger.info("Dashboard: http://%s:%d/dashboard", config.server.host, config.server.port)
        uvicorn.run(create_app(config, storage), host=config.server.host, port=config.server.port)
    return 0


def _send_or_print(config: AppConfig, text: str, send: bool) -> int:
    from .telegram import send_message

    sys.stdout.write(text + "\n")
    if not send:
        return 0
    if config.telegram is None:
        logger.error("config.yaml da telegram bo'limi yo'q")
        return 1
    send_message(config.telegram.bot_token, config.telegram.chat_id, text)
    logger.info("Telegram'ga yuborildi")
    return 0


def _parse_day(config: AppConfig, value: str | None) -> date:
    return date.fromisoformat(value) if value else datetime.now(config.tz).date()


def _cmd_report(config: AppConfig, args: argparse.Namespace) -> int:
    from .autoreport import daily_text
    from .storage import Storage

    with Storage(config.database) as storage:
        text = daily_text(config, storage, _parse_day(config, args.date))
    return _send_or_print(config, text, args.send)


def _education_only(config: AppConfig, command: str) -> bool:
    if config.is_shop:
        logger.error("`%s` faqat o'quv markaz rejimida ishlaydi (business: education)", command)
        return False
    return True


def _cmd_rating(config: AppConfig, args: argparse.Namespace) -> int:
    if not _education_only(config, "rating"):
        return 2
    from .autoreport import rating_text
    from .storage import Storage

    with Storage(config.database) as storage:
        text = rating_text(config, storage, _parse_day(config, args.date), args.days)
    return _send_or_print(config, text, args.send)


def _cmd_prune(config: AppConfig, args: argparse.Namespace) -> int:
    from .storage import Storage

    cutoff = datetime.now(config.tz).timestamp() - args.days * 86400
    with Storage(config.database) as storage:
        removed = storage.prune_before(cutoff)
    logger.info("%d kundan eski %d ta yozuv o'chirildi", args.days, removed)
    return 0


def _cmd_check_schedule(config: AppConfig, _: argparse.Namespace) -> int:
    if config.is_shop:
        logger.info("Do'kon rejimida dars jadvali yo'q — ish vaqti: %s–%s",
                    f"{config.shop.open_at:%H:%M}", f"{config.shop.close_at:%H:%M}")
        return 0
    from .schedule import load_schedule

    lessons = load_schedule(config.schedule_file, [r.id for r in config.rooms])
    logger.info("Jadval to'g'ri: %d ta dars", len(lessons))
    return 0


def _parse_channels(text: str) -> range:
    first, _, last = text.partition("-")
    start, end = int(first), int(last or first)
    if not 1 <= start <= end <= 256:
        raise ValueError("--channels: masalan 1-32")
    return range(start, end + 1)


def _cmd_scan(args: argparse.Namespace, env: dict[str, str]) -> int:
    """config.yaml shart emas: NVR kanallari yoki IP oralig'idagi kameralarni topib, surat va shablon beradi."""
    import getpass
    from functools import partial

    import cv2

    from .camera import _default_opener
    from .scan import (
        SCAN_TIMEOUT_MS,
        host_range,
        label_snapshot,
        rooms_yaml,
        scan_cameras,
        scan_channels,
    )

    try:
        password = env.get("CAM_PASSWORD") or getpass.getpass(f"{args.user} paroli (ko'rinmaydi): ")
    except (EOFError, KeyboardInterrupt):
        logger.error("Parol kiritilmadi (yoki .env da CAM_PASSWORD yozing)")
        return 1
    opener = partial(_default_opener, timeout_ms=SCAN_TIMEOUT_MS)
    if args.command == "scan-nvr":
        channels = _parse_channels(args.channels)
        logger.info("%s tekshirilmoqda, kanallar %d-%d...", args.host, channels[0], channels[-1])
        results = scan_channels(opener, args.host, args.user, password, channels, args.port)
        host, prefix = args.host, "kanal"
    else:
        hosts = host_range(args.ip_from, args.ip_to)
        logger.info("%s — %s oralig'i tekshirilmoqda (%d ta IP)...", args.ip_from, args.ip_to, len(hosts))
        results = scan_cameras(opener, hosts, args.user, password, args.port)
        host, prefix = "", "kamera"
    if not results:
        logger.error(
            "Hech narsa topilmadi. Tekshiring: IP to'g'rimi (ping), login/parol, "
            "RTSP yoqilganmi, monoblok shu tarmoqdami (kabel bilan)."
        )
        return 1
    args.out.mkdir(parents=True, exist_ok=True)
    for result in results:
        name = result.host.replace(".", "-") if result.host else f"{result.channel:02d}"
        cv2.imwrite(str(args.out / f"{prefix}-{name}.jpg"), label_snapshot(result))
    template = args.out / "rooms.yaml"
    template.write_text(rooms_yaml(results, host, args.user, args.port, args.snapshot), encoding="utf-8")
    logger.info("Topildi: %d. Suratlar: %s", len(results), args.out)
    logger.info("config.yaml uchun shablon: %s — suratga qarab har biriga xona nomini yozing", template)
    return 0


def _default_config(path: Path, env: dict[str, str]) -> AppConfig:
    from .config import parse_config
    from .panel.files import BASE_CONFIG

    raw = {
        **BASE_CONFIG,
        "dashboard": {"enabled": False},
        "rooms": [{"id": "default", "name": "default", "camera_url": "0", "teacher_zone": [[0, 0], [1, 0], [1, 1]]}],
    }
    return parse_config(raw, path.resolve().parent, env)


def _cmd_print_port(config: AppConfig, _: argparse.Namespace) -> int:
    """O'rnatish skripti uchun (firewall qoidasi): server portini chiqaradi."""
    sys.stdout.write(f"{config.server.port}\n")
    return 0


def _positive_seconds(text: str) -> float:
    value = float(text)
    if not 0.5 <= value <= 3600:
        raise argparse.ArgumentTypeError("0.5 dan 3600 gacha soniya")
    return value


def _eval_dir(config: AppConfig, room_id: str) -> Path:
    return config.database.parent / "eval" / room_id


def _cmd_eval_capture(config: AppConfig, args: argparse.Namespace) -> int:
    from .camera import _default_opener
    from .evaluate import EvalError, capture_frames

    room = config.room(args.room)
    out = _eval_dir(config, room.id)
    try:
        written = capture_frames(room.camera_url, out, args.count, args.every, _default_opener)
    except EvalError as exc:
        logger.error("%s", exc)
        return 1
    logger.info("%d ta kadr saqlandi: %s", len(written), out)
    logger.info("Endi %s faylida har kadrga teacher=1 (zonada o'qituvchi bor) yoki 0 yozing", out / "labels.csv")
    return 0


def _cmd_eval(config: AppConfig, args: argparse.Namespace) -> int:
    from .detector import YoloxOnnxDetector
    from .evaluate import EvalError, evaluate, format_report, load_labels, read_images

    room = config.room(args.room)
    try:
        samples = read_images(load_labels(_eval_dir(config, room.id) / "labels.csv"))
    except EvalError as exc:
        logger.error("%s", exc)
        return 1
    if not samples:
        logger.error("Belgilangan kadr yo'q — labels.csv da teacher ustunini to'ldiring")
        return 1
    detector = YoloxOnnxDetector(config.detector)
    plain = config.quality.model_copy(update={"zone_focus": False})
    focused = config.quality.model_copy(update={"zone_focus": True})
    report = format_report({
        "Oddiy": evaluate(samples, room, detector, plain),
        "Aniq zona": evaluate(samples, room, detector, focused),
    })
    sys.stdout.write(f"{room.name}: {len(samples)} ta belgilangan kadr\n{report}\n")
    return 0


TELEGRAM_COMMANDS = frozenset({"worker", "run", "report", "rating"})
COMMANDS = {
    "print-port": _cmd_print_port,
    "download-model": _cmd_download_model,
    "check-camera": _cmd_check_camera,
    "check-schedule": _cmd_check_schedule,
    "worker": _cmd_worker,
    "run": _cmd_run,
    "server": _cmd_server,
    "report": _cmd_report,
    "rating": _cmd_rating,
    "prune": _cmd_prune,
    "eval-capture": _cmd_eval_capture,
    "eval": _cmd_eval,
    **cli_faces.COMMANDS,
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="kamerachi", description="Sinf kameralari tahlili")
    parser.add_argument("--config", type=Path, default=Path("config.yaml"))
    parser.add_argument("-v", "--verbose", action="store_true")
    parser.add_argument("--log-file", type=Path, help="log faylga (5 MB dan oshsa aylanadi, 3 ta nusxa)")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("download-model", help="Odam va yuz modellarini yuklash")
    cam = sub.add_parser("check-camera", help="Kameradan kadr olib, zona bilan snapshot saqlash")
    cam.add_argument("--room", required=True, help="o'quv markazda xona id, do'konda kamera id")
    sub.add_parser("check-schedule", help="Dars jadvalini tekshirish")
    sub.add_parser("print-port", help=argparse.SUPPRESS)
    scan = sub.add_parser("scan-nvr", help="NVR/DVR kanallarini tekshirish va har biridan surat (config shart emas)")
    scan.add_argument("--host", required=True, help="NVR (yoki kamera) IP manzili")
    scan.add_argument("--user", default="admin")
    scan.add_argument("--port", type=int, default=554, help="RTSP port")
    scan.add_argument("--channels", default="1-32", help="masalan 1-32")
    scan.add_argument("--out", type=Path, default=Path("data/scan"))
    scan.add_argument("--snapshot", action="store_true",
                        help="shablonda video o'rniga surat manzili (Wi-Fi uchun)")
    cams = sub.add_parser("scan-cameras", help="IP oralig'idagi kameralarni topish va har biridan surat (NVR'siz)")
    cams.add_argument("--from", dest="ip_from", required=True, help="masalan 192.168.1.2")
    cams.add_argument("--to", dest="ip_to", required=True, help="masalan 192.168.1.254")
    cams.add_argument("--user", default="admin")
    cams.add_argument("--port", type=int, default=554, help="RTSP port")
    cams.add_argument("--out", type=Path, default=Path("data/scan"))
    cams.add_argument("--snapshot", action="store_true",
                        help="shablonda video o'rniga surat manzili (Wi-Fi uchun)")
    sub.add_parser("run", help="Hammasi birga: worker + server + avtomatik hisobot (monoblok uchun)")
    sub.add_parser("worker", help="Kameralarni doimiy tahlil qilish")
    sub.add_parser("server", help="Kompyuter agentlari uchun HTTP server")
    rep = sub.add_parser("report", help="Kunlik hisobot")
    rep.add_argument("--date", help="YYYY-MM-DD (standart: bugun)")
    rep.add_argument("--send", action="store_true", help="Telegram'ga yuborish")
    rat = sub.add_parser("rating", help="O'qituvchilar reytingi (davr bo'yicha o'rtacha baho)")
    rat.add_argument("--days", type=int, choices=range(1, 367), metavar="1..366", default=7)
    rat.add_argument("--date", help="Davr oxirgi kuni YYYY-MM-DD (standart: bugun)")
    rat.add_argument("--send", action="store_true", help="Telegram'ga yuborish")
    prune = sub.add_parser("prune", help="Eski yozuvlarni o'chirish")
    prune.add_argument("--days", type=int, default=180)
    cap = sub.add_parser("eval-capture", help="Aniqlikni o'lchash uchun kameradan kadrlar yig'ish (data/eval/XONA)")
    cap.add_argument("--room", required=True)
    cap.add_argument("--count", type=int, default=60, choices=range(1, 1001), metavar="1..1000")
    cap.add_argument("--every", type=_positive_seconds, default=30.0, help="kadrlar orasidagi soniya (0.5..3600)")
    ev = sub.add_parser("eval", help="Belgilangan kadrlarda aniqlik: oddiy va aniq zona tahlilini solishtirish")
    ev.add_argument("--room", required=True)
    cli_faces.add_parsers(sub)
    from .demo.cli import add_parser as add_demo_parser
    from .panel.main import add_parser as add_panel_parser

    add_panel_parser(sub)
    add_demo_parser(sub)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    # Windows: chiqish faylga yo'naltirilsa kodlash cp1251 bo'ladi — emoji/maxsus belgi yiqitmasin.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    handlers: list[logging.Handler] = [logging.StreamHandler()]
    if args.log_file is not None:
        from logging.handlers import RotatingFileHandler

        args.log_file.parent.mkdir(parents=True, exist_ok=True)
        handlers = [RotatingFileHandler(args.log_file, maxBytes=5_000_000, backupCount=3, encoding="utf-8")]
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=handlers,
    )
    # httpx INFO darajasida so'rov URL'ini yozadi — Telegram URL'ida bot token bor.
    for noisy in ("httpx", "httpcore"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    from .detector import DetectorError
    from .enroll import EnrollError
    from .faces import FaceError
    from .telegram import TelegramError

    try:
        # .env config.yaml yonida bo'lsa o'qiladi (Windows'da `source .env` yo'q).
        env = load_env(args.config.parent / ".env")
        if args.command in ("scan-nvr", "scan-cameras"):
            return _cmd_scan(args, env)
        if args.command == "demo":  # haqiqiy config.yaml ga tegmaydi — alohida papka
            from .demo.cli import run_demo

            return run_demo(args.config, args)
        if args.command == "panel":  # config.yaml hali yo'q yoki to'liq emas bo'lsa ham ochiladi
            from .panel.main import run_panel

            return run_panel(args.config, args)
        if args.command == "download-model" and not args.config.is_file():
            # Yangi o'rnatish: config.yaml hali yo'q (panel yaratadi) — standart model yo'llari.
            config = _default_config(args.config, env)
        else:
            config = load_config(args.config, env)
        # Telegram'ga matn yuboradigan buyruqlar Telegram tilida; dashboard (server, run dagi server oqimi) o'zbekcha
        if config.demo and args.command in ("worker", "run"):
            logger.error("Bu demo config — kuzatuv ishga tushmaydi. Demo: `kamerachi demo`")
            return 2
        if args.command in TELEGRAM_COMMANDS and config.telegram is not None:
            use_language(config.telegram.language)
        return COMMANDS[args.command](config, args)
    except (
        ConfigError, ValueError, KeyError, DetectorError, TelegramError, FaceError, EnrollError
    ) as exc:
        logger.error("%s", exc)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
