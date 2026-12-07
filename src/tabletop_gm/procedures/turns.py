"""Turns, rounds and mode changes (ADR 0024, ADR 0032).

The engine applies these rules inside a command's transaction: after every
command, and when a turn ends.
"""

from collections.abc import Iterable

from tabletop_gm.core.entity import Controller
from tabletop_gm.core.events import Event
from tabletop_gm.core.turns import Reaction, TurnOrder, Used
from tabletop_gm.effects.base import EFFECTS, HARMFUL, TARGET
from tabletop_gm.effects.context import EffectContext
from tabletop_gm.effects.interpreter import RESOLUTION, effect_named_by
from tabletop_gm.procedures.base import PROCEDURES
from tabletop_gm.procedures.initiative import roll_initiative
from tabletop_gm.procedures.participation import (
    HOSTILE,
    can_act,
    is_hostile_character,
    joining,
    participants,
    players,
)
from tabletop_gm.ruleset.content import ATTITUDE
from tabletop_gm.ruleset.modes import (
    COMBAT,
    FREEFORM,
    MOVEMENT_RULES,
    NO_BUDGET,
    ORDERS,
    Mode,
)

REACTION_DROPPED = "reaction.dropped"
"""The type of event recording an owed reaction lost to a mode change."""
COMBAT_START = "combat.start"
COMBAT_END = "combat.end"
JOINED = "combat.joined"
"""The type of event recording characters joining a fight at a round's end."""
TURN_START = "turn.start"
"""The type of event recording whose turn begins, in which round."""
TAG_EXPIRED = "combat.tag_expired"
"""The type of event recording that a timed tag ran out at a round's end."""
TURNED_HOSTILE = "combat.turned_hostile"
"""The type of event recording that a harmful command turned its target."""


def _is_harmful_event(event: Event) -> bool:
    name = effect_named_by(event.type)
    if name is not None:
        return HARMFUL in EFFECTS.get(name).categories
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


def budget_for(ctx: EffectContext, mode: Mode, actor: str) -> Used | None:
    """Returns what a turn in a mode may spend, before anything is spent.

    Args:
        ctx: The command context.
        mode: The mode.
        actor: Whose turn it is.

    Returns:
        A fresh budget; None in a mode without one.
    """
    if mode.budget == NO_BUDGET:
        return None
    rule = MOVEMENT_RULES.get(mode.budget.movement)
    return Used(
        feet_allowed=rule(ctx.state.get(actor), ctx.ruleset),
        actions_allowed=mode.budget.actions,
    )


def start_mode(
    ctx: EffectContext, name: str, characters: list[str]
) -> TurnOrder:
    """Switches to a mode: orders its characters and begins the first turn.

    Args:
        ctx: The command context; the turn order is stored in its state.
        name: The mode, e.g. "combat".
        characters: Who takes turns in it.

    Returns:
        The new turn order.
    """
    _drop_reactions(ctx, name)
    mode = ctx.ruleset.modes[name]
    ordered = ORDERS.get(mode.order)(ctx, characters)
    first = ordered.order[0]
    turns = TurnOrder(
        mode=name,
        order=tuple(ordered.order),
        current=first,
        used=budget_for(ctx, mode, first),
        initiative=ordered.initiative,
    )
    ctx.state.turn_order = turns
    return turns


def _drop_reactions(ctx: EffectContext, mode: str) -> None:
    """Records each owed reaction a new mode's turn order leaves out.

    Design: every change to the turn order is explained by an event, so
    a reaction that never gets its turn says so (ADR 0026 amendment).
    """
    turns = ctx.state.turn_order
    if turns is None:
        return
    for reaction in turns.reactions:
        ctx.record(
            REACTION_DROPPED,
            {
                "character": reaction.character,
                "trigger": reaction.trigger,
                "reason": f"{mode} started",
            },
        )


def ensure_turns(ctx: EffectContext) -> TurnOrder | None:
    """Starts freeform play if no mode has started yet (ADR 0032).

    Args:
        ctx: The command context.

    Returns:
        The turn order; None if there is no player character.
    """
    if ctx.state.turn_order is not None:
        return ctx.state.turn_order
    who = [p.id for p in players(ctx.state)]
    if not who:
        return None
    return start_mode(ctx, FREEFORM, who)


def start_combat(
    ctx: EffectContext, location: str, targets: Iterable[str] = ()
) -> TurnOrder:
    """Starts a fight: initiative for everyone taking part (ADR 0024).

    Args:
        ctx: The command context.
        location: Where the fight is.
        targets: Characters a harmful command targeted; they take part.

    Returns:
        The combat turn order.
    """
    who = participants(ctx.state, ctx.ruleset, location, targets)
    turns = start_mode(ctx, COMBAT, who)
    ctx.record(COMBAT_START, {"location": location, "order": list(turns.order)})
    return turns


def end_combat(ctx: EffectContext) -> TurnOrder | None:
    """Ends the fight: back to freeform (ADR 0032).

    Args:
        ctx: The command context.

    Returns:
        The freeform turn order; None if no player can act.
    """
    turns = ctx.state.turn_order
    ctx.record(COMBAT_END, {"round": turns.round if turns else None})
    # Design: a duration is a round of this combat; the next one counts
    # from 1 again, so no timed tag outlives its fight (ADR 0024).
    expire_tags(ctx, turns.round if turns else 0, all_timed=True)
    who = [p.id for p in players(ctx.state)]
    if not who:
        ctx.state.turn_order = None
        return None
    return start_mode(ctx, FREEFORM, who)


def fight_is_over(ctx: EffectContext, turns: TurnOrder) -> bool:
    """Whether no hostile participant who can act is where a player is.

    Args:
        ctx: The command context.
        turns: The combat turn order.

    Returns:
        True when combat should end (ADR 0024).
    """
    state = ctx.state
    where = {state.location_of(p.id) for p in players(state)}
    return not any(
        is_hostile_character(state.get(e)) and state.location_of(e) in where
        for e in turns.order
    )


def _fight_location(
    ctx: EffectContext, actor: str, events: list[Event]
) -> str | None:
    state = ctx.state
    if was_harmful(events) and state.location_of(actor) is not None:
        return state.location_of(actor)
    for player in players(state):
        here = state.location_of(player.id)
        if here is not None and joining(
            state, ctx.ruleset, here, {player.id}
        ):
            return here
    return None


def apply_mode_rules(
    ctx: EffectContext,
    actor: str,
    events: list[Event],
    joiners: Iterable[str] = (),
) -> None:
    """Applies the mode changes after a command (ADR 0024, ADR 0032).

    Characters a harmful command targeted turn hostile first. Out of
    combat, an allowed harmful command or a hostile character qualifying
    to take part starts combat; in combat, the fight ends when no hostile
    participant is left where a player is.

    Args:
        ctx: The command context, after the command ran.
        actor: Who acted.
        events: The command's events.
        joiners: Characters whose `join_combat` reaction fired; they take
            part in a fight that is on or starting (ADR 0033).
    """
    turn_hostile(ctx, events)
    turns = ctx.state.turn_order
    if turns is not None and turns.mode == COMBAT:
        newcomers = {j for j in joiners if j not in turns.order}
        if newcomers:
            turns = add_to_fight(ctx, turns, newcomers)
            ctx.state.turn_order = turns
        if fight_is_over(ctx, turns):
            end_combat(ctx)
        return
    location = _fight_location(ctx, actor, events)
    if location is not None:
        start_combat(
            ctx, location, [*harmful_targets_in(events), *joiners]
        )


def expire_tags(
    ctx: EffectContext, ended: int, *, all_timed: bool = False
) -> list[str]:
    """Removes the timed tags whose last round has ended (ADR 0030).

    Args:
        ctx: The command context.
        ended: The round that just ended.
        all_timed: Remove every timed tag: the combat its rounds belong
            to has ended (ADR 0024).

    Returns:
        The ids of the entities that lost a tag.
    """
    touched: list[str] = []
    for entity in list(ctx.state.entities.values()):
        expired = [
            t
            for t in entity.tags
            if t.until_round is not None
            and (all_timed or t.until_round <= ended)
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


def _join_at_round_end(ctx: EffectContext, turns: TurnOrder) -> TurnOrder:
    """Adds hostile characters that now qualify, by their initiative."""
    where = {ctx.state.location_of(e) for e in turns.order}
    newcomers: set[str] = set()
    for location in sorted(w for w in where if w is not None):
        newcomers |= joining(ctx.state, ctx.ruleset, location, set(turns.order))
    if not newcomers:
        return turns
    return add_to_fight(ctx, turns, newcomers)


def add_to_fight(
    ctx: EffectContext, turns: TurnOrder, newcomers: set[str]
) -> TurnOrder:
    """Places newcomers in a fight's order by their own initiative.

    Args:
        ctx: The command context; supplies the dice.
        turns: The combat turn order.
        newcomers: Characters joining, none of them in the order yet.

    Returns:
        The turn order with them placed (ADR 0024).
    """
    rolled = roll_initiative(ctx, sorted(newcomers))
    totals = {**turns.initiative, **{r.entity: r.total.value for r in rolled}}
    dex = {r.entity: r.dex for r in rolled}

    def key(entity: str) -> tuple[int, int, str]:
        score = dex.get(entity, ctx.state.get(entity).number("dex", 10))
        return (-totals.get(entity, 0), -score, entity)

    order = sorted([*turns.order, *newcomers], key=key)
    ctx.record(JOINED, {"joined": sorted(newcomers), "order": order})
    return turns.model_copy(
        update={"order": tuple(order), "initiative": totals}
    )


def end_turn(ctx: EffectContext) -> TurnOrder | None:
    """Ends the current turn and begins the next (ADR 0032).

    When the order wraps the round ends: timed tags from it expire, in
    combat newcomers join (ADR 0024), and the fight may be over.

    Args:
        ctx: The command context; the turn order is changed in place.

    Returns:
        The turn order now; None if there is none.
    """
    turns = ctx.state.turn_order
    if turns is None:
        return None
    state = ctx.state
    if turns.reacting is None:
        after = turns.order[turns.order.index(turns.current) + 1 :]
        following = [e for e in after if can_act(state.get(e))]
        if following:
            return _begin(ctx, turns, following[0], turns.round)
    # Design: reaction turns follow everyone in the order (ADR 0032).
    owed = [r for r in turns.reactions if can_act(state.get(r.character))]
    if owed:
        return _begin(
            ctx,
            turns.model_copy(update={"reactions": tuple(owed[1:])}),
            owed[0].character,
            turns.round,
            reacting=owed[0],
        )
    turns = turns.model_copy(update={"reactions": ()})
    expire_tags(ctx, ended=turns.round)
    if turns.mode == COMBAT:
        if fight_is_over(ctx, turns):
            return end_combat(ctx)
        turns = _join_at_round_end(ctx, turns)
    able = [e for e in turns.order if can_act(state.get(e))]
    if not able:
        return turns
    return _begin(ctx, turns, able[0], turns.round + 1)


def _begin(
    ctx: EffectContext,
    turns: TurnOrder,
    actor: str,
    round_number: int,
    reacting: Reaction | None = None,
) -> TurnOrder:
    mode = ctx.ruleset.modes[turns.mode]
    begun = turns.model_copy(
        update={
            "current": actor,
            "round": round_number,
            "used": budget_for(ctx, mode, actor),
            "reacting": reacting,
        }
    )
    ctx.state.turn_order = begun
    data: dict[str, object] = {"current": actor, "round": round_number}
    if reacting is not None:
        data["reacting_to"] = reacting.trigger
    ctx.record(TURN_START, data)
    return begun
