"""When combat starts and ends, and who takes part (ADR 0024).

The engine applies these rules inside the turn's transaction after every
action.
"""

from collections.abc import Iterable

from tabletop_gm.core.combat import Combat
from tabletop_gm.core.entity import DEFEATED, Controller, Entity, Kind
from tabletop_gm.core.events import Event
from tabletop_gm.core.state import Band, GameState
from tabletop_gm.effects.base import EFFECTS
from tabletop_gm.effects.context import EffectContext
from tabletop_gm.effects.interpreter import RESOLUTION
from tabletop_gm.procedures.base import PROCEDURES
from tabletop_gm.procedures.initiative import roll_initiative
from tabletop_gm.ruleset.content import ATTITUDE

HOSTILE = "hostile"
"""The category of hostile effects and procedures, and the attitude of a
creature that fights the players."""
COMBAT_START = "combat.start"
COMBAT_END = "combat.end"
_EFFECT_PREFIX = "effect."
# A hostile creature this close to a player starts a fight.
_CLOSE = (Band.NEAR, Band.ENGAGED)


def can_act(entity: Entity) -> bool:
    """Whether an entity can take a turn: a character not defeated.

    Args:
        entity: Any entity.

    Returns:
        True for a character without the `defeated` tag (ADR 0021).
    """
    return entity.kind == Kind.CHARACTER and not entity.has_tag(DEFEATED)


def is_hostile_creature(entity: Entity) -> bool:
    """Whether an entity is a GM-controlled creature hostile to the players.

    Args:
        entity: Any entity.

    Returns:
        True for a character that can act, is not player-controlled, and
        whose attitude is `hostile`.
    """
    return (
        can_act(entity)
        and entity.controller != Controller.PLAYER
        and entity.attributes.get(ATTITUDE) == HOSTILE
    )


def _players(state: GameState) -> list[Entity]:
    return [
        e
        for e in state.entities.values()
        if e.controller == Controller.PLAYER and e.kind == Kind.CHARACTER
    ]


def _in(state: GameState, location: str | None) -> list[Entity]:
    return [
        e
        for e in state.entities.values()
        if location is not None and state.location_of(e.id) == location
    ]


def was_hostile(events: Iterable[Event]) -> bool:
    """Whether any event is a hostile effect or procedure.

    Args:
        events: Events of one action.

    Returns:
        True if an effect or a resolved procedure in the `hostile` category
        ran, hit or miss.
    """
    for event in events:
        if event.kind.startswith(_EFFECT_PREFIX):
            name = event.kind.removeprefix(_EFFECT_PREFIX)
            if name in EFFECTS and HOSTILE in EFFECTS.get(name).categories:
                return True
        if event.kind == RESOLUTION:
            name = str(event.data.get("procedure", ""))
            if (
                name in PROCEDURES
                and HOSTILE in PROCEDURES.get(name).categories
            ):
                return True
    return False


def fight_location(state: GameState, actor: str, hostile: bool) -> str | None:
    """Returns where a fight should start, if anywhere.

    Args:
        state: The state after the action.
        actor: Who acted.
        hostile: Whether the action was hostile.

    Returns:
        The actor's location after a hostile action; else the location of a
        player with a hostile creature near or engaged; else None.
    """
    if hostile and state.location_of(actor) is not None:
        return state.location_of(actor)
    for player in _players(state):
        if not can_act(player):
            continue
        here = state.location_of(player.id)
        for other in _in(state, here):
            if is_hostile_creature(other) and (
                state.band_between(player.id, other.id) in _CLOSE
            ):
                return here
    return None


def fight_is_over(state: GameState) -> bool:
    """Whether no hostile creature that can act is where any player is.

    Args:
        state: The current state.

    Returns:
        True when combat should end (ADR 0024).
    """
    return not any(
        is_hostile_creature(other)
        for player in _players(state)
        for other in _in(state, state.location_of(player.id))
    )


def start_combat(ctx: EffectContext, location: str) -> Combat:
    """Starts a fight: rolls initiative for every character able to act.

    Args:
        ctx: The turn's context; the combat is stored in its state.
        location: Where the fight is.

    Returns:
        The new combat, first in order to act.
    """
    combatants = [e.id for e in _in(ctx.state, location) if can_act(e)]
    order = roll_initiative(ctx, combatants)
    combat = Combat(order=tuple(order), current=order[0])
    ctx.state.combat = combat
    ctx.record(COMBAT_START, {"location": location, "order": order})
    return combat


def end_combat(ctx: EffectContext) -> None:
    """Ends the fight in progress.

    Args:
        ctx: The turn's context.
    """
    combat = ctx.state.combat
    ctx.state.combat = None
    ctx.record(COMBAT_END, {"round": combat.round if combat else None})


def apply_combat_rules(
    ctx: EffectContext, actor: str, events: list[Event]
) -> None:
    """Starts or ends combat after an action (ADR 0024).

    Args:
        ctx: The turn's context, after the action ran.
        actor: Who acted.
        events: The action's events, to tell whether it was hostile.
    """
    if ctx.state.combat is None:
        location = fight_location(ctx.state, actor, was_hostile(events))
        if location is not None:
            start_combat(ctx, location)
    elif fight_is_over(ctx.state):
        end_combat(ctx)


def next_turn(ctx: EffectContext) -> Combat | None:
    """Begins the next combatant's turn.

    Args:
        ctx: The turn's context; its combat is advanced in place.

    Returns:
        The advanced combat, or None if there is no fight.
    """
    combat = ctx.state.combat
    if combat is None:
        return None
    advanced = combat.advance(lambda e: can_act(ctx.state.get(e)))
    ctx.state.combat = advanced
    ctx.record(
        "combat.turn",
        {"current": advanced.current, "round": advanced.round},
    )
    return advanced
