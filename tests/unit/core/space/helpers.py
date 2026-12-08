"""Small locations built in code for the space tests."""

from typing import Any

from tabletop_gm.core.entity import Entity
from tabletop_gm.core.space.grid import Grid
from tabletop_gm.core.state import GameState

ROOM = "loc.room"


def room(
    size: tuple[int, int] | None = (60, 40),
    room_id: str = ROOM,
    **fields: Any,
) -> Entity:
    return Entity.model_validate(
        {
            "id": room_id,
            "type": "location",
            "noun": "place",
            "name": room_id,
            "size": None if size is None else list(size),
            **fields,
        }
    )


def creature(
    entity_id: str,
    at: tuple[int, int],
    controller: str = "gm",
    room_id: str = ROOM,
    **attributes: Any,
) -> Entity:
    return Entity.model_validate(
        {
            "id": entity_id,
            "type": "character",
            "name": entity_id,
            "controller": controller,
            "attributes": attributes,
            "relations": {"location": room_id},
            "position": list(at),
        }
    )


def feature(entity_id: str, room_id: str = ROOM, **fields: Any) -> Entity:
    return Entity.model_validate(
        {
            "id": entity_id,
            "type": "feature",
            "name": entity_id,
            "relations": {"location": room_id},
            **fields,
        }
    )


def placed(
    entity_id: str,
    rect: tuple[int, int, int, int],
    room_id: str = ROOM,
    **fields: Any,
) -> Entity:
    """A feature covering a rectangle `[x, y, width, depth]`."""
    x, y, width, depth = rect
    return feature(
        entity_id,
        room_id,
        position=[x, y],
        size=[width, depth],
        **fields,
    )


def pillar(rect=(25, 15, 10, 10), entity_id="feat.pillar") -> Entity:
    return placed(entity_id, rect, blocks={"movement": True, "sight": True})


def wall(rect: tuple[int, int, int, int], entity_id: str) -> Entity:
    return placed(entity_id, rect, blocks={"movement": True, "sight": True})


def state_of(*entities: Entity) -> GameState:
    state = GameState()
    for entity in entities:
        state.add(entity)
    return state


def cave(*extra: Entity) -> GameState:
    """The T1 cave: 60 by 40 ft, a pillar in the middle, the goblin east."""
    return state_of(
        room(),
        pillar(),
        creature("npc.goblin", (50, 20), attitude="hostile"),
        *extra,
    )


def grid_of(state: GameState, room_id: str = ROOM) -> Grid:
    return Grid.build(state, room_id)
