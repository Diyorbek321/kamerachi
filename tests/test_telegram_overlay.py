import httpx
import numpy as np
import pytest

from kamerachi.geometry import Box
from kamerachi.overlay import draw_overlay
from kamerachi.telegram import TelegramError, send_message

TOKEN = "123456:ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def _client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_send_message_posts_chunks() -> None:
    sent = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        return httpx.Response(200, json={"ok": True})

    send_message(TOKEN, "-100", "salom", client=_client(handler))
    assert len(sent) == 1
    assert sent[0].url.path == f"/bot{TOKEN}/sendMessage"


def test_send_message_api_error() -> None:
    client = _client(lambda r: httpx.Response(400, json={"ok": False, "description": "chat not found"}))
    with pytest.raises(TelegramError, match="chat not found"):
        send_message(TOKEN, "-100", "salom", client=client)


def test_send_message_invalid_json() -> None:
    client = _client(lambda r: httpx.Response(502, content=b"<html>", headers={"content-type": "application/json"}))
    with pytest.raises(TelegramError, match="502"):
        send_message(TOKEN, "-100", "salom", client=client)


def test_send_message_network_error_hides_token() -> None:
    def handler(request):
        raise httpx.ConnectError("fail", request=request)

    with pytest.raises(TelegramError) as info:
        send_message(TOKEN, "-100", "salom", client=_client(handler))
    assert TOKEN not in str(info.value)


def test_draw_overlay_returns_new_image() -> None:
    image = np.zeros((100, 100, 3), dtype=np.uint8)
    zone = ((0.0, 0.0), (1.0, 0.0), (1.0, 0.5), (0.0, 0.5))
    result = draw_overlay(image, zone, (Box(10, 10, 30, 40, 0.9), Box(10, 60, 30, 90, 0.8)), "center")
    assert result.shape == image.shape
    assert result.any()
    assert not image.any()  # asl rasm o'zgarmagan


def test_draw_named_zones_marks_people_inside_any_zone() -> None:
    from kamerachi.overlay import IN_ZONE_COLOR, OUT_ZONE_COLOR, draw_named_zones

    image = np.zeros((100, 200, 3), dtype=np.uint8)
    zones = [
        ("Kassa", "post", ((0.0, 0.0), (0.5, 0.0), (0.5, 1.0), (0.0, 1.0)), "bottom"),
        ("Navbat", "queue", ((0.5, 0.5), (1.0, 0.5), (1.0, 1.0), (0.5, 1.0)), "bottom"),
    ]
    inside, outside = Box(10, 10, 40, 60, 0.9), Box(150, 5, 180, 30, 0.9)
    result = draw_named_zones(image, zones, (inside, outside))
    assert not image.any()  # asl rasm o'zgarmagan
    assert tuple(result[35, 10]) == IN_ZONE_COLOR  # zonadagi odam ramkasi (chap chegara)
    assert tuple(result[20, 180]) == OUT_ZONE_COLOR  # zonadan tashqaridagi (o'ng chegara)


def test_zone_labels_do_not_overlap() -> None:
    from kamerachi.overlay import LABEL_STEP_PX, _label_position

    square = np.array([[0, 0], [100, 0], [100, 100], [0, 100]])
    first = _label_position(square, [])
    second = _label_position(square, [first])
    assert second[0] == first[0] and second[1] - first[1] >= LABEL_STEP_PX
