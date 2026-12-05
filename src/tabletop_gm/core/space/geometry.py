"""Points, rectangles and the squares they cover (ADR 0028).

Design: authors write feet and every coordinate is a multiple of 5, so the
engine works with whole numbers only. `x` grows east, `y` grows south, and
a square is named by its north-west corner.
"""

from collections.abc import Iterator
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict

SQUARE = 5
"""The side of one grid square, in feet."""

Point = tuple[int, int]
"""A square, by its north-west corner in feet: `[x, y]`."""


def _has_size(rect: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    if rect[2] <= 0 or rect[3] <= 0:
        raise ValueError(f"rectangle {list(rect)} needs a width and depth")
    return rect


Rect = Annotated[tuple[int, int, int, int], AfterValidator(_has_size)]
"""A rectangle in feet: `[x, y, width, depth]`."""

TerrainType = Literal["difficult"]
"""The kinds of terrain; difficult terrain costs double (ADR 0029)."""

Cover = Literal["half", "three_quarters"]
"""How much cover a feature gives (ADR 0029)."""


class Terrain(BaseModel):
    """A rectangle of special ground in a scene.

    Attributes:
        rect: Where it is.
        type: What it is.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    rect: Rect
    type: TerrainType


class Blocks(BaseModel):
    """What a feature stops.

    Attributes:
        movement: Nobody can enter its squares.
        sight: Nobody can see through its squares.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    movement: bool = False
    sight: bool = False


def squares_in(rect: Rect) -> Iterator[Point]:
    """Yields every square a rectangle covers, row by row from the north.

    Args:
        rect: A rectangle whose values are multiples of `SQUARE`.

    Yields:
        The squares, by their north-west corners.
    """
    x, y, width, depth = rect
    for row in range(y, y + depth, SQUARE):
        for column in range(x, x + width, SQUARE):
            yield (column, row)


def contains(rect: Rect, point: Point) -> bool:
    """Whether a square lies inside a rectangle.

    Args:
        rect: The rectangle.
        point: The square.

    Returns:
        True if the square is one of those the rectangle covers.
    """
    x, y, width, depth = rect
    return x <= point[0] < x + width and y <= point[1] < y + depth


def bounds(rects: tuple[Rect, ...]) -> Rect:
    """Returns the smallest rectangle around several.

    Args:
        rects: At least one rectangle.

    Returns:
        Their bounding rectangle.
    """
    west = min(r[0] for r in rects)
    north = min(r[1] for r in rects)
    east = max(r[0] + r[2] for r in rects)
    south = max(r[1] + r[3] for r in rects)
    return (west, north, east - west, south - north)


def neighbours(point: Point) -> list[Point]:
    """Returns the eight squares around one, north first, then clockwise.

    Design: the fixed order breaks ties, so the same state always gives the
    same path (ADR 0029).

    Args:
        point: A square.

    Returns:
        N, NE, E, SE, S, SW, W, NW.
    """
    x, y = point
    s = SQUARE
    return [
        (x, y - s),
        (x + s, y - s),
        (x + s, y),
        (x + s, y + s),
        (x, y + s),
        (x - s, y + s),
        (x - s, y),
        (x - s, y - s),
    ]
