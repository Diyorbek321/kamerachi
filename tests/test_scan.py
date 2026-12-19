import numpy as np

from kamerachi.scan import label_snapshot, rooms_yaml, scan_channels, stream_url


class FakeCapture:
    def __init__(self, image):
        self.image = image
        self.released = False

    def isOpened(self):
        return self.image is not None

    def read(self):
        return (self.image is not None, self.image)

    def release(self):
        self.released = True


def opener_for(working: set[int], width: int = 2560):
    opened: list[str] = []

    def opener(url: str):
        opened.append(url)
        stream_id = int(url.rsplit("/", 1)[1])
        return FakeCapture(np.zeros((90, width, 3), np.uint8) if stream_id in working else None)

    return opener, opened


def test_password_is_url_encoded() -> None:
    url = stream_url("10.0.0.5", "admin", "p@ss#1/x", 101)
    assert url == "rtsp://admin:p%40ss%231%2Fx@10.0.0.5:554/Streaming/Channels/101"


def test_plain_nvr_numbering_with_gap() -> None:
    opener, _ = opener_for({101, 301})
    results = scan_channels(opener, "h", "u", "p", range(1, 5))
    assert [(r.channel, r.stream_id) for r in results] == [(1, 101), (3, 301)]


def test_hybrid_dvr_ip_channels_start_at_33() -> None:
    opener, _ = opener_for({3301, 3401})
    results = scan_channels(opener, "h", "u", "p", range(1, 3))
    assert [r.stream_id for r in results] == [3301, 3401]


def test_nothing_answers() -> None:
    opener, _ = opener_for(set())
    assert scan_channels(opener, "h", "u", "p", range(1, 3)) == ()
    assert scan_channels(opener, "h", "u", "p", []) == ()


def test_template_hides_password_and_flags_small_streams() -> None:
    opener, _ = opener_for({101}, width=1280)
    results = scan_channels(opener, "10.0.0.5", "admin", "secret", [1])
    text = rooms_yaml(results, "10.0.0.5", "admin")
    assert "secret" not in text and "${CAM_PASSWORD}" in text
    assert "Channels/101" in text and "yuz tanish qiyin" in text
    assert label_snapshot(results[0]).shape == results[0].image.shape


def test_host_range() -> None:
    import pytest

    from kamerachi.scan import host_range

    assert host_range("192.168.1.254", "192.168.2.1") == (
        "192.168.1.254", "192.168.1.255", "192.168.2.0", "192.168.2.1",
    )
    with pytest.raises(ValueError):
        host_range("10.0.0.5", "10.0.0.1")
    with pytest.raises(ValueError):
        host_range("10.0.0.0", "10.0.255.255")


def test_scan_cameras_checks_port_then_stream() -> None:
    from kamerachi.scan import scan_cameras

    frames = {"10.0.0.2": np.zeros((90, 2560, 3), np.uint8), "10.0.0.3": None}

    def opener(url: str):
        host = url.split("@")[1].split(":")[0]
        return FakeCapture(frames.get(host))

    alive = {"10.0.0.2", "10.0.0.3"}
    results = scan_cameras(opener, ["10.0.0.1", "10.0.0.2", "10.0.0.3"], "u", "p",
                           is_open=lambda h, port: h in alive)
    assert [(r.host, r.stream_id) for r in results] == [("10.0.0.2", 101)]
    text = rooms_yaml(results, "", "kamerachi")
    assert "@10.0.0.2:554/Streaming/Channels/101" in text and 'name: "10.0.0.2"' in text


def test_port_open_closed_port() -> None:
    from kamerachi.scan import port_open

    assert port_open("127.0.0.1", 1, timeout=0.2) is False


def test_template_is_valid_config_with_unique_tokens() -> None:
    import yaml

    from kamerachi.config import AppConfig

    results = scan_channels(opener_for({101, 201})[0], "10.0.0.5", "kamerachi", "x", [1, 2])
    text = rooms_yaml(results, "10.0.0.5", "kamerachi", snapshot=True).replace("${CAM_PASSWORD}", "pw")
    config = AppConfig.model_validate(yaml.safe_load(text))
    tokens = [room.agent_token for room in config.rooms]
    assert len(set(tokens)) == 2 and all(t and len(t) >= 16 for t in tokens)
