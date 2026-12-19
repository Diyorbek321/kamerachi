from __future__ import annotations

from typing import Any

import pytest

from kamerachi.config import AppConfig

TOKEN_101 = "t101-aaaaaaaaaaaaaaaa"
TOKEN_102 = "t102-bbbbbbbbbbbbbbbb"


def config_dict(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "timezone": "Asia/Tashkent",
        "rooms": [
            {
                "id": "room-101",
                "name": "101-xona",
                "camera_url": "rtsp://admin:secret@10.0.0.1:554/Streaming/Channels/102",
                "teacher_zone": [[0, 0], [1, 0], [1, 0.5], [0, 0.5]],
                "agent_token": TOKEN_101,
            },
            {
                "id": "room-102",
                "name": "102-xona",
                "camera_url": "demo.mp4",
                "teacher_zone": [[0, 0], [0.5, 0], [0.5, 0.5]],
                "agent_token": TOKEN_102,
            },
        ],
    }
    return {**base, **overrides}


@pytest.fixture
def app_config() -> AppConfig:
    return AppConfig.model_validate(config_dict())
