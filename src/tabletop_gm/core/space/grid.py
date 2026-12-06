"""A location's grid of 5-ft squares, read-only (ADR 0028, ADR 0031).

Design: the floor is the location's `size` box and never changes, so it is
cached per location; features, walls included, are laid over on every
build, because they live in the state and a door's state (`blocks_while`)
changes in play.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

from tabletop_gm.core.entity import LOCATION, Entity, EntityType
from tabletop_gm.core.requirements import evaluate
from tabletop_gm.core.space.geometry import (
    SQUARE,
    Cover,
    Point,
    Rect,
    squares_in,
)
from tabletop_gm.core.state import GameState

_COVER_ORDER: tuple[Cover, ...] = ("half", "three_quarters")


@dataclass(frozen=True)
class _Ground:
    """What a location alone decides: its floor and the box around it."""

    floor: frozenset[Point]
    bounds: Rect


# Keyed by location id; reused only while the location entity is the same
# object, since entities are frozen and replaced when they change.
_GROUND: dict[str, tuple[Entity, _Ground]] = {}


def _ground(location: Entity) -> _Ground:
    cached = _GROUND.get(location.id)
    if cached is not None and cached[0] is location:
        return cached[1]
    width, depth = location.size or (0, 0)
    box: Rect = (0, 0, width, depth)
    ground = _Ground(
        floor=frozenset(squares_in(box)) if location.size else frozenset(),
        bounds=box,
    )
    _GROUND[location.id] = (location, ground)
    return ground


def squares_of(entity: Entity) -> list[Point]:
    """Returns the squares an entity occupies.

    Args:
        entity: Any entity.

    Returns:
        Its footprint's squares, or its position's square, or nothing.
    """
    if entity.footprint is not None:
        return list(squares_in(entity.footprint))
    return [entity.position] if entity.position is not None else []


def _feature_blocks(feature: Entity, state: GameState) -> tuple[bool, bool]:
    """Whether a feature blocks movement and sight right now."""
    if feature.blocks is None:
        return False, False
    if feature.blocks_while is not None and not (
        evaluate(feature.blocks_while, state, feature.id).holds
    ):
        return False, False
    return feature.blocks.movement, feature.blocks.sight


def _higher(new: Cover, old: Cover | None) -> Cover:
    if old is None or _COVER_ORDER.index(new) > _COVER_ORDER.index(old):
        return new
    return old


@dataclass(frozen=True)
class Grid:
    """The squares of one location and what each one does.

    Attributes:
        location: The location's id.
        floor: Every square inside its size; the rest is wall.
        bounds: The size as a rectangle from `[0, 0]`.
        movement_blocked: Floor squares a feature blocks movement on.
        sight_blocked: Floor squares a feature blocks sight on.
        cover: The cover a feature gives on each square it covers.
    """

    location: str
    floor: frozenset[Point]
    bounds: Rect
    movement_blocked: frozenset[Point]
    sight_blocked: frozenset[Point]
    cover: Mapping[Point, Cover]

    @classmethod
    def build(cls, state: GameState, location: str) -> "Grid":
        """Builds the grid of a location in its current state.

        Args:
            state: The state to read.
            location: The location's id; one without a size has no floor.

        Returns:
            The grid.

        Raises:
            UnknownEntity: If the location or a requirement's entity is
                missing.
        """
        ground = _ground(state.get(location))
        movement: set[Point] = set()
        sight: set[Point] = set()
        cover: dict[Point, Cover] = {}
        for entity in state.entities.values():
            if entity.type != EntityType.FEATURE:
                continue
            if entity.relations.get(LOCATION) != location:
                continue
            blocks_movement, blocks_sight = _feature_blocks(entity, state)
            for square in squares_of(entity):
                if blocks_movement:
                    movement.add(square)
                if blocks_sight:
                    sight.add(square)
                if entity.cover is not None:
                    cover[square] = _higher(entity.cover, cover.get(square))
        return cls(
            location=location,
            floor=ground.floor,
            bounds=ground.bounds,
            movement_blocked=frozenset(movement),
            sight_blocked=frozenset(sight),
            cover=MappingProxyType(cover),
        )

    def inside(self, square: Point) -> bool:
        """Whether a square is floor rather than wall."""
        return square in self.floor

    def blocks_movement(self, square: Point) -> bool:
        """Whether nobody may enter a square: wall or a blocking feature."""
        return square not in self.floor or square in self.movement_blocked

    def blocks_sight(self, square: Point) -> bool:
        """Whether nobody sees through a square: wall or a blocking feature."""
        return square not in self.floor or square in self.sight_blocked

    def cover_at(self, square: Point) -> Cover | None:
        """The cover a feature gives on a square, if any."""
        return self.cover.get(square)

    def cost(self, square: Point) -> int:
        """Feet it costs to step into a square (ADR 0029).

        Every square costs the same until a template makes rubble that
        costs double (ADR 0031).
        """
        return SQUARE
