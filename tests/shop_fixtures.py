from __future__ import annotations

from typing import Any

from kamerachi.config import AppConfig

# Kassa zonasi — kadrning chap yarmi, navbat — o'ng-past chorak, zal — butun kadr.
KASSA = [[0, 0], [0.5, 0], [0.5, 1], [0, 1]]
NAVBAT = [[0.5, 0.5], [1, 0.5], [1, 1], [0.5, 1]]
ZAL = [[0, 0], [1, 0], [1, 1], [0, 1]]


def shop_dict(**shop_overrides: Any) -> dict[str, Any]:
    shop: dict[str, Any] = {
        "name": "Baraka market",
        "open_at": "09:00",
        "close_at": "21:00",
        "cameras": [
            {
                "id": "kassa-cam",
                "name": "Kassa kamerasi",
                "camera_url": "rtsp://admin:secret@10.0.0.5/Streaming/Channels/101",
                "zones": [
                    {"id": "kassa", "name": "Kassa", "kind": "post", "polygon": KASSA, "max_empty_min": 5},
                    {"id": "navbat", "name": "Navbat", "kind": "queue", "polygon": NAVBAT, "max_people": 3},
                ],
            },
            {
                "id": "zal-cam",
                "name": "Zal kamerasi",
                "camera_url": "demo.mp4",
                "zones": [{"id": "zal", "name": "Savdo zali", "kind": "traffic", "polygon": ZAL}],
            },
        ],
    }
    return {"business": "shop", "timezone": "Asia/Tashkent", "shop": {**shop, **shop_overrides}}


def shop_config(**shop_overrides: Any) -> AppConfig:
    return AppConfig.model_validate(shop_dict(**shop_overrides))
