"""Sight: what a character sees gets a handle and reveals its facts.

The first time a character sees an entity it gives it a handle, and it
learns the entity's `sight` facts.

Design: an after_command hook, so whatever a command changes, from a move
to an opened door, what each character now sees is revealed in the same
command; `Engine.begin` runs it once at world load (ADR 0037, ADR 0038).
"""

from tabletop_gm.core.entity import WIELDING, EntityType
from tabletop_gm.core.space.sight import visible_from
from tabletop_gm.core.state import GameState
from tabletop_gm.effects.context import EffectContext
from tabletop_gm.effects.interpreter import run
from tabletop_gm.effects.tree import Leaf
from tabletop_gm.modules.knowledge.model import (
    SIGHT,
    knowledge_of,
    knowledge_state,
    knows_rule,
    rules_by_ref,
)

REVEAL = "reveal"
"""The effect each sighting runs."""
ASSIGN_HANDLE = "assign_handle"
"""The effect run the first time a character perceives an entity."""


def in_view(state: GameState, viewer: str) -> list[str]:
    """Returns what a character sees in its location, carried items too.

    An item someone carries is seen when its holder is the viewer or is
    visible, and it is wielded or `shown` (ADR 0037 amendment).

    Args:
        state: The state.
        viewer: The character.

    Returns:
        Entity ids, not the viewer or its location: the viewer's own items,
        then each visible entity in id order, each followed by the items
        of its that are seen.
    """
    visible = sorted(visible_from(state, viewer))
    seen: list[str] = []
    for holder_id in [viewer, *visible]:
        if holder_id != viewer:
            seen.append(holder_id)
        holder = state.get(holder_id)
        seen += [
            item_id
            for item_id in holder.inventory
            if holder_id == viewer
            or holder.relations.get(WIELDING) == item_id
            or knowledge_of(state.get(item_id)).shown
        ]
    return seen


def seen_by(state: GameState, viewer: str) -> list[str]:
    """Returns what a character sees: its location, then what is in view.

    Args:
        state: The state.
        viewer: The character.

    Returns:
        Entity ids: the viewer's location first, then `in_view`. Empty if
        the viewer is in no location.
    """
    where = state.location_of(viewer)
    if where is None:
        return []
    return [where, *in_view(state, viewer)]


def unseen_sight_refs(state: GameState, viewer: str) -> list[str]:
    """Returns the `sight` facts in view that the viewer does not know.

    Args:
        state: The state.
        viewer: The character.

    Returns:
        Refs, by entity in `seen_by` order, facts before disclosures.
    """
    seen = seen_by(state, viewer)
    order = {entity_id: index for index, entity_id in enumerate(seen)}
    found = [
        (order[owner], ref)
        for ref, (owner, rule) in rules_by_ref(state).items()
        if owner in order
        and rule.reveal == SIGHT
        and not knows_rule(viewer, owner, rule)
    ]
    return [ref for _, ref in sorted(found, key=lambda item: item[0])]


def unhandled(state: GameState, viewer: str) -> list[str]:
    """Returns what the viewer perceives for the first time and can name.

    Args:
        state: The state.
        viewer: The character.

    Returns:
        Its location, then what is in view, that has a noun and no handle
        yet, in `seen_by` order.
    """
    held = knowledge_state(state).handles_of(viewer)
    return [
        entity_id
        for entity_id in seen_by(state, viewer)
        if entity_id not in held and state.get(entity_id).noun is not None
    ]


def reveal_sight(ctx: EffectContext) -> None:
    """Gives handles to, and reveals the `sight` facts of, what is seen.

    For every character: first a handle for each entity it perceives for
    the first time, then each `sight` fact it does not know. NPCs learn by
    the same rule as the player (ADR 0037); each change is an effect, so
    it is an event.

    Args:
        ctx: The command's context.
    """
    characters = [
        entity.id
        for entity in ctx.state.entities.values()
        if entity.type == EntityType.CHARACTER
    ]
    for viewer in characters:
        for entity_id in unhandled(ctx.state, viewer):
            params = {"to": viewer, "entity": entity_id}
            run(Leaf(effect=ASSIGN_HANDLE, params=params), ctx)
        for ref in unseen_sight_refs(ctx.state, viewer):
            run(Leaf(effect=REVEAL, params={"ref": ref, "to": viewer}), ctx)
