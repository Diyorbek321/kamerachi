from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from kamerachi.camera import _default_opener
from kamerachi.cli import main
from kamerachi.config import load_config
from kamerachi.demo.scenario import SCENARIOS, build
from kamerachi.demo.scene import DemoCapture, boxes, layout_of, render
from kamerachi.demo.setup import DEMO_PASSWORD, create_demo, is_demo_dir
from kamerachi.i18n import use_language
from kamerachi.panel.app import create_panel
from kamerachi.panel.main import build_context
from kamerachi.shop.sectors import SECTORS
from kamerachi.storage import Storage

NOW = datetime(2026, 11, 24, 16, 30, tzinfo=ZoneInfo("Asia/Tashkent"))
H = {"X-Kamerachi": "1"}


@pytest.fixture(scope="module")
def demo_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("demo") / "kamerachi-demo"
    create_demo(root, "restaurant", NOW)
    return root


def test_scene_and_capture() -> None:
    image = render("kassa", "queue")
    assert image.shape == (720, 1280, 3)
    assert len(boxes("kassa", "queue")) == 7 and len(boxes("kassa", "empty")) == 3
    assert render("kassa", "closed").mean() < image.mean()  # tungi rejim qorong'iroq
    assert layout_of("demo://zal") == "zal" and layout_of("demo://x") is None and layout_of("rtsp://a") is None
    capture = _default_opener("demo://eshik")
    assert isinstance(capture, DemoCapture) and capture.isOpened() and capture.read()[0]
    capture.release()


def test_create_demo_is_safe_and_idempotent(demo_dir: Path, tmp_path: Path) -> None:
    assert is_demo_dir(demo_dir)
    config = load_config(demo_dir / "config.yaml", env={})
    assert config.demo and config.shop.sector == "restaurant" and config.telegram is None
    before = (demo_dir / "data" / "kamerachi.db").stat().st_mtime
    assert create_demo(demo_dir, "restaurant", NOW) == demo_dir / "config.yaml"  # bor — tegmaydi
    assert (demo_dir / "data" / "kamerachi.db").stat().st_mtime == before
    other = tmp_path / "real"
    other.mkdir()
    (other / "config.yaml").write_text("business: shop\n")
    with pytest.raises(ValueError, match="demo papkasi emas"):
        create_demo(other, "shop", NOW, reset=True)  # haqiqiy papka o'chirilmaydi
    assert (other / "config.yaml").is_file()
    copy = tmp_path / "copy"
    create_demo(copy, "shop", NOW)
    (copy / ".env").write_text("TELEGRAM_CHAT_ID=-5\n")
    text = (copy / "config.yaml").read_text().replace("chat_id: ${TELEGRAM_CHAT_ID:-}", "chat_id: ${TELEGRAM_CHAT_ID:-}\n  language: ru")
    (copy / "config.yaml").write_text(text)
    create_demo(copy, "pharmacy", NOW, reset=True)
    assert (copy / ".env").read_text() == "TELEGRAM_CHAT_ID=-5\n"  # demo Telegram sozlamasi saqlanadi
    assert "language: ru" in (copy / "config.yaml").read_text() and "pharmacy" in (copy / "config.yaml").read_text()
    with pytest.raises(ValueError, match="Noma'lum soha"):
        create_demo(tmp_path / "x", "bank", NOW)


@pytest.mark.parametrize("sector_id", sorted(SECTORS))
def test_every_sector_builds_all_scenarios(sector_id: str, tmp_path: Path) -> None:
    root = create_demo(tmp_path / sector_id, sector_id, NOW).parent
    config = load_config(root / "config.yaml", env={})
    with Storage(config.database) as storage:
        messages = {key: build(config, storage, key, NOW) for key in SCENARIOS}
    assert "joyida yo'q" in messages["post_empty"].text and messages["post_empty"].photo
    assert "navbatda 6 kishi" in messages["queue"].text
    assert "yopiq vaqtda odam" in messages["after_hours"].text and messages["after_hours"].clip
    assert "uzilgan" in messages["camera_offline"].text
    daily = messages["daily"].text
    assert "kunlik hisobot" in daily and "Kirdi:" in daily and "Dilnoza" in daily and "ma'lumot yo'q" not in daily
    assert "haftalik hisobot" in messages["weekly"].text and "Xodimlar reytingi" in messages["weekly"].text


def test_scenarios_follow_telegram_language(demo_dir: Path) -> None:
    config = load_config(demo_dir / "config.yaml", env={})
    use_language("ru")
    try:
        with Storage(config.database) as storage:
            assert "отсутствует на месте" in build(config, storage, "post_empty", NOW).text
    finally:
        use_language("uz")
    with pytest.raises(ValueError):
        build(config, None, "nope", NOW)  # type: ignore[arg-type]


def test_panel_demo_api(demo_dir: Path) -> None:
    ctx = build_context(demo_dir / "config.yaml")
    sent = []
    client = TestClient(create_panel(ctx))
    assert client.post("/api/auth/login", json={"password": DEMO_PASSWORD}, headers=H).status_code == 200
    state = client.get("/api/demo").json()["data"]
    assert state["demo"] is True and state["telegram"] is False and len(state["scenarios"]) == len(SCENARIOS)
    got = client.post("/api/demo/after_hours", headers=H).json()["data"]
    assert got["sent"] is False and got["image"].startswith("data:image/gif;base64,")
    assert client.post("/api/demo/nope", headers=H).status_code == 404
    assert client.post("/api/service/start", headers=H).status_code == 409
    assert client.get("/api/overview").json()["data"]["warnings"] == []
    assert client.get("/api/rooms/kassa/snapshot").headers["content-type"] == "image/jpeg"
    assert client.get("/api/shop/report?span=week").status_code == 200

    (demo_dir / ".env").write_text("TELEGRAM_BOT_TOKEN=123456:AAAAAAAAAAAAAAAAAAAAAAAAAAAAAA\nTELEGRAM_CHAT_ID=-100\n")
    try:
        ctx.send_demo = lambda config, text, photo, clip: sent.append((text, photo is not None, clip is not None))
        got = client.post("/api/demo/post_empty", headers=H).json()["data"]
        assert got["sent"] is True and sent[-1][1] is True
        ctx.send_demo = lambda *a: (_ for _ in ()).throw(RuntimeError("tarmoq"))
        got = client.post("/api/demo/daily", headers=H).json()["data"]
        assert got["sent"] is False and "Telegram'ga yuborib bo'lmadi" in got["error"] and got["image"] is None
    finally:
        (demo_dir / ".env").write_text("")


def test_panel_demo_survives_edited_zones_and_resets(tmp_path: Path) -> None:
    root = create_demo(tmp_path / "d", "shop", NOW).parent
    text = (root / "config.yaml").read_text()
    (root / "config.yaml").write_text(text.replace("kind: post", "kind: traffic"))  # foydalanuvchi zonani o'zgartirdi
    client = TestClient(create_panel(build_context(root / "config.yaml")))
    client.post("/api/auth/login", json={"password": DEMO_PASSWORD}, headers=H)
    got = client.post("/api/demo/post_empty", headers=H)
    assert got.status_code == 409 and "Demoni tiklash" in got.json()["error"]
    assert client.post("/api/demo-reset", headers=H).json()["data"] == {"reset": True}
    assert "kind: post" in (root / "config.yaml").read_text()
    assert client.post("/api/demo/post_empty", headers=H).status_code == 200


def test_panel_without_demo_hides_api(tmp_path: Path) -> None:
    from tests.panel_fixtures import logged_in, make_ctx

    client = logged_in(make_ctx(tmp_path))
    assert client.get("/api/demo").json()["data"] == {"demo": False}
    assert client.post("/api/demo/daily", headers=H).status_code == 404
    assert client.post("/api/demo-reset", headers=H).status_code == 404


def test_cli_demo_refuses_real_dir_and_worker(demo_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    real = tmp_path / "real"
    real.mkdir()
    (real / "keep.txt").write_text("x")
    assert main(["--config", str(tmp_path / "config.yaml"), "demo", "--dir", str(real), "--no-open"]) == 2
    assert (real / "keep.txt").is_file()
    assert main(["--config", str(demo_dir / "config.yaml"), "worker"]) == 2
    opened = []
    monkeypatch.setattr("kamerachi.panel.main.run_panel", lambda path, args: opened.append((path, args.port)) or 0)
    assert main(["--config", str(tmp_path / "config.yaml"), "demo", "--dir", str(demo_dir), "--no-open"]) == 0
    assert opened == [(demo_dir / "config.yaml", 8071)]
