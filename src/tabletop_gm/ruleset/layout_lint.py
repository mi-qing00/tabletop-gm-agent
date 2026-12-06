"""Lint rules for locations, layouts and positions (ADR 0028, ADR 0031).

A location with a `size` holds things on a grid; one without only groups
others. The world loader has already applied the layouts, so these rules
read placed entities and report against the location file whose layout
placed them.
"""

from collections import deque
from collections.abc import Iterator
from pathlib import Path

from tabletop_gm.core.entity import LOCATION, Entity, EntityType
from tabletop_gm.core.requirements import evaluate
from tabletop_gm.core.space.geometry import (
    SQUARE,
    Point,
    neighbours,
    squares_in,
)
from tabletop_gm.core.space.grid import squares_of
from tabletop_gm.core.state import GameState, UnknownEntity
from tabletop_gm.ruleset.content import (
    LoadedEntity,
    Ruleset,
    World,
    initial_state,
)
from tabletop_gm.ruleset.lint_registry import lint_rule
from tabletop_gm.ruleset.translate import COVER

MAX_LOCATION_SIDE = 300
"""The largest a location's size may be on each side, in feet (ADR 0028)."""


def _locations(world: World) -> dict[str, LoadedEntity]:
    return {
        loaded.entity.id: loaded
        for loaded in world.entities
        if loaded.entity.type == EntityType.LOCATION
    }


def _sized(world: World) -> dict[str, LoadedEntity]:
    return {
        location_id: loaded
        for location_id, loaded in _locations(world).items()
        if loaded.entity.size is not None
    }


def _floor(location: Entity) -> set[Point]:
    width, depth = location.size or (0, 0)
    return set(squares_in((0, 0, width, depth)))


def _placed_in(world: World, loaded: LoadedEntity) -> Path:
    """Returns the file to report a placed entity's square against.

    Design: a position comes from a layout, so a problem with it is
    reported against the location file whose layout set it (ADR 0031).
    """
    if loaded.placed_by is None:
        return loaded.path
    location = _locations(world).get(loaded.placed_by)
    return loaded.path if location is None else location.path


def _in_location(world: World, location: str) -> Iterator[LoadedEntity]:
    for loaded in world.entities:
        if loaded.entity.relations.get(LOCATION) == location:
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


def _blockers(
    world: World, location: str, state: GameState | None
) -> dict[Point, str]:
    """Returns each square a feature blocks movement on, with its id."""
    return {
        square: loaded.entity.id
        for loaded in _in_location(world, location)
        if loaded.entity.type == EntityType.FEATURE
        and _blocks_movement(loaded.entity, state)
        for square in squares_of(loaded.entity)
    }


def _state(world: World) -> GameState | None:
    try:
        return initial_state(world)
    except ValueError:
        return None  # duplicate ids, reported by duplicate_ids


def _grid_values(entity: Entity) -> Iterator[tuple[str, tuple[int, ...]]]:
    if entity.size is not None:
        yield "size", entity.size
    for index, placement in enumerate(entity.layout):
        yield f"layout[{index}] at", placement.at
        if placement.size is not None:
            yield f"layout[{index}] size", placement.size
    for direction, way in entity.exits.items():
        if way.at is not None:
            yield f"exit '{direction}' at", way.at


@lint_rule("on_the_grid")
def check_on_the_grid(ruleset: Ruleset, world: World) -> list[str]:
    """Reports a coordinate or size that is not a multiple of 5 ft."""
    files = [
        loaded for loaded in world.entities if loaded.copy_of is None
    ] + list(world.templates.values())
    return [
        f"{loaded.path}: {what} {list(values)} is not on the 5-ft grid"
        for loaded in files
        for what, values in _grid_values(loaded.entity)
        if any(value % SQUARE for value in values)
    ]


@lint_rule("location_size")
def check_location_size(ruleset: Ruleset, world: World) -> list[str]:
    """Reports a location more than 300 ft on a side."""
    found: list[str] = []
    for loaded in _sized(world).values():
        width, depth = loaded.entity.size or (0, 0)
        if max(width, depth) > MAX_LOCATION_SIDE:
            found.append(
                f"{loaded.path}: '{loaded.entity.id}' is {width} by {depth} "
                f"ft; at most {MAX_LOCATION_SIDE} ft on a side"
            )
    return found


def _placement_names(world: World, loaded: LoadedEntity) -> list[str]:
    entities = {e.entity.id: e.entity for e in world.entities}
    found: list[str] = []
    for index, placement in enumerate(loaded.entity.layout):
        where = f"{loaded.path}: layout[{index}]"
        if placement.template is not None:
            template = world.templates.get(placement.template)
            if template is None:
                found.append(
                    f"{where} names unknown template '{placement.template}'"
                )
            elif placement.size is not None and (
                template.entity.type != EntityType.FEATURE
            ):
                found.append(
                    f"{where}: only features take a `size`; "
                    f"'{placement.template}' is a {template.entity.type}"
                )
            continue
        entity = entities.get(placement.source)
        if entity is None:
            found.append(f"{where} names unknown entity '{placement.source}'")
        elif entity.type == EntityType.LOCATION:
            found.append(f"{where} places location '{placement.source}'")
    return found


@lint_rule("layout_names_exist")
def check_layout_names(ruleset: Ruleset, world: World) -> list[str]:
    """Reports placements and template inventories naming nothing.

    Also a `size` on a placement that is not a feature, and a template
    copy whose `id` is already taken.
    """
    found: list[str] = []
    for loaded in _locations(world).values():
        found += _placement_names(world, loaded)
    for template in world.templates.values():
        found += [
            f"{template.path}: inventory names unknown template '{held}'"
            for held in template.entity.inventory
            if held not in world.templates
        ]
    return found + _taken_copy_ids(world)


def _taken_copy_ids(world: World) -> list[str]:
    """Reports a copy `id` that a file or an earlier placement already has.

    `place_layouts` skips such a placement, so only this rule sees it.
    """
    taken = {
        loaded.entity.id
        for loaded in world.entities
        if loaded.copy_of is None
    }
    found: list[str] = []
    for loaded in _locations(world).values():
        for index, placement in enumerate(loaded.entity.layout):
            if placement.id is None:
                continue
            if placement.id in taken:
                found.append(
                    f"{loaded.path}: layout[{index}] id '{placement.id}' is "
                    "already used"
                )
            taken.add(placement.id)
    return found


@lint_rule("placed_once")
def check_placed_once(ruleset: Ruleset, world: World) -> list[str]:
    """Reports a unique entity placed by more than one placement."""
    first: dict[str, Path] = {}
    found: list[str] = []
    for loaded in _locations(world).values():
        for placement in loaded.entity.layout:
            if placement.entity is None:
                continue
            if placement.entity in first:
                found.append(
                    f"{loaded.path}: '{placement.entity}' is already placed "
                    f"by {first[placement.entity]}"
                )
            else:
                first[placement.entity] = loaded.path
    return found


@lint_rule("located_on_a_grid")
def check_located_on_a_grid(ruleset: Ruleset, world: World) -> list[str]:
    """Reports something in a location that it has no square in.

    A location with a character in it needs a `size`, and anything in a
    location with a `size` needs a placement in its layout.
    """
    locations = _locations(world)
    found: list[str] = []
    for loaded in world.entities:
        entity = loaded.entity
        where = entity.relations.get(LOCATION)
        if where is None or where not in locations:
            continue
        location = locations[where].entity
        if location.size is None:
            if entity.type == EntityType.CHARACTER:
                found.append(
                    f"{locations[where].path}: '{where}' has character "
                    f"'{entity.id}' in it, so it needs a `size`"
                )
        elif entity.position is None:
            found.append(
                f"{loaded.path}: '{entity.id}' is in '{where}' but not "
                "placed in its layout"
            )
    return found


def _placement_problems(
    path: Path, entity: Entity, floor: set[Point], blockers: dict[Point, str]
) -> list[str]:
    squares = squares_of(entity)
    if any(value % SQUARE for value in entity.position or ()):
        return []  # reported by on_the_grid
    if not set(squares) <= floor:
        return [
            f"{path}: '{entity.id}' at {list(entity.position or ())} "
            "lies outside the location's size"
        ]
    in_the_way = sorted(
        {blockers[s] for s in squares if s in blockers} - {entity.id}
    )
    if in_the_way:
        return [
            f"{path}: '{entity.id}' at {list(entity.position or ())} "
            f"is on a square blocked by {in_the_way}"
        ]
    return []


@lint_rule("placed_inside")
def check_placed_inside(ruleset: Ruleset, world: World) -> list[str]:
    """Reports a placement outside its location or on a blocked square.

    A square is blocked when another placement's footprint blocks movement
    there at the start of play.
    """
    state = _state(world)
    found: list[str] = []
    for location_id, location in _sized(world).items():
        floor = _floor(location.entity)
        blockers = _blockers(world, location_id, state)
        for loaded in _in_location(world, location_id):
            if loaded.entity.position is not None:
                found += _placement_problems(
                    _placed_in(world, loaded), loaded.entity, floor, blockers
                )
    return found


@lint_rule("one_character_per_square")
def check_shared_squares(ruleset: Ruleset, world: World) -> list[str]:
    """Reports two characters on the same square of a location."""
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
                f"{_placed_in(world, loaded)}: '{entity.id}' shares square "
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
    """Reports an exit with no `at`, or one not on the edge of the size."""
    found: list[str] = []
    for loaded in _sized(world).values():
        floor = _floor(loaded.entity)
        for direction, way in loaded.entity.exits.items():
            if way.at is None:
                found.append(
                    f"{loaded.path}: exit '{direction}' needs `at`, its "
                    "square on the edge of the location's size"
                )
            elif not _on_edge(way.at, floor):
                found.append(
                    f"{loaded.path}: exit '{direction}' at {list(way.at)} "
                    "is not on the edge of the location's size"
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
    """Reports an exit square that can't be reached from the first exit.

    Features that block only while a requirement holds, such as doors, are
    counted as open: they can change during play.
    """
    found: list[str] = []
    for location_id, loaded in _sized(world).items():
        location = loaded.entity
        placed = [(d, w.at) for d, w in location.exits.items() if w.at]
        open_squares = _floor(location) - set(
            _blockers(world, location_id, None)
        )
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
    files = [
        loaded for loaded in world.entities if loaded.copy_of is None
    ] + list(world.templates.values())
    return [
        f"{loaded.path}: cover '{loaded.entity.cover}' is not a label in the "
        f"ruleset's '{COVER}' set {labels}"
        for loaded in files
        if loaded.entity.cover is not None
        and loaded.entity.cover not in labels
    ]

