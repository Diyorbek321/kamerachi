import base64
import time
from pathlib import Path

import cv2
import numpy as np
from fastapi.testclient import TestClient

from kamerachi.faces import FaceBox
from kamerachi.panel.app import create_panel
from kamerachi.panel.cameras import FoundCamera

from .panel_fixtures import PASSWORD, ROOM, H, FakeOpener, make_ctx, logged_in


# ---------- kirish va xavfsizlik ----------

def test_first_run_setup_then_login(tmp_path: Path) -> None:
    ctx = make_ctx(tmp_path)
    client = TestClient(create_panel(ctx))
    assert client.get("/api/auth/state").json()["data"] == {"password_set": False, "logged_in": False}
    assert client.post("/api/auth/setup", json={"password": "short"}, headers=H).status_code == 422
    assert client.post("/api/auth/setup", json={"password": PASSWORD}, headers=H).status_code == 200
    assert client.get("/api/auth/state").json()["data"]["logged_in"] is True
    # Ikkinchi marta o'rnatib bo'lmaydi (parolni tortib olish yo'q)
    assert client.post("/api/auth/setup", json={"password": "boshqa-parol"}, headers=H).status_code == 409


def test_api_requires_session(tmp_path: Path) -> None:
    client = TestClient(create_panel(make_ctx(tmp_path)))
    for path in ("/api/overview", "/api/rooms", "/api/settings", "/api/log", "/api/teachers"):
        assert client.get(path).status_code == 401


def test_mutations_require_csrf_header(tmp_path: Path) -> None:
    client = logged_in(make_ctx(tmp_path))
    assert client.post("/api/rooms", json=ROOM).status_code == 403
    assert client.post("/api/auth/login", json={"password": PASSWORD}).status_code == 403


def test_login_lockout(tmp_path: Path) -> None:
    ctx = make_ctx(tmp_path)
    ctx.passwords.set_password(PASSWORD)
    client = TestClient(create_panel(ctx))
    for _ in range(5):
        assert client.post("/api/auth/login", json={"password": "noto'g'ri-parol"}, headers=H).status_code == 401
    assert client.post("/api/auth/login", json={"password": PASSWORD}, headers=H).status_code == 429


def test_logout_and_password_change(tmp_path: Path) -> None:
    ctx = make_ctx(tmp_path)
    client = logged_in(ctx)
    bad = client.post("/api/auth/password", json={"old": "xato-parol", "new": "yangi-parol-1"}, headers=H)
    assert bad.status_code == 401
    ok = client.post("/api/auth/password", json={"old": PASSWORD, "new": "yangi-parol-1"}, headers=H)
    assert ok.status_code == 200 and ctx.passwords.verify("yangi-parol-1")
    client.post("/api/auth/logout", headers=H)
    assert client.get("/api/overview").status_code == 401


def test_index_and_static(tmp_path: Path) -> None:
    client = TestClient(create_panel(make_ctx(tmp_path)))
    page = client.get("/")
    assert page.status_code == 200 and "Content-Security-Policy" in page.headers
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/static/../app.py").status_code == 404
    assert client.get("/static/secret.txt").status_code == 404


def test_body_limit(tmp_path: Path) -> None:
    client = logged_in(make_ctx(tmp_path))
    big = client.post("/api/rooms", content=b"x" * 1_100_000, headers={**H, "content-type": "application/json"})
    assert big.status_code == 413


# ---------- kameralar ----------

def test_room_crud_stores_password_in_env_only(tmp_path: Path) -> None:
    ctx = make_ctx(tmp_path)
    client = logged_in(ctx)
    created = client.post("/api/rooms", json=ROOM, headers=H)
    assert created.status_code == 200, created.text
    view = created.json()["data"]
    assert view["password_set"] is True and "password" not in view
    config_text = (tmp_path / "config.yaml").read_text()
    assert "p@ss" not in config_text and "${CAM_F2_201_PASSWORD}" in config_text
    assert ctx.env_file.values()["CAM_F2_201_PASSWORD"] == "p%40ss%231"
    assert ctx.config_file.load().rooms[0].camera_url.endswith("@192.168.1.21:554/Streaming/Channels/101")

    # tahrirlash: parol bo'sh — eskisi qoladi
    edited = client.put("/api/rooms/f2-201", json={**ROOM, "name": "Yangi nom", "password": ""}, headers=H)
    assert edited.status_code == 200 and edited.json()["data"]["name"] == "Yangi nom"
    assert ctx.env_file.values()["CAM_F2_201_PASSWORD"] == "p%40ss%231"

    assert client.get("/api/rooms").json()["data"][0]["host"] == "192.168.1.21"
    assert client.delete("/api/rooms/f2-201", headers=H).status_code == 200
    assert client.get("/api/rooms").json()["data"] == []
    assert client.delete("/api/rooms/f2-201", headers=H).status_code == 404


def test_room_requires_password_and_valid_fields(tmp_path: Path) -> None:
    client = logged_in(make_ctx(tmp_path))
    assert client.post("/api/rooms", json={**ROOM, "password": ""}, headers=H).status_code == 422
    assert client.post("/api/rooms", json={**ROOM, "id": "Bad Id"}, headers=H).status_code == 422
    assert client.post("/api/rooms", json={**ROOM, "host": "a/b"}, headers=H).status_code == 422


def test_camera_test_and_snapshot(tmp_path: Path) -> None:
    opener = FakeOpener()
    ctx = make_ctx(tmp_path, opener=opener)
    client = logged_in(ctx)
    tested = client.post("/api/camera/test", json=ROOM, headers=H)
    assert tested.status_code == 200
    data = tested.json()["data"]
    assert (data["width"], data["height"], data["face_ready"]) == (640, 360, False)
    assert data["image"].startswith("data:image/jpeg;base64,")
    assert "p%40ss%231@" in opener.urls[-1]

    client.post("/api/rooms", json=ROOM, headers=H)
    snap = client.get("/api/rooms/f2-201/snapshot")
    assert snap.status_code == 200 and snap.headers["content-type"] == "image/jpeg"
    assert "p%40ss%231@" in opener.urls[-1]  # .env dagi parol qo'yildi
    # saqlangan parol bilan test (parol maydoni bo'sh)
    assert client.post("/api/camera/test", json={**ROOM, "password": "", "room_id": "f2-201"}, headers=H).status_code == 200
    assert "p%40ss%231@" in opener.urls[-1]


def test_camera_unreachable(tmp_path: Path) -> None:
    client = logged_in(make_ctx(tmp_path, opener=FakeOpener(image=None)))
    response = client.post("/api/camera/test", json=ROOM, headers=H)
    assert response.status_code == 502 and "kadr olinmadi" in response.json()["error"]
    assert client.get("/api/rooms/nope/snapshot").status_code == 404


def test_zone(tmp_path: Path) -> None:
    ctx = make_ctx(tmp_path)
    client = logged_in(ctx)
    client.post("/api/rooms", json=ROOM, headers=H)
    zone = [[0.1, 0.1], [0.9, 0.1], [0.5, 0.5]]
    assert client.put("/api/rooms/f2-201/zone", json={"zone": zone}, headers=H).status_code == 200
    assert ctx.config_file.load().rooms[0].teacher_zone == ((0.1, 0.1), (0.9, 0.1), (0.5, 0.5))
    assert client.put("/api/rooms/f2-201/zone", json={"zone": [[0, 0], [2, 0], [1, 1]]}, headers=H).status_code == 422


def _wait_scan(client: TestClient) -> dict:
    for _ in range(100):
        data = client.get("/api/scan").json()["data"]
        if data["state"] != "running":
            return data
        time.sleep(0.02)
    raise AssertionError("qidiruv tugamadi")


def test_scan_and_add(tmp_path: Path, monkeypatch) -> None:  # noqa: ANN001
    ctx = make_ctx(tmp_path)
    client = logged_in(ctx)
    found = (FoundCamera("192.168.1.30", 101, 2560, 1440, b"\xff\xd8jpeg"),)
    monkeypatch.setattr("kamerachi.panel.routes_rooms.scan_work", lambda *a, **k: (lambda: found))
    assert client.post("/api/scan", json={"mode": "ip", "ip_from": "192.168.1.2", "ip_to": "192.168.1.9",
                                          "password": ""}, headers=H).status_code == 422
    started = client.post("/api/scan", json={"mode": "ip", "ip_from": "192.168.1.2", "ip_to": "192.168.1.9",
                                             "user": "kamerachi", "password": "s3cret"}, headers=H)
    assert started.status_code == 200
    data = _wait_scan(client)
    assert data["state"] == "done" and data["found"][0]["host"] == "192.168.1.30"
    assert "s3cret" not in str(data)
    assert client.get("/api/scan/0.jpg").content == b"\xff\xd8jpeg"
    assert client.get("/api/scan/5.jpg").status_code == 404

    added = client.post("/api/scan/0/add", json={"id": "r1", "name": "1-xona"}, headers=H)
    assert added.status_code == 200, added.text
    room = ctx.config_file.load().rooms[0]
    assert room.camera_url == "rtsp://kamerachi:s3cret@192.168.1.30:554/Streaming/Channels/101"
    assert client.get("/api/rooms/r1/snapshot").content == b"\xff\xd8jpeg"  # qidiruv surati keshda


def test_scan_error_state(tmp_path: Path, monkeypatch) -> None:  # noqa: ANN001
    client = logged_in(make_ctx(tmp_path))

    def boom():  # noqa: ANN202
        raise ValueError("IP oralig'i noto'g'ri")

    monkeypatch.setattr("kamerachi.panel.routes_rooms.scan_work", lambda *a, **k: boom)
    client.post("/api/scan", json={"mode": "ip", "ip_from": "10.0.0.1", "ip_to": "10.0.0.2", "password": "x"}, headers=H)
    data = _wait_scan(client)
    assert data["state"] == "error" and "noto'g'ri" in data["message"]


# ---------- umumiy, xizmat, sozlamalar ----------

def test_overview_and_service(tmp_path: Path) -> None:
    ctx = make_ctx(tmp_path)
    client = logged_in(ctx)
    data = client.get("/api/overview").json()["data"]
    assert data["service"] == "stopped" and any("kamera" in w for w in data["warnings"])
    assert client.post("/api/service/start", headers=H).status_code == 409  # xonasiz yoqilmaydi
    client.post("/api/rooms", json=ROOM, headers=H)
    assert client.post("/api/service/start", headers=H).json()["data"]["service"] == "running"
    assert client.post("/api/service/restart", headers=H).status_code == 200
    assert ctx.service.calls == ["start", "stop", "start"]
    assert client.post("/api/service/stop", headers=H).json()["data"]["service"] == "stopped"
    assert client.post("/api/service/hack", headers=H).status_code == 404


def test_overview_merges_live_status(tmp_path: Path) -> None:
    class Resp:
        def raise_for_status(self) -> None: ...
        def json(self):  # noqa: ANN202
            return [{"room_id": "f2-201", "online": True, "persons": 3, "in_zone": 1, "teacher": "Ali"}]

    ctx = make_ctx(tmp_path, live_get=lambda *a, **k: Resp())
    client = logged_in(ctx)
    client.post("/api/rooms", json=ROOM, headers=H)
    ctx.service.state = "running"
    rooms = client.get("/api/overview").json()["data"]["rooms"]
    assert rooms[0]["online"] is True and rooms[0]["teacher"] == "Ali"


def test_overview_reports_config_error(tmp_path: Path) -> None:
    ctx = make_ctx(tmp_path)
    (tmp_path / "config.yaml").write_text("sample_interval_sec: 0\nrooms: []\n", encoding="utf-8")
    data = logged_in(ctx).get("/api/overview").json()["data"]
    assert "sample_interval_sec" in data["config_error"]


def test_settings_roundtrip_and_secret_not_returned(tmp_path: Path) -> None:
    ctx = make_ctx(tmp_path)
    client = logged_in(ctx)
    body = {"faces": False, "posture": True, "badge": True, "badge_color": "green", "autoreport": True,
            "daily_at": "20:30", "sample_interval_sec": 5, "telegram_chat_id": "-100123",
            "telegram_bot_token": "123456:" + "A" * 30}
    assert client.put("/api/settings", json=body, headers=H).status_code == 200
    got = client.get("/api/settings").json()["data"]
    assert got["badge_color"] == "green" and got["faces"] is False and got["daily_at"] == "20:30"
    assert got["telegram_token_set"] is True and "AAAA" not in str(got)
    config = ctx.config_file.validate(ctx.config_file.read_raw())
    assert config.telegram is not None and config.telegram.chat_id == "-100123"
    assert got["telegram_commands"] is True and config.telegram.commands is True
    client.put("/api/settings", json={**body, "telegram_commands": False}, headers=H)
    assert client.get("/api/settings").json()["data"]["telegram_commands"] is False
    assert got["telegram_language"] == "uz"
    client.put("/api/settings", json={**body, "telegram_commands": False, "telegram_language": "ru"}, headers=H)
    assert client.get("/api/settings").json()["data"]["telegram_language"] == "ru"
    assert ctx.config().telegram.language == "ru"
    assert client.put("/api/settings", json={**body, "telegram_language": "en"}, headers=H).status_code == 422
    assert ctx.config_file.validate(ctx.config_file.read_raw()).telegram.commands is False
    assert client.get("/api/settings").json()["data"]["blur_faces"] is True
    client.put("/api/settings", json={**body, "blur_faces": False}, headers=H)
    assert ctx.config_file.validate(ctx.config_file.read_raw()).privacy.blur_faces is False
    assert client.get("/api/settings").json()["data"]["monthly_report"] is True
    client.put("/api/settings", json={**body, "monthly_report": False}, headers=H)
    auto = ctx.config_file.validate(ctx.config_file.read_raw()).autoreport
    assert auto.monthly is False and auto.weekly_rating_weekday is None
    assert client.get("/api/settings").json()["data"]["monthly_report"] is False
    client.put("/api/settings", json={**body, "monthly_report": True}, headers=H)
    assert ctx.config_file.validate(ctx.config_file.read_raw()).autoreport.weekly_rating_weekday == 1
    assert client.put("/api/settings", json={**body, "badge_color": "black"}, headers=H).status_code == 422
    assert client.put("/api/settings", json={**body, "daily_at": "25:00"}, headers=H).status_code == 422


def test_telegram_test(tmp_path: Path) -> None:
    sent = []
    ctx = make_ctx(tmp_path, send_telegram=lambda t, c, text: sent.append((t, c)))
    client = logged_in(ctx)
    assert client.post("/api/telegram/test", headers=H).status_code == 409
    ctx.env_file.update({"TELEGRAM_BOT_TOKEN": "123456:" + "A" * 30, "TELEGRAM_CHAT_ID": "1"})
    assert client.post("/api/telegram/test", headers=H).status_code == 200 and sent


def test_dashboard_token_and_log(tmp_path: Path) -> None:
    ctx = make_ctx(tmp_path)
    client = logged_in(ctx)
    assert client.get("/api/secrets/dashboard").json()["data"]["token"] == "dash-token-aaaaaaaaaaaa"
    ctx.log_path.parent.mkdir(parents=True, exist_ok=True)
    ctx.log_path.write_text("ulandi rtsp://admin:topsecret@1.2.3.4\n", encoding="utf-8")
    text = client.get("/api/log").json()["data"]["text"]
    assert "ulandi" in text and "topsecret" not in text


# ---------- o'qituvchilar va jadval ----------

class FakeFaces:
    def detect(self, frame: np.ndarray) -> tuple[FaceBox, ...]:
        return (FaceBox(10, 10, 80, 80, 0.9, np.zeros(10, dtype=np.float32)),) if frame.mean() > 10 else ()

    def embed(self, frame: np.ndarray, face: FaceBox) -> np.ndarray:
        vector = np.ones(128, dtype=np.float32)
        return vector / np.linalg.norm(vector)


def _photo(bright: bool) -> dict:
    image = np.full((200, 200, 3), 200 if bright else 0, dtype=np.uint8)
    ok, buf = cv2.imencode(".jpg", image)
    return {"name": "a.jpg", "data": "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode()}


def test_enroll_list_delete(tmp_path: Path) -> None:
    ctx = make_ctx(tmp_path, face_engine=lambda config: FakeFaces())
    client = logged_in(ctx)
    client.post("/api/rooms", json=ROOM, headers=H)
    weak = client.post("/api/teachers", json={"name": "Ali", "photos": [_photo(True), _photo(False)]}, headers=H)
    assert weak.json()["data"]["enrolled"] is False
    photos = [_photo(True)] * 3 + [_photo(False)]
    ok = client.post("/api/teachers", json={"name": "Aliyev Anvar", "photos": photos}, headers=H).json()["data"]
    assert ok["enrolled"] is True and ok["samples"] == 3
    assert [p["ok"] for p in ok["photos"]] == [True, True, True, False]
    assert client.get("/api/teachers").json()["data"] == [{"name": "Aliyev Anvar", "samples": 3}]
    assert client.delete("/api/teachers/Aliyev Anvar", headers=H).status_code == 200
    assert client.delete("/api/teachers/Aliyev Anvar", headers=H).status_code == 404
    bad = client.post("/api/teachers", json={"name": "X", "photos": [{"name": "a", "data": "@@@"}]}, headers=H)
    assert bad.status_code == 422


def test_schedule_roundtrip_and_validation(tmp_path: Path) -> None:
    ctx = make_ctx(tmp_path)
    client = logged_in(ctx)
    client.post("/api/rooms", json=ROOM, headers=H)
    row = {"room_id": "f2-201", "weekday": "du", "start": "14:00", "end": "15:30", "teacher": "Ali", "group": "G1"}
    saved = client.put("/api/schedule", json={"rows": [row]}, headers=H)
    assert saved.status_code == 200 and saved.json()["data"]["lessons"] == 1
    data = client.get("/api/schedule").json()["data"]
    assert data["rows"] == [row] and data["rooms"] == [{"id": "f2-201", "name": "201-xona"}]
    bad = client.put("/api/schedule", json={"rows": [{**row, "room_id": "nope"}]}, headers=H)
    assert bad.status_code == 422
    bad_time = client.put("/api/schedule", json={"rows": [{**row, "end": "13:00"}]}, headers=H)
    assert bad_time.status_code == 422
    assert client.get("/api/schedule").json()["data"]["rows"] == [row]  # buzuq jadval yozilmadi


# ---------- xavfsizlik (regressiya) ----------

def test_secret_cannot_leak_via_room_name_or_custom_url(tmp_path: Path) -> None:
    ctx = make_ctx(tmp_path)
    ctx.env_file.update({"TELEGRAM_BOT_TOKEN": "123456:" + "S" * 30})
    client = logged_in(ctx)
    assert client.post("/api/rooms", json={**ROOM, "name": "${TELEGRAM_BOT_TOKEN}"}, headers=H).status_code == 422
    leak = {"id": "x1", "name": "x", "kind": "custom",
            "raw": "http://evil/ISAPI/Streaming/channels/1/picture?t=${TELEGRAM_BOT_TOKEN}"}
    assert client.post("/api/rooms", json=leak, headers=H).status_code == 422
    assert client.post("/api/camera/test", json=leak, headers=H).status_code == 422
    for raw in ("file:///etc/passwd", "concat:a|b", "/dev/video0"):
        bad = client.post("/api/camera/test", json={**leak, "raw": raw}, headers=H)
        assert bad.status_code == 422, raw
    assert "SSSS" not in (tmp_path / "config.yaml").read_text() if (tmp_path / "config.yaml").exists() else True


def test_foreign_env_ref_in_saved_url_is_not_used_as_password(tmp_path: Path) -> None:
    from kamerachi.panel.rooms import parse_url

    assert parse_url("rtsp://u:${TELEGRAM_BOT_TOKEN}@h:554/Streaming/Channels/101").password_var == ""
    assert parse_url("rtsp://u:${CAM_PASSWORD}@h:554/Streaming/Channels/101").password_var == "CAM_PASSWORD"


def test_rejects_foreign_host_header(tmp_path: Path) -> None:
    client = TestClient(create_panel(make_ctx(tmp_path)))
    assert client.get("/api/auth/state", headers={"Host": "evil.example:8070"}).status_code == 403
    assert client.get("/api/auth/state", headers={"Host": "127.0.0.1:8070"}).status_code == 200
    assert client.get("/api/auth/state", headers={"Host": "localhost"}).status_code == 200
    open_client = TestClient(create_panel(make_ctx(tmp_path), allowed_hosts=None))
    assert open_client.get("/api/auth/state", headers={"Host": "192.168.1.5:8070"}).status_code == 200


def test_post_without_content_length_rejected(tmp_path: Path) -> None:
    client = TestClient(create_panel(make_ctx(tmp_path)))

    def chunks():  # noqa: ANN202
        yield b'{"password": "x"}'

    response = client.post("/api/auth/login", content=chunks(), headers=H)
    assert response.status_code == 411


def test_scan_only_local_network(tmp_path: Path) -> None:
    client = logged_in(make_ctx(tmp_path))
    for body in ({"mode": "ip", "ip_from": "8.8.8.1", "ip_to": "8.8.8.9"},
                 {"mode": "ip", "ip_from": "127.0.0.1", "ip_to": "127.0.0.2"},
                 {"mode": "nvr", "host": "evil.example/x@"}):
        assert client.post("/api/scan", json={**body, "password": "x"}, headers=H).status_code == 422


def test_huge_image_is_rejected_not_decoded(tmp_path: Path) -> None:
    import struct
    import zlib

    import kamerachi.panel  # noqa: F401 — piksel chegarasini o'rnatadi

    def png(w: int, h: int) -> bytes:
        raw = b"".join(b"\x00" + b"\x00" * w for _ in range(h))

        def chunk(t: bytes, d: bytes) -> bytes:
            return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))

        return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))

    from kamerachi.photo_enroll import decode_image

    assert decode_image(png(9000, 9000)) is None
    assert decode_image(png(50, 50)) is not None
