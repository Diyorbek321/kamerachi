"""Panel "Modullar": ro'yxat, yoqish/o'chirish, tayyor to'plamlar, yuklama."""

from pathlib import Path

import yaml

from .conftest import config_dict
from .panel_fixtures import FakeService, H, logged_in, make_ctx


def _write(tmp_path: Path, **extra) -> None:
    raw = config_dict(database=str(tmp_path / "k.db"), **extra)
    (tmp_path / "config.yaml").write_text(yaml.safe_dump(raw, allow_unicode=True), encoding="utf-8")


def _saved(tmp_path: Path) -> dict:
    return yaml.safe_load((tmp_path / "config.yaml").read_text(encoding="utf-8"))


def test_list_modules_with_load(tmp_path: Path) -> None:
    _write(tmp_path)
    client = logged_in(make_ctx(tmp_path))
    data = client.get("/api/modules").json()["data"]
    ids = {m["id"] for m in data["modules"]}
    assert {"faces", "posture", "zone_focus"} <= ids
    assert "alert_clips" not in ids
    assert data["load"]["cameras"] == 2
    assert data["load"]["level"] in ("light", "medium", "heavy")
    assert {p["id"] for p in data["presets"]} == {"minimal", "recommended", "full"}


def test_toggle_module_saves_config(tmp_path: Path) -> None:
    _write(tmp_path)
    client = logged_in(make_ctx(tmp_path))
    response = client.put("/api/modules", json={"modules": {"faces": True, "zone_focus": True}}, headers=H)
    assert response.status_code == 200, response.text
    saved = _saved(tmp_path)
    assert saved["faces"]["enabled"] is True
    assert saved["quality"]["zone_focus"] is True
    states = {m["id"]: m["enabled"] for m in response.json()["data"]["modules"]}
    assert states["faces"] is True


def test_dashboard_module_creates_token(tmp_path: Path) -> None:
    _write(tmp_path)
    ctx = make_ctx(tmp_path)
    ctx.env_file.update({"DASHBOARD_TOKEN": ""})
    client = logged_in(ctx)
    assert client.put("/api/modules", json={"modules": {"dashboard": True}}, headers=H).status_code == 200
    assert len(ctx.env_file.values()["DASHBOARD_TOKEN"]) >= 16
    assert _saved(tmp_path)["dashboard"]["token"] == "${DASHBOARD_TOKEN}"


def test_unknown_module_rejected(tmp_path: Path) -> None:
    _write(tmp_path)
    client = logged_in(make_ctx(tmp_path))
    response = client.put("/api/modules", json={"modules": {"alert_clips": True}}, headers=H)
    assert response.status_code == 422
    assert "faces" not in _saved(tmp_path)


def test_preset_applies_and_reports_restart(tmp_path: Path) -> None:
    _write(tmp_path)
    service = FakeService()
    service.state = "running"
    client = logged_in(make_ctx(tmp_path, service=service))
    response = client.post("/api/modules/preset/full", headers=H)
    assert response.status_code == 200, response.text
    body = response.json()["data"]
    assert all(m["enabled"] for m in body["modules"])
    assert body["restart_needed"] is True
    assert client.post("/api/modules/preset/mega", headers=H).status_code == 422


def test_modules_require_csrf_header(tmp_path: Path) -> None:
    _write(tmp_path)
    client = logged_in(make_ctx(tmp_path))
    assert client.put("/api/modules", json={"modules": {"faces": True}}).status_code == 403


def test_settings_without_module_flags_keeps_modules(tmp_path: Path) -> None:
    _write(tmp_path, faces={"enabled": True}, privacy={"blur_faces": False})
    client = logged_in(make_ctx(tmp_path))
    body = {"badge_color": "green", "daily_at": "20:30", "sample_interval_sec": 5}
    assert client.put("/api/settings", json=body, headers=H).status_code == 200
    saved = _saved(tmp_path)
    assert saved["faces"]["enabled"] is True
    assert saved["privacy"]["blur_faces"] is False
    assert saved["badge"]["color"] == "green"
