from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from kamerachi.shop.series import day_view, hourly, period_view, view
from kamerachi.storage import Sighting, Storage
from tests.shop_fixtures import KASSA, NAVBAT, shop_config

from .panel_fixtures import ROOM, H, logged_in, make_ctx

TZ = ZoneInfo("Asia/Tashkent")
DAY = date(2026, 11, 12)


def config():  # noqa: ANN201
    return shop_config(cameras=[{
        "id": "c1", "name": "Kassa kamerasi", "camera_url": "0",
        "zones": [
            {"id": "kassa", "name": "Kassa", "kind": "post", "polygon": KASSA, "identify": True},
            {"id": "navbat", "name": "Navbat", "kind": "queue", "polygon": NAVBAT, "max_people": 3},
            {"id": "zal", "name": "Zal", "kind": "traffic", "polygon": KASSA},
            {"id": "eshik", "name": "Kirish", "kind": "door", "polygon": NAVBAT},
        ],
    }])


def seed(storage: Storage, day: date, staffed: bool = True) -> None:
    start = datetime(day.year, day.month, day.day, 10, tzinfo=TZ).timestamp()  # 10:00–10:59
    for minute in range(60):
        ts = start + minute * 60 + 5
        storage.add_zone_counts("c1", ts, {"kassa": int(staffed), "navbat": 4, "zal": 6})
    storage.add_door_events([("c1", "eshik", start + i * 30, "in") for i in range(12)])
    storage.add_sightings([Sighting("c1", "kassa", start + 600, "Dilnoza", 0.8)])


def test_hourly_series_by_kind() -> None:
    cfg = config()
    with Storage(":memory:") as storage:
        seed(storage, DAY)
        zones = {z.id: z for z in cfg.shop.cameras[0].zones}
        camera = cfg.shop.cameras[0]
        post = hourly(cfg, storage, camera, zones["kassa"], DAY)
        assert post[0] == {"label": "09:00", "value": None} and post[1]["value"] == 100.0
        assert len(post) == 12 and post[-1]["label"] == "20:00"  # 09:00–21:00
        assert hourly(cfg, storage, camera, zones["navbat"], DAY)[1]["value"] == 4.0
        assert hourly(cfg, storage, camera, zones["zal"], DAY)[1]["value"] == 6.0
        door = hourly(cfg, storage, camera, zones["eshik"], DAY)
        assert door[0]["value"] == 0.0 and door[1]["value"] == 12.0


def test_day_and_period_views() -> None:
    cfg = config()
    with Storage(":memory:") as storage:
        seed(storage, DAY)
        seed(storage, DAY - timedelta(days=7), staffed=False)  # o'tgan hafta
        day = day_view(cfg, storage, DAY)
        assert day["zones"][0]["coverage_pct"] == 100.0 and day["zones"][3]["entered"] == 12
        assert day["staff"][0]["name"] == "Dilnoza" and day["staff"][0]["first"] == "10:10"
        week = view(cfg, storage, DAY, "week")
        assert week["first"] == "2026-11-06" and len(week["zones"][0]["series"]) == 7
        kassa = week["zones"][0]
        assert kassa["series"][-1]["value"] == 100.0 and kassa["series"][0]["value"] is None
        assert kassa["previous"]["coverage_pct"] == 0.0
        month = view(cfg, storage, DAY, "month")
        assert month["first"] == "2026-11-01" and len(month["zones"][3]["series"]) == 12
        partial = view(cfg, storage, DAY, "week", today=DAY)
        assert partial["last"] == "2026-11-11" and partial["excluded_today"] is True
        assert view(cfg, storage, date(2026, 12, 1), "month", today=date(2026, 12, 1))["first"] == "2026-11-01"
        closed = period_view(shop_config(closed_weekdays=[4]), storage, DAY, DAY)
        assert closed["open_days"] == 0 and closed["zones"][0]["series"][0]["value"] is None


def test_report_api(tmp_path: Path) -> None:
    ctx = make_ctx(tmp_path)
    client = logged_in(ctx)
    assert client.get("/api/shop/report").status_code == 409  # o'quv markaz
    client.put("/api/business", json={"business": "shop"}, headers=H)
    assert client.get("/api/shop/report").status_code == 409  # kamera yo'q
    client.post("/api/shop/cameras", json={**ROOM, "id": "c1", "name": "Kassa"}, headers=H)
    got = client.get("/api/shop/report?span=week")
    assert got.status_code == 200, got.text
    data = got.json()["data"]
    assert data["kind"] == "period" and data["zones"][0]["zone"] == "Kassa" and data["today"]
    assert client.get("/api/shop/report?day=2999-01-01").status_code == 422
    assert client.get("/api/shop/report?day=2026-02-30").status_code == 422
    assert client.get("/api/shop/report?span=year").status_code == 422
    assert client.get("/static/reports.js").status_code == 200
