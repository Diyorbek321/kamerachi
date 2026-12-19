import json
import threading
from datetime import datetime
from zoneinfo import ZoneInfo

import httpx
import numpy as np

from kamerachi.bot import COMMAND_COOLDOWN_SEC, CommandBot, Reply, parse_command, run_bot
from kamerachi.bot_status import ReaderBox, make_handlers, rooms_now, shop_now, today_report
from kamerachi.camera import Frame
from kamerachi.config import AppConfig
from kamerachi.storage import PresenceSample, Storage
from tests.shop_fixtures import shop_config
from tests.test_worker import FakeDetector, FakeReader

TZ = ZoneInfo("Asia/Tashkent")
NOW = datetime(2026, 11, 12, 12, 0, tzinfo=TZ).timestamp()
IMAGE = np.full((100, 200, 3), 120, np.uint8)


def _msg(text: str, chat: int = 42, update_id: int = 1) -> dict:
    return {"update_id": update_id, "message": {"chat": {"id": chat}, "text": text}}


# ---------- buyruqni ajratish ----------

def test_parse_command_only_from_allowed_chat() -> None:
    assert parse_command(_msg("/hozir")["message"], "42") == "hozir"
    assert parse_command(_msg("/Bugun@KamerachiBot extra")["message"], "42") == "bugun"
    assert parse_command(_msg("/hozir", chat=7)["message"], "42") is None  # begona chat
    assert parse_command(_msg("salom")["message"], "42") is None
    assert parse_command({"chat": "x", "text": "/hozir"}, "42") is None


class Recorder:
    def __init__(self) -> None:
        self.sent: list[tuple[str, bytes | None]] = []

    def __call__(self, text: str, photo: bytes | None) -> None:
        self.sent.append((text, photo))


def test_bot_dispatch_cooldown_unknown_and_errors() -> None:
    clock = [0.0]
    send = Recorder()
    calls = []

    def boom() -> list[Reply]:
        raise RuntimeError("baza yo'q")

    bot = CommandBot("42", {"hozir": lambda: calls.append(1) or [Reply("ok", b"jpg")], "bugun": boom},
                     send, clock=lambda: clock[0])
    bot.handle(_msg("/hozir"))
    bot.handle(_msg("/hozir"))  # cooldown
    clock[0] = COMMAND_COOLDOWN_SEC + 1
    bot.handle(_msg("/hozir"))
    bot.handle(_msg("/hozir", chat=99))  # begona — jim
    bot.handle(_msg("/bugun"))
    bot.handle(_msg("/qwerty"))
    bot.handle(_msg("/yordam"))
    bot.handle({"update_id": 5})
    assert len(calls) == 2
    texts = [t for t, _ in send.sent]
    assert texts[:2] == ["ok", "ok"] and send.sent[0][1] == b"jpg"
    assert "Xatolik" in texts[2] and "Noma'lum buyruq" in texts[3] and "/hozir" in texts[4]
    assert len(send.sent) == 5


# ---------- uzun so'rov sikli ----------

def test_run_bot_skips_backlog_and_recovers_from_errors() -> None:
    stop = threading.Event()
    requests = []
    batches = [
        httpx.Response(200, json={"ok": True, "result": [_msg("/hozir", update_id=10)]}),  # eski — bajarilmaydi
        httpx.Response(502, json={"ok": False, "description": "Bad Gateway"}),
        httpx.Response(200, json={"ok": True, "result": [_msg("/hozir", update_id=11), _msg("/yordam", update_id=12)]}),
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(dict(request.url.params))
        if not batches:
            stop.set()
            return httpx.Response(200, json={"ok": True, "result": []})
        return batches.pop(0)

    send = Recorder()
    bot = CommandBot("42", {"hozir": lambda: [Reply("holat")]}, send)
    waits = []
    stop.wait = lambda t=None: waits.append(t) or stop.is_set()  # type: ignore[method-assign]
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        run_bot("TOKEN", bot, stop, client=client)
    assert [t for t, _ in send.sent][0] == "holat" and len(send.sent) == 2
    assert requests[0]["offset"] == "-1" and requests[0]["timeout"] == "0"
    assert requests[-1]["offset"] == "13"
    assert waits == [1.0]
    assert json.loads(requests[0]["allowed_updates"]) == ["message"]


# ---------- /hozir va /bugun ----------

def test_shop_now_lists_cameras_counts_and_photos() -> None:
    config = shop_config()
    box = ReaderBox()
    box.attach({"kassa-cam": FakeReader("kassa-cam", "", Frame(IMAGE, NOW - 2)),
                "zal-cam": FakeReader("zal-cam", "", Frame(IMAGE, NOW - 600))})  # eskirgan
    box.detector = FakeDetector(())
    with Storage(":memory:") as storage:
        storage.add_zone_counts("kassa-cam", NOW - 5, {"kassa": 1, "navbat": 3})
        replies = shop_now(config, storage, box, NOW)
    text = replies[0].text
    assert "Baraka market" in text and "ochiq" in text
    assert "🟢 Kassa kamerasi: Kassa — 1 kishi, Navbat — 3 kishi" in text
    assert "🔴 Zal kamerasi: kadr yo'q" in text
    assert len(replies) == 2 and replies[1].photo[:2] == b"\xff\xd8"


def test_rooms_now_for_education() -> None:
    config = AppConfig.model_validate({"rooms": [
        {"id": "r1", "name": "101-xona", "camera_url": "0", "teacher_zone": [[0, 0], [1, 0], [1, 1]]},
        {"id": "r2", "name": "102-xona", "camera_url": "1", "teacher_zone": [[0, 0], [1, 0], [1, 1]]},
        {"id": "r3", "name": "103-xona", "camera_url": "2", "teacher_zone": [[0, 0], [1, 0], [1, 1]]},
    ]})
    box = ReaderBox()
    box.attach({rid: FakeReader(rid, "", Frame(IMAGE, NOW - 1)) for rid in ("r1", "r2")})
    with Storage(":memory:") as storage:
        storage.add_presence(PresenceSample("r1", NOW - 3, 14, 1, teacher="Anvar"))
        text = rooms_now(config, storage, box, NOW)[0].text
    assert "101-xona: 14 kishi, o'qituvchi: Anvar" in text
    assert "102-xona: kamera ishlayapti, sanoq hali yo'q" in text
    assert "🔴 103-xona" in text


def test_today_report_and_handlers() -> None:
    config = shop_config()
    with Storage(":memory:") as storage:
        (reply,) = today_report(config, storage, NOW)
        assert reply.text.startswith("⏱ Hozirgacha (12:00)") and "Baraka market" in reply.text
        handlers = make_handlers(config, storage, ReaderBox(), clock=lambda: NOW)
        assert set(handlers) == {"hozir", "bugun", "hafta", "oy"}
        assert "haftalik hisobot · 06.11–12.11.2026" in handlers["hafta"]()[0].text
        assert "oylik hisobot · 01.11–12.11.2026" in handlers["oy"]()[0].text
        assert "kadr yo'q" in handlers["hozir"]()[0].text


def test_cli_starts_bot_only_when_configured() -> None:
    from kamerachi.cli import _chain_readers, _start_bot

    stop = threading.Event()
    with Storage(":memory:") as storage:
        assert _start_bot(shop_config(), storage, stop) == (None, None)
        token = "123456:" + "A" * 30
        config = AppConfig.model_validate({**shop_config().model_dump(mode="json"),
                                           "telegram": {"bot_token": token, "chat_id": "1"}})
        box, thread = _start_bot(config, storage, stop)
        assert isinstance(box, ReaderBox) and thread is not None and not thread.is_alive()
        off = AppConfig.model_validate({**config.model_dump(mode="json"),
                                        "telegram": {"bot_token": token, "chat_id": "1", "commands": False}})
        assert _start_bot(off, storage, stop) == (None, None)
    got = []
    assert _chain_readers(None, None) is None
    _chain_readers(got.append, None, lambda r: got.append(len(r)))({"a": 1})
    assert got == [{"a": 1}, 1]


def test_no_unblurred_photo_without_detector() -> None:
    box = ReaderBox()
    box.attach({"kassa-cam": FakeReader("kassa-cam", "", Frame(IMAGE, NOW - 2))})
    with Storage(":memory:") as storage:
        replies = shop_now(shop_config(), storage, box, NOW)
        assert len(replies) == 1  # matn bor, rasm yo'q
        off = AppConfig.model_validate({**shop_config().model_dump(mode="json"), "privacy": {"blur_faces": False}})
        assert len(shop_now(off, storage, box, NOW)) == 2
