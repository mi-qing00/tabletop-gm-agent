"""A scene as a read-only grid of 5-ft squares (ADR 0028).

Design: walls and terrain belong to the location and rarely change, so they
are cached per location; features are laid over on every build, because a
door's state (`blocks_while`) changes in play.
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
    bounds,
    squares_in,
)
from tabletop_gm.core.state import GameState

DIFFICULT_COST = 2 * SQUARE
"""Feet it costs to step into a square of difficult terrain (ADR 0029)."""

_COVER_ORDER: tuple[Cover, ...] = ("half", "three_quarters")


@dataclass(frozen=True)
class _Ground:
    """What a location alone decides: the floor and its terrain."""

    floor: frozenset[Point]
    difficult: frozenset[Point]
    bounds: Rect


# Keyed by location id; reused only while the location entity is the same
# object, since entities are frozen and replaced when they change.
_GROUND: dict[str, tuple[Entity, _Ground]] = {}


def _ground(location: Entity) -> _Ground:
    cached = _GROUND.get(location.id)
    if cached is not None and cached[0] is location:
        return cached[1]
    ground = _Ground(
        floor=frozenset(p for r in location.area for p in squares_in(r)),
        difficult=frozenset(
            p
            for terrain in location.terrain
            if terrain.type == "difficult"
            for p in squares_in(terrain.rect)
        ),
        bounds=bounds(location.area) if location.area else (0, 0, 0, 0),
    )
    _GROUND[location.id] = (location, ground)
    return ground


def squares_of(entity: Entity) -> list[Point]:
    """Returns the squares an entity occupies.

    Args:
        entity: Any entity.

    Returns:
        Its footprint's squares, or its position, or nothing.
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
class Scene:
    """The squares of one scene and what each one does.

    Attributes:
        location: The scene's id.
        floor: Every square inside the area; the rest is wall.
        bounds: The rectangle around the area.
        movement_blocked: Floor squares a feature blocks movement on.
        sight_blocked: Floor squares a feature blocks sight on.
        difficult: Squares of difficult terrain.
        cover: The cover a feature gives on each square it covers.
    """

    location: str
    floor: frozenset[Point]
    bounds: Rect
    movement_blocked: frozenset[Point]
    sight_blocked: frozenset[Point]
    difficult: frozenset[Point]
    cover: Mapping[Point, Cover]

    @classmethod
    def build(cls, state: GameState, location: str) -> "Scene":
        """Builds the grid of a scene in its current state.

        Args:
            state: The state to read.
            location: The scene's id.

        Returns:
            The scene.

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
            difficult=ground.difficult,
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
        """Feet it costs to step into a square (ADR 0029)."""
        return DIFFICULT_COST if square in self.difficult else SQUARE
