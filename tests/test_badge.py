import numpy as np
import pytest

from kamerachi.badge import COLOR_PRESETS, color_mask, detect_badge, torso_region
from kamerachi.geometry import Box

from .test_posture import STANDING, skeleton

BOX = Box(50, 20, 150, 300, 0.9)
DARK_SHIRT = (60, 40, 30)  # BGR — to'q ko'k kiyim
NEON_YELLOW = (0, 255, 255)
NEON_GREEN = (0, 255, 80)


def person(badge_color: tuple[int, int, int] | None = None, size: int = 20) -> np.ndarray:
    image = np.full((320, 200, 3), 200, dtype=np.uint8)
    image[20:300, 50:150] = DARK_SHIRT
    if badge_color is not None:
        image[120:120 + size, 90:90 + size] = badge_color  # ko'krakda bedjik
    return image


def detect(image: np.ndarray, color: str = "yellow", keypoints=None):
    return detect_badge(image, BOX, keypoints, COLOR_PRESETS[color], min_ratio=0.005, min_blob_px=40)


def test_badge_present() -> None:
    result = detect(person(NEON_YELLOW))
    assert result is not None and result.present
    assert result.ratio > 0.005


def test_badge_absent() -> None:
    result = detect(person())
    assert result is not None and not result.present and result.ratio == 0


def test_wrong_color_is_absent() -> None:
    assert not detect(person(NEON_GREEN), color="yellow").present
    assert detect(person(NEON_GREEN), color="green").present


def test_tiny_speck_is_not_badge() -> None:
    """Bir necha piksel (shovqin, kiyimdagi naqsh) bedjik hisoblanmaydi."""
    assert not detect(person(NEON_YELLOW, size=4)).present


def test_red_wraps_hue() -> None:
    assert detect(person((0, 0, 255)), color="red").present      # H ~ 0
    assert detect(person((60, 0, 220)), color="red").present     # H ~ 175


def test_torso_from_keypoints() -> None:
    kps = skeleton(STANDING)  # yelka y=100, tos y=200, x 100..120
    region = torso_region(BOX, kps, 640, 480)
    assert region == (98, 100, 122, 200)


def test_torso_fallback_to_box() -> None:
    assert torso_region(BOX, None, 640, 480) == (70, 76, 130, 188)


def test_torso_too_small_is_unknown() -> None:
    assert torso_region(Box(0, 0, 5, 5, 0.9), None, 640, 480) is None
    assert detect_badge(np.zeros((10, 10, 3), np.uint8), Box(0, 0, 5, 5, 0.9), None,
                        COLOR_PRESETS["yellow"], 0.01, 10) is None


@pytest.mark.parametrize("name", sorted(COLOR_PRESETS))
def test_presets_produce_binary_mask(name: str) -> None:
    mask = color_mask(np.zeros((4, 4, 3), np.uint8), COLOR_PRESETS[name])
    assert mask.shape == (4, 4) and set(np.unique(mask)) <= {0, 255}
