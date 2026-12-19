from datetime import time
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from kamerachi.config import AppConfig, ConfigError, load_config
from tests.conftest import config_dict
from tests.shop_fixtures import KASSA, shop_dict


def test_shop_config_parses_with_defaults() -> None:
    raw = shop_dict()
    raw["shop"]["cameras"][0]["zones"].append({"id": "prilavka", "name": "Prilavka", "kind": "post", "polygon": KASSA})
    config = AppConfig.model_validate(raw)
    assert config.is_shop and config.rooms == ()
    shop = config.shop
    assert shop.open_at == time(9, 0) and shop.close_at == time(21, 0)
    zones = {z.id: z for z in shop.camera("kassa-cam").zones}
    assert zones["prilavka"].max_empty_min == 5  # post uchun standart
    assert zones["navbat"].max_people == 3
    assert zones["prilavka"].anchor == "bottom"


def test_education_config_still_default(app_config: AppConfig) -> None:
    assert app_config.business == "education" and not app_config.is_shop
    assert app_config.shop is None


def test_education_requires_rooms() -> None:
    with pytest.raises(ValidationError, match="kamida 1 ta xona"):
        AppConfig.model_validate({**config_dict(), "rooms": []})


def test_shop_requires_shop_section() -> None:
    with pytest.raises(ValidationError, match="shop bo'limi"):
        AppConfig.model_validate({"business": "shop"})


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda s: s.update(open_at="22:00", close_at="09:00"), "open_at"),
        (lambda s: s.update(closed_weekdays=[0]), "closed_weekdays"),
        (lambda s: s["cameras"].append(dict(s["cameras"][0])), "takrorlangan kamera"),
        (lambda s: s["cameras"][0]["zones"].append(dict(s["cameras"][0]["zones"][0])), "takrorlangan zona"),
        (lambda s: s["cameras"][0]["zones"][0].update(polygon=[[0, 0], [1, 1]]), "3 nuqta"),
        (lambda s: s["cameras"][0]["zones"][0].update(polygon=[[0, 0], [2, 0], [1, 1]]), "0..1"),
        (lambda s: s["cameras"][0]["zones"][0].update(kind="kassa"), "kind"),
        (lambda s: s["cameras"][0].update(zones=[]), "zones"),
    ],
)
def test_shop_config_rejects_mistakes(mutate, message: str) -> None:
    raw = shop_dict()
    mutate(raw["shop"])
    with pytest.raises(ValidationError, match=message):
        AppConfig.model_validate(raw)


def test_unknown_camera_raises() -> None:
    with pytest.raises(KeyError):
        AppConfig.model_validate(shop_dict()).shop.camera("yoq")


def test_load_yaml_with_unquoted_times(tmp_path: Path) -> None:
    raw = shop_dict()
    text = yaml.safe_dump(raw, allow_unicode=True).replace("'09:00'", "09:00").replace("'21:00'", "21:00")
    path = tmp_path / "config.yaml"
    path.write_text(text, encoding="utf-8")
    config = load_config(path, env={})
    assert config.shop.open_at == time(9, 0)
    assert config.shop.close_at == time(21, 0)


def test_load_yaml_shop_errors_are_readable(tmp_path: Path) -> None:
    path = tmp_path / "config.yaml"
    path.write_text("business: shop\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="shop bo'limi"):
        load_config(path, env={})
