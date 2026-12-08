"""Triggers: whether a GM character reacts to a command (ADR 0033).

Design: triggers decide whether a character acts; its controller, or a
scripted command, decides what. A model is never asked "do you want to
act?". Triggers are checked after each command, inside its transaction.
"""

from collections.abc import Iterable

from tabletop_gm.core.entity import JOIN_COMBAT, Controller, Entity, Trigger
from tabletop_gm.core.events import Event
from tabletop_gm.core.space.distance import NoPosition, distance_between
from tabletop_gm.core.space.sight import sees
from tabletop_gm.core.state import DifferentLocations, GameState
from tabletop_gm.core.turns import Cause, Reaction
from tabletop_gm.effects.context import EffectContext
from tabletop_gm.procedures.participation import can_act
from tabletop_gm.procedures.turns import harmful_targets_in, was_harmful
from tabletop_gm.ruleset.modes import PLAYER_LED

_FARTHEST = 1 << 30
"""Sorts after every real distance."""
REACTION_QUEUED = "reaction.queued"
"""The type of event recording that a character will get a reaction turn."""


def _sees_harm(
    state: GameState, character: Entity, actor: str, events: list[Event]
) -> bool:
    if not was_harmful(events):
        return False
    here = state.location_of(character.id)
    involved = [actor, *harmful_targets_in(events)]
    return any(
        who != character.id
        and who in state.entities
        and here is not None
        and state.location_of(who) == here
        and sees(state, character.id, who).visible
        for who in involved
    )


def fired(
    state: GameState,
    actor: str,
    addressed: str | None,
    events: list[Event],
    cause: Cause | None = None,
) -> list[Reaction]:
    """Returns the reactions a command fired, nearest to the actor first.

    Args:
        state: The state after the command, or after a refused attempt.
        actor: Who acted.
        addressed: Who the command addressed, worked out before it ran
            (`addressee`); None if nobody.
        events: The command's events; none for a refused attempt.
        cause: The command or attempt, kept with each reaction.

    Returns:
        At most one reaction per GM character, its first trigger in the
        order `addressed`, `harmful_in_view`; nearest first, then by id
        (ADR 0032).
    """
    found: list[Reaction] = []
    for character in state.entities.values():
        if (
            character.id == actor
            or not character.reacts_to
            or character.controller == Controller.PLAYER
            or not can_act(character)
        ):
            continue
        for trigger in Trigger:
            response = character.reacts_to.get(trigger)
            if response is None:
                continue
            holds = (
                character.id == addressed
                if trigger == Trigger.ADDRESSED
                else _sees_harm(state, character, actor, events)
            )
            if holds:
                found.append(
                    Reaction(
                        character=character.id,
                        trigger=trigger,
                        response=response,
                        source=actor,
                        cause=cause,
                    )
                )
                break
    return sorted(found, key=lambda r: _nearness(state, actor, r.character))


def _nearness(state: GameState, actor: str, other: str) -> tuple[int, str]:
    try:
        return (distance_between(state, actor, other), other)
    except (NoPosition, DifferentLocations):
        # One without a position, or elsewhere, counts as farthest.
        return (_FARTHEST, other)


def joiners(reactions: Iterable[Reaction]) -> list[str]:
    """Returns who a command's reactions put into the fight.

    Args:
        reactions: Fired reactions.

    Returns:
        The characters whose response is `join_combat`.
    """
    return [r.character for r in reactions if r.response == JOIN_COMBAT]


def queue_reactions(ctx: EffectContext, reactions: Iterable[Reaction]) -> None:
    """Owes a reaction turn to each character whose trigger fired.

    Design: in `player_led` order the reaction turns follow the players'
    turns this round, one per character (ADR 0032). Initiative order has no
    room for them; only `join_combat` acts there.

    Args:
        ctx: The command context, after the command ran.
        reactions: Fired reactions, in order.
    """
    turns = ctx.state.turn_order
    if turns is None:
        return
    if ctx.ruleset.modes[turns.mode].order != PLAYER_LED:
        return
    owed = {r.character for r in turns.reactions}
    if turns.reacting is not None:
        owed.add(turns.reacting.character)
    added: list[Reaction] = []
    for reaction in reactions:
        if reaction.response == JOIN_COMBAT or reaction.character in owed:
            continue
        owed.add(reaction.character)
        added.append(reaction)
        ctx.record(REACTION_QUEUED, reaction.model_dump(mode="json"))
    if added:
        ctx.state.turn_order = turns.model_copy(
            update={"reactions": (*turns.reactions, *added)}
        )
