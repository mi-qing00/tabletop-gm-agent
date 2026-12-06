"""Distance between squares and between entities (ADR 0028).

Design: every step costs 5 ft, diagonal or not (the D&D 5e default), so the
distance is the larger of the two axis gaps.
"""

from tabletop_gm.core.space.geometry import Point
from tabletop_gm.core.space.grid import squares_of
from tabletop_gm.core.state import DifferentLocations, GameState


class NoPosition(ValueError):
    """An entity has no square to measure from."""


def feet_between(a: Point, b: Point) -> int:
    """Returns the distance between two squares, in feet.

    Args:
        a: One square.
        b: The other.

    Returns:
        The larger of the east-west and north-south gaps.
    """
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


def distance_between(state: GameState, x: str, y: str) -> int:
    """Returns the distance between two entities in one location, in feet.

    A feature with a footprint is measured from its nearest square.

    Args:
        state: The state to read.
        x: One entity's id.
        y: The other's.

    Returns:
        The shortest distance between their squares.

    Raises:
        DifferentLocations: If they are not in the same location.
        NoPosition: If either has no position or footprint.
        UnknownEntity: If either does not exist.
    """
    where = state.location_of(x)
    if where is None or where != state.location_of(y):
        raise DifferentLocations(f"{x} and {y} are not in the same location")
    first, second = squares_of(state.get(x)), squares_of(state.get(y))
    if not first or not second:
        missing = x if not first else y
        raise NoPosition(f"{missing} has no position")
    return min(feet_between(a, b) for a in first for b in second)
