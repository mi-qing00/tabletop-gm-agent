"""Paths over a location's squares (ADR 0029).

Design: models choose intents ("toward the goblin"), never squares, so the
engine turns an intent into a path with A* over 5-ft squares. The rules are
the D&D 5e defaults:

- eight directions; every step costs what `Grid.cost` says, 5 ft for now;
- walls and blocking features can't be entered, and a diagonal step may not
  cut the corner of one;
- a mover passes through creatures not hostile to it, never hostile ones,
  and may not end on an occupied square;
- among paths of equal cost, the one whose squares stay closest to the
  straight line from start to goal wins; remaining ties go to the
  neighbour found first, north then clockwise, so the same state always
  gives the same path.
"""

import heapq
from collections.abc import Callable, Collection, Iterable
from dataclasses import dataclass

from tabletop_gm.core.entity import LOCATION, Controller, Entity, EntityType
from tabletop_gm.core.space.distance import feet_between
from tabletop_gm.core.space.geometry import SQUARE, Point, neighbours
from tabletop_gm.core.space.grid import Grid
from tabletop_gm.core.state import GameState

# The attitude that makes a GM creature an enemy of the players. Named here
# because core may not import the ruleset (ADR 0007, ADR 0012).
_ATTITUDE = "attitude"
_HOSTILE = "hostile"


@dataclass(frozen=True)
class Path:
    """A way from one square to another.

    Attributes:
        squares: The squares stepped into, in order; the start is not
            included, so an empty path means staying put.
        costs: The feet each step cost.
    """

    squares: tuple[Point, ...]
    costs: tuple[int, ...]

    @property
    def feet(self) -> int:
        """The feet the whole path costs."""
        return sum(self.costs)

    @property
    def end(self) -> Point | None:
        """The last square, or None for an empty path."""
        return self.squares[-1] if self.squares else None


def hostile_to(a: Entity, b: Entity) -> bool:
    """Whether two creatures are enemies, for movement.

    A player and a GM creature whose attitude is `hostile` are hostile to
    each other; every other pair may pass through each other (ADR 0029).

    Args:
        a: One character.
        b: Another.

    Returns:
        True if one is player-controlled and the other is a hostile GM
        creature.
    """

    def enemy_of_players(entity: Entity) -> bool:
        return (
            entity.controller != Controller.PLAYER
            and entity.attributes.get(_ATTITUDE) == _HOSTILE
        )

    a_player = a.controller == Controller.PLAYER
    b_player = b.controller == Controller.PLAYER
    return (a_player and enemy_of_players(b)) or (
        b_player and enemy_of_players(a)
    )


@dataclass(frozen=True)
class Occupancy:
    """Who stands where, as one mover sees it.

    Attributes:
        occupied: Squares another creature stands on; not an end square.
        impassable: Squares a creature hostile to the mover stands on.
    """

    occupied: frozenset[Point]
    impassable: frozenset[Point]

    @classmethod
    def of(cls, state: GameState, location: str, mover: str) -> "Occupancy":
        """Finds the other creatures in a location.

        Args:
            state: The state to read.
            location: The location.
            mover: Who is moving; their own square is free.

        Returns:
            The occupied and impassable squares.
        """
        me = state.get(mover)
        others = [
            e
            for e in state.entities.values()
            if e.type == EntityType.CHARACTER
            and e.id != mover
            and e.position is not None
            and e.relations.get(LOCATION) == location
        ]
        return cls(
            occupied=frozenset(e.position for e in others if e.position),
            impassable=frozenset(
                e.position for e in others if e.position and hostile_to(me, e)
            ),
        )


def _can_step(
    grid: Grid, start: Point, end: Point, occupancy: Occupancy
) -> bool:
    if grid.blocks_movement(end) or end in occupancy.impassable:
        return False
    if start[0] == end[0] or start[1] == end[1]:
        return True
    # Design: a diagonal step may not cut the corner of a wall or blocking
    # feature (ADR 0029).
    return not grid.blocks_movement(
        (end[0], start[1])
    ) and not grid.blocks_movement((start[0], end[1]))


def _steps(
    grid: Grid, square: Point, occupancy: Occupancy
) -> Iterable[tuple[Point, int]]:
    for step in neighbours(square):
        if _can_step(grid, square, step, occupancy):
            yield step, grid.cost(step)


def _rebuild(
    came_from: dict[Point, tuple[Point, int]], end: Point
) -> Path:
    squares: list[Point] = []
    costs: list[int] = []
    square = end
    while square in came_from:
        previous, cost = came_from[square]
        squares.append(square)
        costs.append(cost)
        square = previous
    return Path(squares=tuple(reversed(squares)), costs=tuple(reversed(costs)))


def _off_line(start: Point, goals: Collection[Point]) -> Callable[[Point], int]:
    """Returns how far a square strays from the line toward the goals.

    The line runs from the start to the goals' centre, the target itself
    when the goals ring it. The measure is the cross product, which is the
    distance times a constant, so it stays an exact integer.
    """
    count = len(goals)
    dx = sum(g[0] for g in goals) - count * start[0]
    dy = sum(g[1] for g in goals) - count * start[1]

    def stray(square: Point) -> int:
        return abs(dx * (square[1] - start[1]) - dy * (square[0] - start[0]))

    return stray


def find_path(
    grid: Grid,
    start: Point,
    goal_squares: Collection[Point],
    mover: str,
    state: GameState,
) -> Path | None:
    """Finds the cheapest path from a square to any of several (A*).

    Args:
        grid: The location's grid.
        start: Where the mover stands.
        goal_squares: Where it may end, e.g. every square within reach of
            a target; occupied and blocked ones are skipped.
        mover: Who moves, for who it may pass through.
        state: The state, for the other creatures.

    Returns:
        The cheapest path; among equal ones, the one closest to the line
        toward the goals, then by neighbour order (ADR 0029). An empty
        path if the start is a goal; None if no goal can be reached.
    """
    occupancy = Occupancy.of(state, grid.location, mover)
    goals = {
        g
        for g in goal_squares
        if g == start
        or not (grid.blocks_movement(g) or g in occupancy.occupied)
    }
    if not goals:
        return None

    def estimate(square: Point) -> int:
        # Admissible: every step costs at least one square.
        return min(feet_between(square, goal) for goal in goals)

    stray = _off_line(start, goals)
    # Design: a path's cost is (feet, stray summed over its squares),
    # compared in that order, so straighter paths win ties (ADR 0029).
    best: dict[Point, tuple[int, int]] = {start: (0, 0)}
    came_from: dict[Point, tuple[Point, int]] = {}
    order = 0  # the push order breaks the last ties, so the search is stable
    frontier = [(estimate(start), 0, order, start)]
    closed: set[Point] = set()
    while frontier:
        *_, square = heapq.heappop(frontier)
        if square in closed:
            continue
        if square in goals:
            return _rebuild(came_from, square)
        closed.add(square)
        feet, strayed = best[square]
        for step, cost in _steps(grid, square, occupancy):
            spent = (feet + cost, strayed + stray(step))
            if step in closed or (step in best and spent >= best[step]):
                continue
            best[step] = spent
            came_from[step] = (square, cost)
            order += 1
            heapq.heappush(
                frontier, (spent[0] + estimate(step), spent[1], order, step)
            )
    return None


def squares_within(
    grid: Grid, target: Collection[Point], reach: int
) -> frozenset[Point]:
    """Returns the floor squares within reach of a target.

    Args:
        grid: The location's grid.
        target: The squares the target occupies.
        reach: In feet, e.g. 5 for an ordinary weapon.

    Returns:
        Every enterable square no farther than `reach` from any target
        square, the target's own squares excluded.
    """
    found: set[Point] = set()
    for tx, ty in target:
        for dx in range(-reach, reach + SQUARE, SQUARE):
            for dy in range(-reach, reach + SQUARE, SQUARE):
                square = (tx + dx, ty + dy)
                if not grid.blocks_movement(square):
                    found.add(square)
    return frozenset(found - set(target))


def farthest_reachable(
    grid: Grid,
    start: Point,
    away_from: Collection[Point],
    budget: int | None,
    mover: str,
    state: GameState,
) -> Path:
    """Finds the path to the reachable square farthest from something.

    Args:
        grid: The location's grid.
        start: Where the mover stands.
        away_from: The squares to get away from.
        budget: The most feet to spend; None for no limit.
        mover: Who moves, for who it may pass through.
        state: The state, for the other creatures.

    Returns:
        The path to the farthest square the mover may end on, ties going
        to the cheaper path and then to the square found first. An empty
        path if no square is farther than the start.
    """
    occupancy = Occupancy.of(state, grid.location, mover)

    def gap(square: Point) -> int:
        return min(feet_between(square, there) for there in away_from)

    best = {start: 0}
    came_from: dict[Point, tuple[Point, int]] = {}
    order = 0
    frontier = [(0, order, start)]
    closed: list[Point] = []
    seen: set[Point] = set()
    while frontier:
        spent, _, square = heapq.heappop(frontier)
        if square in seen:
            continue
        seen.add(square)
        closed.append(square)
        for step, cost in _steps(grid, square, occupancy):
            total = spent + cost
            if budget is not None and total > budget:
                continue
            if step in seen or total >= best.get(step, total + 1):
                continue
            best[step] = total
            came_from[step] = (square, cost)
            order += 1
            heapq.heappush(frontier, (total, order, step))
    endable = [s for s in closed if s == start or s not in occupancy.occupied]
    # `closed` is in search order, and max keeps the first of equals.
    target = max(endable, key=lambda s: (gap(s), -best[s]))
    if gap(target) <= gap(start):
        return Path(squares=(), costs=())
    return _rebuild(came_from, target)


def exit_square(location: Entity, direction: str) -> Point | None:
    """Returns the square of a location's exit.

    Args:
        location: The location.
        direction: The exit's direction, e.g. "east".

    Returns:
        Its `at`, or None if there is no such exit or it has no square.
    """
    way = location.exits.get(direction)
    return None if way is None else way.at


def cut_to_budget(
    path: Path, budget: int | None, occupied: Collection[Point]
) -> Path:
    """Returns the part of a path a mover can walk with the feet it has.

    Args:
        path: The whole path.
        budget: The most feet to spend; None for no limit.
        occupied: Squares the mover may pass but not end on.

    Returns:
        The longest prefix within the budget that does not end on an
        occupied square; the whole path if it fits.
    """
    if budget is None:
        return path
    steps = 0
    spent = 0
    for cost in path.costs:
        if spent + cost > budget:
            break
        spent += cost
        steps += 1
    # Design: a mover may pass through an ally but not stop on it
    # (ADR 0029), so a cut path backs up to the last free square.
    while steps and path.squares[steps - 1] in occupied:
        steps -= 1
    return Path(squares=path.squares[:steps], costs=path.costs[:steps])


def nearest_free(
    grid: Grid, square: Point, occupied: Collection[Point]
) -> Point | None:
    """Returns the free floor square nearest another, for an arrival.

    Searches outward in neighbour order, so ties go the same way every
    time.

    Args:
        grid: The location's grid.
        square: Where the arrival would like to stand.
        occupied: Squares another creature stands on.

    Returns:
        `square` if it is free, else the nearest free square; None if the
        grid has none.
    """
    frontier = [square]
    seen = {square}
    while frontier:
        following: list[Point] = []
        for here in frontier:
            if not grid.blocks_movement(here) and here not in occupied:
                return here
            for step in neighbours(here):
                if step not in seen and grid.inside(step):
                    seen.add(step)
                    following.append(step)
        frontier = following
    return None
