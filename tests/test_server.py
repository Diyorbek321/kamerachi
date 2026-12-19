import pytest
from fastapi.testclient import TestClient

from kamerachi.config import AppConfig
from kamerachi.server import create_app
from kamerachi.storage import Storage

from .conftest import TOKEN_101


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def env(app_config: AppConfig):
    storage = Storage(":memory:")
    clock = FakeClock()
    client = TestClient(create_app(app_config, storage, clock=clock, monotonic=clock))
    yield client, storage, clock
    storage.close()


def _post(client, token=TOKEN_101, **payload):
    body = {"room_id": "room-101", "process": "POWERPNT.EXE", "title": "Lesson 5.pptx - PowerPoint", **payload}
    return client.post("/api/agent/heartbeat", json=body, headers={"X-Agent-Token": token})


def test_health(env) -> None:
    client, _, _ = env
    assert client.get("/health").json() == {"success": True, "data": {"status": "ok"}, "error": None}


def test_heartbeat_stores_classified_sample(env) -> None:
    client, storage, _ = env
    response = _post(client)
    assert response.status_code == 200
    assert response.json()["data"] == {"category": "presentation"}
    samples = storage.agent_between("room-101", 0, 2000)
    assert len(samples) == 1 and samples[0].ts == 1000.0


def test_wrong_token_rejected(env) -> None:
    client, storage, _ = env
    response = _post(client, token="wrong-token-xxxxxxxx")
    assert response.status_code == 401
    assert response.json()["success"] is False
    assert storage.agent_between("room-101", 0, 2000) == ()


def test_token_of_other_room_rejected(env) -> None:
    client, _, _ = env
    assert _post(client, room_id="room-102").status_code == 401


def test_unknown_room_rejected(env) -> None:
    client, _, _ = env
    assert _post(client, room_id="room-999").status_code == 401


def test_rate_limit(env) -> None:
    client, _, clock = env
    assert _post(client).status_code == 200
    clock.now += 1
    assert _post(client).status_code == 429
    clock.now += 10
    assert _post(client).status_code == 200


def test_validation_error_envelope(env) -> None:
    client, _, _ = env
    response = _post(client, room_id="BAD ID!")
    assert response.status_code == 422
    assert "room_id" in response.json()["error"]


def test_long_title_truncated(env) -> None:
    client, storage, _ = env
    assert _post(client, title="x" * 900).status_code == 200
    assert len(storage.agent_between("room-101", 0, 2000)[0].title) == 200


def test_docs_disabled_with_envelope(env) -> None:
    client, _, _ = env
    response = client.get("/docs")
    assert response.status_code == 404
    assert response.json()["success"] is False


def test_rate_limit_uses_monotonic_clock(app_config) -> None:
    """Tizim soati orqaga ketsa (NTP), agent bloklanmasligi kerak."""
    wall = FakeClock()
    mono = FakeClock()
    with Storage(":memory:") as storage:
        client = TestClient(create_app(app_config, storage, clock=wall, monotonic=mono))
        assert _post(client).status_code == 200
        wall.now -= 3600
        mono.now += 10
        assert _post(client).status_code == 200


def test_oversized_body_rejected(env) -> None:
    client, _, _ = env
    response = client.post(
        "/api/agent/heartbeat",
        content=b"x" * 10_000,
        headers={"X-Agent-Token": TOKEN_101, "Content-Type": "application/json"},
    )
    assert response.status_code == 413
