"""Points, sizes, rectangles and the squares they cover (ADR 0028, 0031).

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


def _positive(size: tuple[int, int]) -> tuple[int, int]:
    if size[0] <= 0 or size[1] <= 0:
        raise ValueError(f"size {list(size)} needs a width and depth")
    return size


Size = Annotated[tuple[int, int], AfterValidator(_positive)]
"""A width (east-west) and depth (north-south) in feet: `[width, depth]`."""

Facing = Literal["north", "east", "south", "west"]
"""Which way a placed footprint faces; east and west swap width and depth."""

NORTH: Facing = "north"
"""The facing a size is written for (ADR 0031)."""

Cover = Literal["half", "three_quarters"]
"""How much cover a feature gives (ADR 0029)."""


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


def turned(size: Size, facing: Facing) -> Size:
    """Returns a size as placed: east and west swap width and depth.

    Args:
        size: The size when facing north.
        facing: The way it is placed.

    Returns:
        The width and depth it covers.
    """
    if facing in ("east", "west"):
        return (size[1], size[0])
    return size


def footprint(at: Point, size: Size, facing: Facing = NORTH) -> Rect:
    """Returns the rectangle a placed thing covers (ADR 0031).

    Args:
        at: The north-west corner of the placed footprint.
        size: The size when facing north.
        facing: The way it is placed.

    Returns:
        `[x, y, width, depth]` after rotation.
    """
    width, depth = turned(size, facing)
    return (at[0], at[1], width, depth)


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
