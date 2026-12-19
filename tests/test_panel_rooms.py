import pytest

from kamerachi.panel.rooms import (
    CameraAddress,
    RoomError,
    build_url,
    delete_room,
    live_url,
    parse_url,
    password_var,
    set_zone,
    upsert_room,
    validate_zone,
)


def test_password_var_is_env_safe() -> None:
    assert password_var("f2-201") == "CAM_F2_201_PASSWORD"


def test_build_and_parse_rtsp_roundtrip() -> None:
    address = CameraAddress("rtsp", "192.168.1.21", "admin", 554, 101, "CAM_X_PASSWORD")
    url = build_url(address)
    assert url == "rtsp://admin:${CAM_X_PASSWORD}@192.168.1.21:554/Streaming/Channels/101"
    assert parse_url(url) == address


def test_build_and_parse_snapshot_roundtrip() -> None:
    address = CameraAddress("snapshot", "10.0.0.5", "kamerachi", 80, 201, "CAM_PASSWORD")
    url = build_url(address)
    assert url == "http://kamerachi:${CAM_PASSWORD}@10.0.0.5/ISAPI/Streaming/channels/201/picture"
    assert parse_url(url) == address


def test_parse_unknown_is_custom() -> None:
    assert parse_url("0").kind == "custom"
    assert parse_url("rtsp://x/other").raw == "rtsp://x/other"


def test_parse_literal_password_has_no_var() -> None:
    assert parse_url("rtsp://admin:secret@1.2.3.4:554/Streaming/Channels/101").password_var == ""


def test_live_url_encodes_password() -> None:
    address = CameraAddress("rtsp", "1.2.3.4", "admin", 554, 101)
    assert live_url(address, "a@b#c/d") == "rtsp://admin:a%40b%23c%2Fd@1.2.3.4:554/Streaming/Channels/101"


@pytest.mark.parametrize("host", ["", "1.2.3.4/x", "a b"])
def test_bad_host_rejected(host: str) -> None:
    with pytest.raises(RoomError):
        build_url(CameraAddress("rtsp", host))


def test_custom_requires_url() -> None:
    with pytest.raises(RoomError):
        build_url(CameraAddress("custom", raw="  "))


def test_upsert_adds_room_with_defaults_and_does_not_mutate() -> None:
    raw = {"rooms": []}
    updated = upsert_room(raw, "r1", "Xona", "0")
    assert raw == {"rooms": []}
    room = updated["rooms"][0]
    assert room["id"] == "r1" and len(room["teacher_zone"]) == 4 and len(room["agent_token"]) >= 16


def test_upsert_edit_keeps_zone_and_token() -> None:
    raw = upsert_room({}, "r1", "Xona", "0")
    token = raw["rooms"][0]["agent_token"]
    zoned = set_zone(raw, "r1", [[0, 0], [1, 0], [1, 1]])
    edited = upsert_room(zoned, "r2", "Yangi", "1", old_id="r1")
    room = edited["rooms"][0]
    assert (room["id"], room["name"], room["camera_url"]) == ("r2", "Yangi", "1")
    assert room["agent_token"] == token and room["teacher_zone"] == [[0, 0], [1, 0], [1, 1]]


@pytest.mark.parametrize(("room_id", "name"), [("Bad ID", "x"), ("ok", ""), ("ok", "x" * 65)])
def test_upsert_validates(room_id: str, name: str) -> None:
    with pytest.raises(RoomError):
        upsert_room({}, room_id, name, "0")


def test_upsert_rejects_duplicates_and_missing() -> None:
    raw = upsert_room({}, "r1", "Xona", "0")
    with pytest.raises(RoomError, match="allaqachon"):
        upsert_room(raw, "r1", "Boshqa", "0")
    with pytest.raises(RoomError, match="topilmadi"):
        upsert_room(raw, "r9", "Boshqa", "0", old_id="nope")


def test_delete_room() -> None:
    raw = upsert_room({}, "r1", "Xona", "0")
    assert delete_room(raw, "r1")["rooms"] == []
    with pytest.raises(RoomError):
        delete_room(raw, "r2")


@pytest.mark.parametrize("zone", [[[0, 0], [1, 1]], [[0, 0], [1, 0], [1, 2]], [["a", 0], [1, 0], [1, 1]]])
def test_zone_validation(zone: list) -> None:
    with pytest.raises(RoomError):
        validate_zone(zone)


def test_set_zone_unknown_room() -> None:
    with pytest.raises(RoomError):
        set_zone({"rooms": []}, "r1", [[0, 0], [1, 0], [1, 1]])
