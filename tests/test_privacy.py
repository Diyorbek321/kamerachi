import numpy as np

from kamerachi.geometry import Box
from kamerachi.privacy import blur_heads, head_region

RNG = np.random.default_rng(3)


def test_head_region_top_of_box_clamped() -> None:
    assert head_region(Box(100, 50, 140, 250, 0.9), 640, 480) == (94, 42, 146, 105)  # bosh ≤ 1.2×en = 48 px
    x1, y1, x2, y2 = head_region(Box(0, 0, 50, 30, 0.9), 640, 480)  # kesilgan / o'tirgan odam
    assert (x1, y1) == (0, 0) and y2 <= 30 and x2 <= 58


def test_blur_destroys_detail_only_in_head_and_keeps_original() -> None:
    image = RNG.integers(0, 255, (200, 300, 3)).astype(np.uint8)
    original = image.copy()
    box = Box(100, 40, 160, 190, 0.9)
    result = blur_heads(image, [box])
    x1, y1, x2, y2 = head_region(box, 300, 200)
    assert np.array_equal(image, original)  # asl kadr o'zgarmadi
    head = result[y1:y2, x1:x2].astype(int)
    assert len(np.unique(head.reshape(-1, 3), axis=0)) <= 6 * 6  # piksellangan bloklar
    assert np.array_equal(result[y2 + 5:, :], image[y2 + 5:, :])  # gavdadan pasti tegilmagan
    assert np.array_equal(blur_heads(image, [Box(5, 5, 5.5, 5.5, 0.9)]), image)  # juda kichik — o'tkazib yuboriladi
