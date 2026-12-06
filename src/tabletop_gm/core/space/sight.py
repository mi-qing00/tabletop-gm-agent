"""Who can see whom in a location, and through how much cover (ADR 0029).

Design: a line is drawn between the centres of two squares with whole-number
steps (Bresenham over the grid), always from the lower square to the higher
one, so `sees(a, b)` and `sees(b, a)` always agree. In M2.5 every location is
lit and sight has no range; only walls and features matter.
"""

from dataclasses import dataclass
from typing import Literal

from tabletop_gm.core.entity import LOCATION
from tabletop_gm.core.space.geometry import SQUARE, Cover, Point
from tabletop_gm.core.space.grid import Grid, squares_of
from tabletop_gm.core.state import DifferentLocations, GameState

SightCover = Literal["none", "half", "three_quarters"]
"""The cover between a viewer and what it sees, as the `cover` labels."""

_COVER_ORDER: tuple[SightCover, ...] = ("none", "half", "three_quarters")


@dataclass(frozen=True)
class Sight:
    """What one entity sees of another.

    Attributes:
        visible: Nothing that blocks sight is in between.
        cover: The highest cover of any feature crossed; "none" if the
            other is not visible.
    """

    visible: bool
    cover: SightCover = "none"


NOT_VISIBLE = Sight(visible=False)
"""The sight of something that can't be seen."""


def line_between(a: Point, b: Point) -> list[Point]:
    """Returns the squares a line between two squares' centres crosses.

    Args:
        a: One square.
        b: The other.

    Returns:
        The squares strictly between them, from the lower square to the
        higher one (by x, then y), whichever was given first.
    """
    start, end = sorted((a, b))
    x0, y0 = start[0] // SQUARE, start[1] // SQUARE
    x1, y1 = end[0] // SQUARE, end[1] // SQUARE
    dx, dy = abs(x1 - x0), -abs(y1 - y0)
    step_x = 1 if x0 < x1 else -1
    step_y = 1 if y0 < y1 else -1
    error = dx + dy
    cells: list[Point] = []
    x, y = x0, y0
    while (x, y) != (x1, y1):
        doubled = 2 * error
        if doubled >= dy:
            error += dy
            x += step_x
        if doubled <= dx:
            error += dx
            y += step_y
        cells.append((x * SQUARE, y * SQUARE))
    return cells[:-1]  # the end square does not count


def _higher(new: Cover | None, old: SightCover) -> SightCover:
    if new is None or _COVER_ORDER.index(new) <= _COVER_ORDER.index(old):
        return old
    return new


def sight_between(grid: Grid, a: Point, b: Point) -> Sight:
    """Whether one square sees another, and through how much cover.

    Args:
        grid: The location's grid.
        a: One square.
        b: The other.

    Returns:
        Not visible if a wall or a feature that blocks sight lies on the
        line; otherwise visible, with the highest cover crossed. Neither
        end square counts.
    """
    cover: SightCover = "none"
    for square in line_between(a, b):
        if grid.blocks_sight(square):
            return NOT_VISIBLE
        cover = _higher(grid.cover_at(square), cover)
    return Sight(visible=True, cover=cover)


def sees(state: GameState, a: str, b: str) -> Sight:
    """What one entity sees of another in the same location.

    An entity covering several squares is seen if any of them is; the
    least cover among the visible ones applies.

    Args:
        state: The state to read.
        a: The viewer's id.
        b: The other's id.

    Returns:
        The sight; not visible if either has no square.

    Raises:
        DifferentLocations: If they are not in the same location.
    """
    where = state.location_of(a)
    if where is None or where != state.location_of(b):
        raise DifferentLocations(f"{a} and {b} are not in the same location")
    return _sees(Grid.build(state, where), state, a, b)


def _sees(grid: Grid, state: GameState, a: str, b: str) -> Sight:
    sights = [
        sight_between(grid, x, y)
        for x in squares_of(state.get(a))
        for y in squares_of(state.get(b))
    ]
    visible = [s for s in sights if s.visible]
    if not visible:
        return NOT_VISIBLE
    return min(visible, key=lambda s: _COVER_ORDER.index(s.cover))


def visible_from(state: GameState, viewer: str) -> frozenset[str]:
    """Returns every entity in the viewer's location that the viewer sees.

    Args:
        state: The state to read.
        viewer: Who looks.

    Returns:
        Ids of the visible entities, the viewer excluded; empty if the
        viewer is in no location.
    """
    where = state.location_of(viewer)
    if where is None:
        return frozenset()
    grid = Grid.build(state, where)
    return frozenset(
        entity.id
        for entity in state.entities.values()
        if entity.id != viewer
        and entity.relations.get(LOCATION) == where
        and _sees(grid, state, viewer, entity.id).visible
    )
