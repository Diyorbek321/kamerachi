from pathlib import Path

from kamerachi.panel.business import DEFAULT_RECT
from kamerachi.panel.rooms import DEFAULT_ZONE
from kamerachi.panel.setup_steps import Facts, mark_tested, progress, steps, was_tested

from .panel_fixtures import ROOM, H, logged_in, make_ctx

ENV = {"TELEGRAM_BOT_TOKEN": "t", "TELEGRAM_CHAT_ID": "c"}
DRAWN = [[0.2, 0.2], [0.8, 0.2], [0.8, 0.9], [0.2, 0.9]]


def shop_raw(polygon=DRAWN, identify=False, name="Oqtepa"):  # noqa: ANN001, ANN201
    zone = {"id": "z1", "name": "Kassa", "kind": "post", "polygon": polygon, "identify": identify}
    return {"business": "shop", "shop": {"sector": "restaurant", "name": name, "cameras": [{"id": "c", "zones": [zone]}]}}


def ids(items, done=True):  # noqa: ANN001, ANN201
    return [s.id for s in items if s.done is done]


def test_shop_steps() -> None:
    fresh = steps({"business": "shop", "shop": {"sector": "restaurant", "name": "Restoran / kafe"}}, {}, Facts())
    assert ids(fresh) == ["sector", "staff"] and fresh[4].optional  # identify yo'q — xodim ixtiyoriy
    result = progress(fresh)
    assert result["done"] == 1 and result["total"] == 7 and not result["complete"]
    default_zone = steps(shop_raw(polygon=[list(p) for p in DEFAULT_RECT]), {}, Facts())
    assert "zones" in ids(default_zone, False)  # standart to'rtburchak — hali chizilmagan
    with_identify = steps(shop_raw(identify=True), ENV, Facts())
    assert "staff" in ids(with_identify, False) and not with_identify[4].optional
    full = steps(shop_raw(identify=True), ENV, Facts(staff=2, service_running=True, telegram_tested=True))
    assert progress(full)["complete"]


def test_education_steps() -> None:
    raw = {"business": "education", "rooms": [{"id": "r", "teacher_zone": [list(p) for p in DEFAULT_ZONE]}]}
    assert ids(steps(raw, {}, Facts())) == ["sector", "camera"]
    raw["rooms"][0]["teacher_zone"] = DRAWN
    full = steps(raw, ENV, Facts(staff=3, lessons=10, service_running=True, telegram_tested=True))
    assert progress(full)["complete"] and [s.id for s in full][3:5] == ["staff", "schedule"]
    assert steps({"business": "education", "rooms": [{"teacher_zone": "bad"}]}, {}, Facts())[2].done is True


def test_marker(tmp_path: Path) -> None:
    path = tmp_path / "data" / "setup.json"
    assert not was_tested(path)
    mark_tested(path, 1.0)
    assert was_tested(path)
    path.write_text("[]")
    assert not was_tested(path)


def test_setup_api(tmp_path: Path) -> None:
    sent = []
    ctx = make_ctx(tmp_path)
    ctx.send_telegram = lambda token, chat, text: sent.append(text)
    client = logged_in(ctx)
    client.post("/api/rooms", json=ROOM, headers=H)
    data = client.get("/api/setup").json()["data"]
    assert data["total"] == 8 and {s["id"]: s["done"] for s in data["steps"]}["camera"] is True
    ctx.env_file.update(ENV)
    assert client.post("/api/telegram/test", headers=H).status_code == 200 and sent
    data = client.get("/api/setup").json()["data"]
    assert {s["id"]: s["done"] for s in data["steps"]}["test"] is True
    assert client.get("/static/setup.js").status_code == 200
