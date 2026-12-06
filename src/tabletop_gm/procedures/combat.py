"""When combat starts and ends, and who takes part (ADR 0024).

The engine applies these rules inside the command's transaction after every
command.
"""

from collections.abc import Iterable

from tabletop_gm.core.combat import Combat, Used
from tabletop_gm.core.entity import DEFEATED, Controller, Entity, EntityType
from tabletop_gm.core.events import Event
from tabletop_gm.core.state import Band, GameState
from tabletop_gm.effects.base import EFFECTS, HARMFUL, TARGET
from tabletop_gm.effects.context import EffectContext
from tabletop_gm.effects.interpreter import EFFECT_PREFIX, RESOLUTION
from tabletop_gm.procedures.base import PROCEDURES
from tabletop_gm.procedures.initiative import roll_initiative
from tabletop_gm.ruleset.content import ATTITUDE
from tabletop_gm.ruleset.stats import speed

HOSTILE = "hostile"
"""The attitude of a creature that fights the players (ADR 0012)."""
COMBAT_START = "combat.start"
COMBAT_END = "combat.end"
TAG_EXPIRED = "combat.tag_expired"
"""The type of event recording that a timed tag ran out at a round's end."""
TURNED_HOSTILE = "combat.turned_hostile"
"""The type of event recording that a harmful command turned its target."""
# A hostile creature this close to a participant takes part in a fight.
# TODO(qing): M2.5 - replace with 30 ft and sight (ADR 0024, ADR 0029).
_CLOSE = (Band.NEAR, Band.ENGAGED)


def can_act(entity: Entity) -> bool:
    """Whether an entity can take a turn: a character not defeated.

    Args:
        entity: Any entity.

    Returns:
        True for a character without the `defeated` tag (ADR 0021).
    """
    return entity.type == EntityType.CHARACTER and not entity.has_tag(DEFEATED)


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
        if e.controller == Controller.PLAYER and e.type == EntityType.CHARACTER
    ]


def _in(state: GameState, location: str | None) -> list[Entity]:
    return [
        e
        for e in state.entities.values()
        if location is not None and state.location_of(e.id) == location
    ]


def _is_harmful_event(event: Event) -> bool:
    if event.type.startswith(EFFECT_PREFIX):
        name = event.type.removeprefix(EFFECT_PREFIX)
        return name in EFFECTS and HARMFUL in EFFECTS.get(name).categories
    if event.type == RESOLUTION:
        name = str(event.data.get("procedure", ""))
        return name in PROCEDURES and HARMFUL in PROCEDURES.get(name).categories
    return False


def was_harmful(events: Iterable[Event]) -> bool:
    """Whether any event is a harmful effect or procedure.

    Args:
        events: Events of one command.

    Returns:
        True if an effect or a resolved procedure in the `harmful` category
        ran, hit or miss.
    """
    return any(_is_harmful_event(event) for event in events)


def harmful_targets_in(events: Iterable[Event]) -> list[str]:
    """Returns who the harmful effects and procedures among events targeted.

    Args:
        events: Events of one command.

    Returns:
        Target ids in the order they were first targeted.
    """
    found: list[str] = []
    for event in events:
        target = event.data.get(TARGET)
        if (
            _is_harmful_event(event)
            and isinstance(target, str)
            and target not in found
        ):
            found.append(target)
    return found


def turn_hostile(ctx: EffectContext, events: Iterable[Event]) -> list[str]:
    """Makes each creature a harmful command targeted hostile (ADR 0024).

    Args:
        ctx: The command context, after the command ran.
        events: The command's events.

    Returns:
        The ids of the creatures whose attitude changed.
    """
    turned: list[str] = []
    for target in harmful_targets_in(events):
        if target not in ctx.state.entities:
            continue
        entity = ctx.state.get(target)
        if not can_act(entity) or entity.controller == Controller.PLAYER:
            continue
        before = entity.attributes.get(ATTITUDE)
        if before == HOSTILE:
            continue
        # Design: written directly, like the combat state, because a
        # creature need not have had an attitude before (ADR 0012).
        ctx.state.replace(entity.with_attributes(**{ATTITUDE: HOSTILE}))
        ctx.record(TURNED_HOSTILE, {"entity": target, "before": before})
        turned.append(target)
    return turned


def participants(state: GameState, location: str) -> list[str]:
    """Returns who takes part in a fight at a location (ADR 0024).

    The players there who can act take part. A hostile creature joins when
    it is near or engaged with someone taking part; the rule repeats until
    nobody new qualifies, so a group joins together.

    Args:
        state: The current state.
        location: Where the fight is.

    Returns:
        Participant ids, in state order.
    """
    here = [e for e in _in(state, location) if can_act(e)]
    joined = {e.id for e in here if e.controller == Controller.PLAYER}
    waiting = [e.id for e in here if is_hostile_creature(e)]
    added = True
    while added:
        added = False
        for creature in waiting:
            if creature not in joined and any(
                state.band_between(creature, other) in _CLOSE
                for other in joined
            ):
                joined.add(creature)
                added = True
    return [e.id for e in here if e.id in joined]


def fight_location(state: GameState, actor: str, harmful: bool) -> str | None:
    """Returns where a fight should start, if anywhere.

    Args:
        state: The state after the command.
        actor: Who acted.
        harmful: Whether the command was harmful.

    Returns:
        The actor's location after a harmful command; else the location of a
        player with a hostile creature near or engaged; else None.
    """
    if harmful and state.location_of(actor) is not None:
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


def fight_is_over(state: GameState, combat: Combat) -> bool:
    """Whether no hostile participant who can act is where a player is.

    Args:
        state: The current state.
        combat: The fight in progress.

    Returns:
        True when combat should end (ADR 0024).
    """
    player_locations = {
        state.location_of(player.id) for player in _players(state)
    }
    return not any(
        is_hostile_creature(state.get(e))
        and state.location_of(e) in player_locations
        for e in combat.order
    )


def start_combat(ctx: EffectContext, location: str) -> Combat:
    """Starts a fight: rolls initiative for everyone taking part.

    Args:
        ctx: The command context; the combat is stored in its state.
        location: Where the fight is.

    Returns:
        The new combat, first in order to act.
    """
    order = roll_initiative(ctx, participants(ctx.state, location))
    first = ctx.state.get(order[0])
    combat = Combat(
        order=tuple(order),
        current=first.id,
        used=Used(feet_allowed=speed(first, ctx.ruleset)),
    )
    ctx.state.combat = combat
    ctx.record(COMBAT_START, {"location": location, "order": order})
    return combat


def end_combat(ctx: EffectContext) -> None:
    """Ends the fight in progress.

    Args:
        ctx: The command context.
    """
    combat = ctx.state.combat
    ctx.state.combat = None
    ctx.record(COMBAT_END, {"round": combat.round if combat else None})


def apply_combat_rules(
    ctx: EffectContext, actor: str, events: list[Event]
) -> None:
    """Applies the combat rules after a command (ADR 0024).

    Creatures a harmful command targeted turn hostile first; then combat
    starts or ends.

    Args:
        ctx: The command context, after the command ran.
        actor: Who acted.
        events: The command's events, to tell whether it was harmful.
    """
    turn_hostile(ctx, events)
    combat = ctx.state.combat
    if combat is None:
        location = fight_location(ctx.state, actor, was_harmful(events))
        if location is not None:
            start_combat(ctx, location)
    elif fight_is_over(ctx.state, combat):
        end_combat(ctx)


def expire_tags(ctx: EffectContext, ended: int) -> list[str]:
    """Removes the timed tags whose last round has ended (ADR 0030).

    Args:
        ctx: The command context.
        ended: The round that just ended.

    Returns:
        The ids of the entities that lost a tag.
    """
    touched: list[str] = []
    for entity in list(ctx.state.entities.values()):
        expired = [
            t
            for t in entity.tags
            if t.until_round is not None and t.until_round <= ended
        ]
        if not expired:
            continue
        kept = [t for t in entity.tags if t not in expired]
        # Design: written directly, like the combat state: the round's end
        # is a combat rule, not a command that could be refused (ADR 0024).
        ctx.state.replace(entity.with_tags(*kept))
        for tag in expired:
            ctx.record(
                TAG_EXPIRED,
                {"entity": entity.id, "tag": tag.name, "round": ended},
            )
        touched.append(entity.id)
    return touched


def next_turn(ctx: EffectContext) -> Combat | None:
    """Begins the next combatant's turn.

    When the order wraps, the round that ended takes its timed tags with
    it.

    Args:
        ctx: The command context; its combat is advanced in place.

    Returns:
        The advanced combat, or None if there is no fight.
    """
    combat = ctx.state.combat
    if combat is None:
        return None
    advanced = combat.advance(
        lambda e: can_act(ctx.state.get(e)),
        lambda e: speed(ctx.state.get(e), ctx.ruleset),
    )
    if advanced.round > combat.round:
        expire_tags(ctx, ended=advanced.round - 1)
    ctx.state.combat = advanced
    ctx.record(
        "combat.turn",
        {"current": advanced.current, "round": advanced.round},
    )
    return advanced
