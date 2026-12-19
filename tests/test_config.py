from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from kamerachi.config import AppConfig, ConfigError, expand_env, load_config

from .conftest import config_dict


def test_expand_env_replaces_nested_values() -> None:
    data = {"a": "x-${FOO}", "b": [{"c": "${BAR:-def}"}], "n": 3}
    assert expand_env(data, {"FOO": "1"}) == {"a": "x-1", "b": [{"c": "def"}], "n": 3}


def test_expand_env_does_not_mutate_input() -> None:
    data = {"a": "${FOO}"}
    expand_env(data, {"FOO": "1"})
    assert data == {"a": "${FOO}"}


def test_expand_env_missing_variable_raises() -> None:
    with pytest.raises(ConfigError, match="MISSING"):
        expand_env("${MISSING}", {})


def test_load_config_resolves_relative_paths(tmp_path: Path) -> None:
    raw = config_dict()
    raw["rooms"][0]["camera_url"] = "rtsp://admin:${CAM_PASS}@10.0.0.1/x"
    (tmp_path / "config.yaml").write_text(yaml.safe_dump(raw), encoding="utf-8")

    config = load_config(tmp_path / "config.yaml", env={"CAM_PASS": "p@ss"})

    assert config.rooms[0].camera_url == "rtsp://admin:p@ss@10.0.0.1/x"
    assert config.database == (tmp_path / "data/kamerachi.db").resolve()
    assert config.detector.model_path == (tmp_path / "models/yolox_s.onnx").resolve()
    assert config.tz.key == "Asia/Tashkent"


def test_load_config_missing_file(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="topilmadi"):
        load_config(tmp_path / "nope.yaml", env={})


def test_load_config_bad_yaml(tmp_path: Path) -> None:
    (tmp_path / "c.yaml").write_text("a: [1,", encoding="utf-8")
    with pytest.raises(ConfigError, match="YAML"):
        load_config(tmp_path / "c.yaml", env={})


def test_load_config_not_mapping(tmp_path: Path) -> None:
    (tmp_path / "c.yaml").write_text("- 1\n- 2\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="obyekt"):
        load_config(tmp_path / "c.yaml", env={})


def test_validation_error_does_not_leak_secret(tmp_path: Path) -> None:
    raw = config_dict()
    raw["rooms"][0]["agent_token"] = "short-secret"
    (tmp_path / "c.yaml").write_text(yaml.safe_dump(raw), encoding="utf-8")
    with pytest.raises(ConfigError) as info:
        load_config(tmp_path / "c.yaml", env={})
    assert "short-secret" not in str(info.value)
    assert "agent_token" in str(info.value)


@pytest.mark.parametrize(
    "zone",
    [[[0, 0], [1, 1]], [[0, 0], [1.5, 0], [1, 1]]],
)
def test_invalid_zone_rejected(zone: list[list[float]]) -> None:
    raw = config_dict()
    raw["rooms"][0]["teacher_zone"] = zone
    with pytest.raises(ValidationError):
        AppConfig.model_validate(raw)


def test_duplicate_room_ids_rejected() -> None:
    raw = config_dict()
    raw["rooms"][1]["id"] = "room-101"
    with pytest.raises(ValidationError, match="takrorlangan"):
        AppConfig.model_validate(raw)


def test_duplicate_tokens_rejected() -> None:
    raw = config_dict()
    raw["rooms"][1]["agent_token"] = raw["rooms"][0]["agent_token"]
    with pytest.raises(ValidationError, match="agent_token"):
        AppConfig.model_validate(raw)


def test_empty_token_means_no_agent() -> None:
    raw = config_dict()
    raw["rooms"][0]["agent_token"] = ""
    assert AppConfig.model_validate(raw).rooms[0].agent_token is None


def test_unknown_timezone_rejected() -> None:
    with pytest.raises(ValidationError, match="timezone"):
        AppConfig.model_validate(config_dict(timezone="Mars/Base"))


def test_room_lookup(app_config: AppConfig) -> None:
    assert app_config.room("room-102").name == "102-xona"
    with pytest.raises(KeyError):
        app_config.room("room-999")


def test_config_is_immutable(app_config: AppConfig) -> None:
    with pytest.raises(ValidationError):
        app_config.sample_interval_sec = 5  # type: ignore[misc]


def test_live_on_network_requires_token() -> None:
    with pytest.raises(ValidationError, match="live.token"):
        AppConfig.model_validate(config_dict(live={"enabled": True, "host": "0.0.0.0"}))
    ok = AppConfig.model_validate(config_dict(live={"host": "0.0.0.0", "token": "x" * 16}))
    assert ok.live.token == "x" * 16
    assert AppConfig.model_validate(config_dict(live={"token": ""})).live.token is None


def test_unfilled_telegram_is_disabled() -> None:
    from kamerachi.config import AppConfig

    from .conftest import config_dict

    config = AppConfig.model_validate(config_dict(telegram={"bot_token": "", "chat_id": ""}))
    assert config.telegram is None
