from pathlib import Path

import pytest

from kamerachi.panel.business import (
    business_of,
    catalog,
    set_business,
    set_hours,
    set_zones,
    upsert_camera,
)
from kamerachi.panel.rooms import RoomError
from kamerachi.shop.report import format_shop_report, ShopDayReport
from kamerachi.shop.sectors import SECTORS

from .panel_fixtures import ROOM, H, logged_in, make_ctx

RECT = [[0, 0], [1, 0], [1, 1], [0, 1]]


# ---------- sof funksiyalar ----------

def test_switch_business_keeps_rooms() -> None:
    raw = {"rooms": [{"id": "r1"}]}
    shop = set_business(raw, "restaurant")
    assert business_of(shop) == "restaurant" and shop["rooms"] == raw["rooms"]
    assert shop["shop"]["name"] == "Restoran / kafe" and shop["shop"]["cameras"] == []
    back = set_business(shop, "education")
    assert business_of(back) == "education" and back["shop"]["sector"] == "restaurant"
    with pytest.raises(RoomError):
        set_business(raw, "casino")


def test_custom_name_survives_sector_change() -> None:
    raw = set_hours(set_business({}, "shop"), name="Baraka market", open_at="08:00", close_at="22:00",
                    closed_weekdays=[7], queue_alert_after_min=2, alert_cooldown_min=15)
    assert set_business(raw, "pharmacy")["shop"]["name"] == "Baraka market"


def test_new_camera_gets_first_sector_zone() -> None:
    raw = upsert_camera(set_business({}, "autoservice"), "post-1", "1-post", "0")
    zone = raw["shop"]["cameras"][0]["zones"][0]
    assert (zone["name"], zone["kind"], zone["max_empty_min"]) == ("Post 1", "post", 15)


def test_set_zones_keeps_ids_and_assigns_new() -> None:
    raw = upsert_camera(set_business({}, "shop"), "c1", "Kassa", "0")
    zones = [
        {"id": "z1", "name": "Kassa", "kind": "post", "polygon": RECT, "max_empty_min": 3},
        {"name": "Navbat", "kind": "queue", "polygon": RECT, "max_people": 6},
        {"name": "Zal", "kind": "traffic", "polygon": RECT},
    ]
    result = set_zones(raw, "c1", zones)["shop"]["cameras"][0]["zones"]
    assert [z["id"] for z in result] == ["z1", "z2", "z3"]
    assert result[0]["max_empty_min"] == 3 and result[1]["max_people"] == 6 and "max_people" not in result[2]


@pytest.mark.parametrize("zones", [
    [],
    [{"name": "", "kind": "post", "polygon": RECT}],
    [{"name": "a", "kind": "boss", "polygon": RECT}],
    [{"name": "a", "kind": "post", "polygon": [[0, 0], [1, 1]]}],
    [{"name": "a", "kind": "post", "polygon": RECT, "max_empty_min": 500}],
    [{"id": "z1", "name": "a", "kind": "traffic", "polygon": RECT}, {"id": "z1", "name": "b", "kind": "traffic", "polygon": RECT}],
])
def test_set_zones_validation(zones: list) -> None:
    raw = upsert_camera(set_business({}, "shop"), "c1", "Kassa", "0")
    with pytest.raises(RoomError):
        set_zones(raw, "c1", zones)


def test_hours_validation() -> None:
    raw = set_business({}, "shop")
    base = {"name": "X", "open_at": "09:00", "close_at": "21:00", "closed_weekdays": [],
            "queue_alert_after_min": 2, "alert_cooldown_min": 15}
    for bad in ({"open_at": "22:00"}, {"name": "${TELEGRAM_BOT_TOKEN}"}, {"closed_weekdays": [9]}):
        with pytest.raises(RoomError):
            set_hours(raw, **{**base, **bad})


def test_catalog_lists_education_and_sectors() -> None:
    ids = [item["id"] for item in catalog()]
    assert ids[0] == "education" and set(ids[1:]) == set(SECTORS)
    assert all(item["templates"] for item in catalog()[1:])


# ---------- API ----------

def test_full_restaurant_flow(tmp_path: Path) -> None:
    ctx = make_ctx(tmp_path)
    client = logged_in(ctx)
    assert client.get("/api/business").json()["data"]["business"] == "education"
    assert client.post("/api/shop/cameras", json=ROOM, headers=H).status_code == 409  # soha tanlanmagan

    chosen = client.put("/api/business", json={"business": "restaurant"}, headers=H)
    assert chosen.status_code == 200 and chosen.json()["data"]["shop"]["name"] == "Restoran / kafe"
    assert client.post("/api/service/start", headers=H).status_code == 409  # kamera yo'q

    camera = {**ROOM, "id": "kassa-cam", "name": "Kassa kamerasi"}
    created = client.post("/api/shop/cameras", json=camera, headers=H)
    assert created.status_code == 200, created.text
    assert created.json()["data"]["zones"][0]["name"] == "Kassa"
    assert "p@ss" not in (tmp_path / "config.yaml").read_text()

    zones = {"zones": [
        {"id": "z1", "name": "Kassa", "kind": "post", "polygon": RECT, "anchor": "center", "max_empty_min": 4},
        {"name": "Zal", "kind": "traffic", "polygon": RECT},
    ]}
    assert client.put("/api/shop/cameras/kassa-cam/zones", json=zones, headers=H).status_code == 200
    hours = {"name": "Oqtepa Lavash", "open_at": "10:00", "close_at": "23:00", "closed_weekdays": [1]}
    assert client.put("/api/business/hours", json=hours, headers=H).status_code == 200

    config = ctx.config_file.load()
    assert config is not None and config.is_shop and config.shop.sector == "restaurant"
    assert [z.name for z in config.shop.cameras[0].zones] == ["Kassa", "Zal"]
    assert config.shop.closed_weekdays == (1,)

    overview = client.get("/api/overview").json()["data"]
    assert overview["business"] == "restaurant" and overview["rooms"][0]["zones"] == ["Kassa", "Zal"]
    assert overview["dashboard_port"] is None
    assert client.get("/api/rooms/kassa-cam/snapshot").status_code == 200  # surat istalgan rejimda
    assert client.post("/api/service/start", headers=H).status_code == 200

    edited = client.put("/api/shop/cameras/kassa-cam", json={**camera, "name": "Kassa 1", "password": ""}, headers=H)
    assert edited.status_code == 200 and edited.json()["data"]["zones"][0]["max_empty_min"] == 4
    assert client.delete("/api/shop/cameras/kassa-cam", headers=H).status_code == 200
    assert client.get("/api/shop/cameras").json()["data"] == []


def test_hours_rejected_in_education(tmp_path: Path) -> None:
    client = logged_in(make_ctx(tmp_path))
    hours = {"name": "X", "open_at": "10:00", "close_at": "23:00"}
    assert client.put("/api/business/hours", json=hours, headers=H).status_code == 409


def test_sector_wording_in_report(tmp_path: Path) -> None:
    from datetime import date

    ctx = make_ctx(tmp_path)
    client = logged_in(ctx)
    client.put("/api/business", json={"business": "autoservice"}, headers=H)
    client.post("/api/shop/cameras", json={**ROOM, "id": "p1", "name": "Ko'targich"}, headers=H)
    config = ctx.config_file.load()
    text = format_shop_report(config, ShopDayReport(date(2026, 11, 24), closed=False, open_minutes=600))
    assert text.startswith("🔧 Avtoservis / avtomoyka")


def test_hours_alert_settings_roundtrip(tmp_path: Path) -> None:
    ctx = make_ctx(tmp_path)
    client = logged_in(ctx)
    client.put("/api/business", json={"business": "pharmacy"}, headers=H)
    client.post("/api/shop/cameras", json={**ROOM, "id": "c1", "name": "Prilavka"}, headers=H)
    hours = {"name": "Apteka", "open_at": "08:00", "close_at": "22:00", "alert_photos": False, "alert_clips": False,
             "after_hours_alert": True, "after_hours_grace_min": 45}
    saved = client.put("/api/business/hours", json=hours, headers=H).json()["data"]
    assert saved["alert_photos"] is False and saved["after_hours_grace_min"] == 45
    config = ctx.config_file.load()
    assert config.shop.alert_photos is False and config.shop.after_hours_grace_min == 45
    assert config.shop.alert_clips is False and saved["alert_clips"] is False
    bad = client.put("/api/business/hours", json={**hours, "after_hours_grace_min": 999}, headers=H)
    assert bad.status_code == 422
