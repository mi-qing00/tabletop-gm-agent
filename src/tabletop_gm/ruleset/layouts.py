"""Turns locations' layouts into placed entities (ADR 0031).

Design: a template is copied once per placement, and its copies get ids
from the `IdFactory` with the template's name as the slug (ADR 0016), in
file order and then layout order, so the same content always gives the
same ids. A placement that names something missing, or places a unique
entity twice, is skipped here and reported by the layout lint rules; one
that can't be made at all, such as a copy whose `id` is taken, raises.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from tabletop_gm.core.entity import (
    LOCATION,
    Entity,
    EntityType,
    freeze,
)
from tabletop_gm.core.ids import IdFactory
from tabletop_gm.core.space.layout import Placement
from tabletop_gm.core.state import GameState

TEMPLATE_PREFIX = "tpl"
"""Every template id starts with this and a dot (ADR 0031)."""

TYPE_PREFIXES: Mapping[EntityType, str] = {
    EntityType.CHARACTER: "npc",
    EntityType.ITEM: "item",
    EntityType.FEATURE: "feat",
    EntityType.LOCATION: "loc",
}
"""The id prefix a template's copies get, by the template's type."""



class LayoutError(ValueError):
    """A placement that can't be made (ADR 0031).

    Attributes:
        location: The id of the location whose layout has it.
        index: Its position in the layout.
    """

    def __init__(self, location: str, index: int, message: str) -> None:
        """Creates the error.

        Args:
            location: The location's id.
            index: The placement's position in the layout.
            message: What is wrong.
        """
        super().__init__(f"layout[{index}] {message}")
        self.location = location
        self.index = index


@dataclass(frozen=True)
class Placed:
    """An entity after layouts are applied.

    Attributes:
        entity: The entity, with its position if it was placed.
        placed_by: The location whose layout made or placed it; None if
            no layout did.
        copy_of: The template it was copied from; None for a unique
            entity.
    """

    entity: Entity
    placed_by: str | None = None
    copy_of: str | None = None


def is_template_id(entity_id: str) -> bool:
    """Whether an id names a template.

    Args:
        entity_id: Any id.

    Returns:
        True for ids such as "tpl.goblin".
    """
    return entity_id.startswith(f"{TEMPLATE_PREFIX}.")


def template_name(template_id: str) -> str:
    """Returns the name part of a template id: "goblin" for "tpl.goblin".

    Args:
        template_id: A template's id.

    Returns:
        The part after the dot.
    """
    return template_id.split(".", 1)[1]


def place_layouts(
    entities: Sequence[Entity], templates: Mapping[str, Entity]
) -> list[Placed]:
    """Applies every location's layout, in file order then layout order.

    Args:
        entities: The world's unique entities, in file order.
        templates: Templates by id.

    Returns:
        One entry per given entity, in the same order, placed if a layout
        placed it; then every template copy in the order it was made. A
        repeated id is returned unchanged for the lint rules to report.

    Raises:
        LayoutError: If a copy's `id` is already taken, or its overrides
            don't make a valid entity.
    """
    state = GameState()
    placed: dict[str, Placed] = {}
    for entity in entities:
        if entity.id not in placed:
            placed[entity.id] = Placed(entity)
            state.add(entity)
    unique = set(placed)
    for location in entities:
        for index, placement in enumerate(location.layout):
            if placement.entity is not None:
                _place_entity(placement, location.id, placed, state)
                continue
            try:
                _place_copy(placement, location.id, placed, state, templates)
            # A pydantic ValidationError is a ValueError too.
            except ValueError as error:
                raise LayoutError(location.id, index, str(error)) from None
    given: list[Placed] = []
    seen: set[str] = set()
    for entity in entities:
        # The first entity with an id is the one placed; a repeat stays as
        # it was.
        given.append(Placed(entity) if entity.id in seen else placed[entity.id])
        seen.add(entity.id)
    copies = [p for key, p in placed.items() if key not in unique]
    return given + copies


def _place_entity(
    placement: Placement,
    location: str,
    placed: dict[str, Placed],
    state: GameState,
) -> None:
    found = placed.get(placement.source)
    if found is None or found.placed_by is not None:
        return  # unknown, or placed twice: the lint rules report it
    if found.entity.type == EntityType.LOCATION:
        return
    moved = _at(found.entity, placement, location)
    placed[moved.id] = Placed(moved, location)
    state.replace(moved)


def _place_copy(
    placement: Placement,
    location: str,
    placed: dict[str, Placed],
    state: GameState,
    templates: Mapping[str, Entity],
) -> None:
    template = templates.get(placement.source)
    if template is None:
        return  # reported by the lint rules
    if placement.id is not None and placement.id in state.entities:
        # Design: a taken id fails loading; skipping the copy would leave
        # the author's named entity silently missing (ADR 0031).
        raise ValueError(f"id '{placement.id}' is already taken")
    copy_id = placement.id or _mint(template, state)
    copy = _at(template, placement, location)
    if placement.overrides is not None:
        copy = copy.overridden(placement.overrides)
    copy, items = _copy(copy, copy_id, state, templates)
    state.add(copy)
    placed[copy.id] = Placed(copy, location, template.id)
    for item, held in items:
        placed[item.id] = Placed(item, location, held)


def _mint(template: Entity, state: GameState) -> str:
    return IdFactory().mint(
        TYPE_PREFIXES[template.type], template_name(template.id), state
    )


def _copy(
    template: Entity,
    copy_id: str,
    state: GameState,
    templates: Mapping[str, Entity],
) -> tuple[Entity, list[tuple[Entity, str]]]:
    """Copies a template and, one each, the templates in its inventory.

    Returns:
        The copy (not yet in the state) and every inventory copy with its
        template's id, nested ones included; those are added to the state
        as they are made.
    """
    made: list[tuple[Entity, str]] = []
    renamed: dict[str, str] = {}
    for held in template.inventory:
        held_template = templates.get(held)
        if held_template is None:
            continue  # reported by the lint rules
        item, inner = _copy(
            held_template, _mint(held_template, state), state, templates
        )
        state.add(item)
        renamed[held] = item.id
        made += [(item, held), *inner]
    # Design: a relation to a template in the inventory, such as the
    # goblin wielding its knife, points to this copy's own instance.
    relations = {
        name: renamed.get(target, target)
        for name, target in template.relations.items()
    }
    copy = template.model_copy(
        update={
            "id": copy_id,
            "inventory": tuple(
                renamed[h] for h in template.inventory if h in renamed
            ),
            "relations": freeze(relations),
        }
    )
    return copy, made


def _at(entity: Entity, placement: Placement, location: str) -> Entity:
    update: dict[str, object] = {
        "position": placement.at,
        "facing": placement.facing,
        "relations": freeze({**entity.relations, LOCATION: location}),
    }
    if placement.size is not None and entity.type == EntityType.FEATURE:
        update["size"] = placement.size
    return entity.model_copy(update=update)
