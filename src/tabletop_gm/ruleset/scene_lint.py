"""Lint rules for sites, scenes and positions (ADR 0028).

A location that is some location's `parent` is a site; every other location
is a scene. Only scenes have geometry.
"""

from collections import deque
from collections.abc import Iterator

from tabletop_gm.core.entity import LOCATION, PARENT, Entity, EntityType
from tabletop_gm.core.requirements import evaluate
from tabletop_gm.core.space.geometry import (
    SQUARE,
    Point,
    bounds,
    neighbours,
    squares_in,
)
from tabletop_gm.core.space.scene import squares_of
from tabletop_gm.core.state import GameState, UnknownEntity
from tabletop_gm.ruleset.content import (
    LoadedEntity,
    Ruleset,
    World,
    initial_state,
)
from tabletop_gm.ruleset.lint_registry import lint_rule
from tabletop_gm.ruleset.translate import COVER

MAX_SCENE_SIDE = 300
"""The largest a scene may be on each side, in feet (ADR 0028)."""


def _sites(world: World) -> set[str]:
    return {
        parent
        for loaded in world.entities
        if loaded.entity.type == EntityType.LOCATION
        and (parent := loaded.entity.relations.get(PARENT)) is not None
    }


def _scenes(world: World) -> dict[str, LoadedEntity]:
    sites = _sites(world)
    return {
        loaded.entity.id: loaded
        for loaded in world.entities
        if loaded.entity.type == EntityType.LOCATION
        and loaded.entity.id not in sites
    }


def _floor(scene: Entity) -> set[Point]:
    return {square for rect in scene.area for square in squares_in(rect)}


def _in_scene(world: World, scene: str) -> Iterator[LoadedEntity]:
    for loaded in world.entities:
        if loaded.entity.relations.get(LOCATION) == scene:
            yield loaded


def _blocks_movement(feature: Entity, state: GameState | None) -> bool:
    """Whether a feature blocks movement in a state.

    With no state, only features that always block count.
    """
    if feature.blocks is None or not feature.blocks.movement:
        return False
    if feature.blocks_while is None:
        return True
    if state is None:
        return False
    try:
        return evaluate(feature.blocks_while, state, feature.id).holds
    except UnknownEntity:
        return False  # reported by the requirement rules


def _blocked(
    world: World, scene: str, state: GameState | None
) -> set[Point]:
    return {
        square
        for loaded in _in_scene(world, scene)
        if loaded.entity.type == EntityType.FEATURE
        and _blocks_movement(loaded.entity, state)
        for square in squares_of(loaded.entity)
    }


def _grid_values(entity: Entity) -> Iterator[tuple[str, tuple[int, ...]]]:
    if entity.position is not None:
        yield "position", entity.position
    if entity.footprint is not None:
        yield "footprint", entity.footprint
    for rect in entity.area:
        yield "area", rect
    for terrain in entity.terrain:
        yield "terrain", terrain.rect
    for direction, way in entity.exits.items():
        if way.at is not None:
            yield f"exit '{direction}' at", way.at


@lint_rule("on_the_grid")
def check_on_the_grid(ruleset: Ruleset, world: World) -> list[str]:
    """Reports a coordinate or size that is not a multiple of 5 ft."""
    return [
        f"{loaded.path}: {what} {list(values)} is not on the 5-ft grid"
        for loaded in world.entities
        for what, values in _grid_values(loaded.entity)
        if any(value % SQUARE for value in values)
    ]


@lint_rule("scene_size")
def check_scene_size(ruleset: Ruleset, world: World) -> list[str]:
    """Reports a scene more than 300 ft on a side."""
    found: list[str] = []
    for loaded in _scenes(world).values():
        if not loaded.entity.area:
            continue
        _, _, width, depth = bounds(loaded.entity.area)
        if max(width, depth) > MAX_SCENE_SIDE:
            found.append(
                f"{loaded.path}: scene is {width} by {depth} ft; at most "
                f"{MAX_SCENE_SIDE} ft on a side"
            )
    return found


@lint_rule("sites_have_no_geometry")
def check_sites(ruleset: Ruleset, world: World) -> list[str]:
    """Reports a site with an area, or anything placed in a site directly."""
    sites = _sites(world)
    found: list[str] = []
    for loaded in world.entities:
        entity = loaded.entity
        if entity.id in sites and (entity.area or entity.terrain):
            found.append(
                f"{loaded.path}: '{entity.id}' is a site (a parent of "
                "other locations), so it has no area or terrain"
            )
        where = entity.relations.get(LOCATION)
        if where in sites:
            found.append(
                f"{loaded.path}: '{entity.id}' is placed in site "
                f"'{where}'; place it in one of its scenes"
            )
    return found


@lint_rule("scenes_have_area")
def check_scene_area(ruleset: Ruleset, world: World) -> list[str]:
    """Reports a scene with no area."""
    return [
        f"{loaded.path}: scene '{scene}' has no area"
        for scene, loaded in _scenes(world).items()
        if not loaded.entity.area
    ]


def _placement_problems(
    loaded: LoadedEntity, floor: set[Point], blocked: set[Point]
) -> list[str]:
    entity, path = loaded.entity, loaded.path
    if entity.type == EntityType.FEATURE:
        squares = squares_of(entity)
        if not squares:
            return [
                f"{path}: feature '{entity.id}' has no position or footprint"
            ]
        if not set(squares) <= floor:
            return [
                f"{path}: feature '{entity.id}' lies outside the area"
            ]
        return []
    if entity.position is None:
        return [f"{path}: '{entity.id}' is in a scene but has no position"]
    if any(value % SQUARE for value in entity.position):
        return []  # reported by on_the_grid
    if entity.position not in floor:
        return [
            f"{path}: '{entity.id}' at {list(entity.position)} is outside "
            "the area"
        ]
    if entity.position in blocked:
        return [
            f"{path}: '{entity.id}' at {list(entity.position)} is inside a "
            "feature that blocks movement"
        ]
    return []


@lint_rule("placed_in_scene")
def check_placement(ruleset: Ruleset, world: World) -> list[str]:
    """Reports a thing in a scene with no place, or a place off the floor.

    Characters and items need a position; features a position or a
    footprint. A character or item may not stand inside a feature that
    blocks movement at the start of play.
    """
    try:
        state = initial_state(world)
    except ValueError:
        state = None  # duplicate ids, reported by duplicate_ids
    found: list[str] = []
    for scene, loaded_scene in _scenes(world).items():
        if not loaded_scene.entity.area:
            continue  # reported by scenes_have_area
        floor = _floor(loaded_scene.entity)
        blocked = _blocked(world, scene, state)
        for loaded in _in_scene(world, scene):
            found += _placement_problems(loaded, floor, blocked)
    return found


@lint_rule("one_creature_per_square")
def check_shared_squares(ruleset: Ruleset, world: World) -> list[str]:
    """Reports two characters on the same square of a scene."""
    taken: dict[tuple[str, Point], str] = {}
    found: list[str] = []
    for loaded in world.entities:
        entity = loaded.entity
        where = entity.relations.get(LOCATION)
        if entity.type != EntityType.CHARACTER or entity.position is None:
            continue
        if where is None:
            continue
        key = (where, entity.position)
        if key in taken:
            found.append(
                f"{loaded.path}: '{entity.id}' shares square "
                f"{list(entity.position)} with '{taken[key]}'"
            )
        else:
            taken[key] = entity.id
    return found


def _on_edge(square: Point, floor: set[Point]) -> bool:
    x, y = square
    orthogonal = [
        (x, y - SQUARE),
        (x + SQUARE, y),
        (x, y + SQUARE),
        (x - SQUARE, y),
    ]
    return square in floor and any(n not in floor for n in orthogonal)


@lint_rule("exits_on_the_edge")
def check_exit_squares(ruleset: Ruleset, world: World) -> list[str]:
    """Reports a scene exit with no `at`, or one not on the area's edge."""
    found: list[str] = []
    for loaded in _scenes(world).values():
        scene = loaded.entity
        if not scene.area:
            continue
        floor = _floor(scene)
        for direction, way in scene.exits.items():
            if way.at is None:
                found.append(
                    f"{loaded.path}: exit '{direction}' needs `at`, its "
                    "square on the edge of the area"
                )
            elif not _on_edge(way.at, floor):
                found.append(
                    f"{loaded.path}: exit '{direction}' at {list(way.at)} "
                    "is not on the edge of the area"
                )
    return found


def _can_step(start: Point, end: Point, open_squares: set[Point]) -> bool:
    if end not in open_squares:
        return False
    if start[0] == end[0] or start[1] == end[1]:
        return True
    # Design: a diagonal step may not cut a blocked corner (ADR 0029).
    return (end[0], start[1]) in open_squares and (
        start[0],
        end[1],
    ) in open_squares


def reachable(start: Point, open_squares: set[Point]) -> set[Point]:
    """Returns every square reachable from one, in eight directions.

    Args:
        start: Where to start; must be open.
        open_squares: The squares that may be entered.

    Returns:
        The reachable squares, `start` included.
    """
    seen = {start}
    queue = deque([start])
    while queue:
        square = queue.popleft()
        for step in neighbours(square):
            if step not in seen and _can_step(square, step, open_squares):
                seen.add(step)
                queue.append(step)
    return seen


@lint_rule("exits_connected")
def check_exits_connected(ruleset: Ruleset, world: World) -> list[str]:
    """Reports an exit square that can't be reached from the scene's first.

    Features that block only while a requirement holds, such as doors, are
    counted as open: they can change during play.
    """
    found: list[str] = []
    for scene_id, loaded in _scenes(world).items():
        scene = loaded.entity
        placed = [(d, w.at) for d, w in scene.exits.items() if w.at]
        floor = _floor(scene)
        open_squares = floor - _blocked(world, scene_id, None)
        if len(placed) < 2 or placed[0][1] not in open_squares:
            continue
        first, start = placed[0]
        seen = reachable(start, open_squares)
        found += [
            f"{loaded.path}: exit '{direction}' at {list(at)} cannot be "
            f"reached from exit '{first}'"
            for direction, at in placed[1:]
            if at not in seen
        ]
    return found



@lint_rule("cover_labels")
def check_cover_labels(ruleset: Ruleset, world: World) -> list[str]:
    """Reports a feature whose `cover` is not a label in the `cover` set."""
    labels = ruleset.label_set(COVER)
    return [
        f"{loaded.path}: cover '{loaded.entity.cover}' is not a label in the "
        f"ruleset's '{COVER}' set {labels}"
        for loaded in world.entities
        if loaded.entity.cover is not None
        and loaded.entity.cover not in labels
    ]
