import pytest

from kamerachi.geometry import Box, anchor_point, count_in_zone, point_in_polygon

SQUARE = ((0.0, 0.0), (1.0, 0.0), (1.0, 0.5), (0.0, 0.5))
TRIANGLE = ((0.0, 0.0), (1.0, 0.0), (0.0, 1.0))


@pytest.mark.parametrize(
    ("point", "polygon", "expected"),
    [
        ((0.5, 0.25), SQUARE, True),
        ((0.5, 0.75), SQUARE, False),
        ((0.2, 0.2), TRIANGLE, True),
        ((0.8, 0.8), TRIANGLE, False),
        ((-0.1, 0.1), TRIANGLE, False),
    ],
)
def test_point_in_polygon(point, polygon, expected) -> None:
    assert point_in_polygon(point, polygon) is expected


def test_anchor_point_center_and_bottom() -> None:
    box = Box(100, 100, 200, 300, 0.9)
    assert anchor_point(box, 1000, 1000, "center") == (0.15, 0.2)
    assert anchor_point(box, 1000, 1000, "bottom") == (0.15, 0.3)


def test_count_in_zone() -> None:
    boxes = (Box(10, 10, 50, 100, 0.9), Box(10, 600, 50, 900, 0.8))
    assert count_in_zone(boxes, SQUARE, 1000, 1000, "center") == 1
    assert count_in_zone((), SQUARE, 1000, 1000, "center") == 0
