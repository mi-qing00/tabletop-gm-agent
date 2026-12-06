"""`aggressive`: close in on the nearest visible player, then attack."""

from tabletop_gm.behaviours.base import CommandChoice, behaviour
from tabletop_gm.core.entity import DEFEATED, Controller
from tabletop_gm.core.space.distance import NoPosition, distance_between
from tabletop_gm.core.space.sight import sees
from tabletop_gm.core.state import GameState
from tabletop_gm.ruleset.content import Ruleset
from tabletop_gm.ruleset.stats import reach, wielded

WALK = "walk"
ATTACK = "attack"


def _feet(state: GameState, a: str, b: str) -> int | None:
    try:
        return distance_between(state, a, b)
    except NoPosition:
        return None


def nearest_visible_player(state: GameState, character: str) -> str | None:
    """Returns the nearest player character the character can see.

    Args:
        state: The state.
        character: The character looking.

    Returns:
        The id of the closest visible player character not defeated in the
        character's location, ties broken by id; None if it sees none.
    """
    here = state.location_of(character)
    if here is None:
        return None
    seen: list[tuple[int, str]] = []
    for entity in state.entities.values():
        if (
            entity.controller != Controller.PLAYER
            or entity.has_tag(DEFEATED)
            or state.location_of(entity.id) != here
        ):
            continue
        feet = _feet(state, character, entity.id)
        if feet is not None and sees(state, character, entity.id).visible:
            seen.append((feet, entity.id))
    return min(seen)[1] if seen else None


@behaviour("aggressive")
def aggressive(
    state: GameState, character: str, ruleset: Ruleset
) -> CommandChoice | None:
    """Attacks the nearest visible player in reach, or walks toward them.

    Args:
        state: The state.
        character: The character whose turn it is.
        ruleset: Supplies the default reach.

    Returns:
        `attack` once the target is within reach, `walk` toward it
        otherwise, or None to end the turn: no player is visible, or the
        turn can't pay for what it would do next.
    """
    target = nearest_visible_player(state, character)
    if target is None:
        return None
    feet = _feet(state, character, target)
    weapon = wielded(state, state.get(character))
    in_reach = feet is not None and feet <= reach(weapon, ruleset)
    # Design: stop rather than choose what the budget refuses, so a turn
    # ends quietly once it is spent (ADR 0024, ADR 0032).
    turns = state.turn_order
    used = turns.used if turns and turns.current == character else None
    if in_reach:
        if used is not None and not used.may_act:
            return None
        return CommandChoice(command=ATTACK, args={"target": target})
    if used is not None and not used.may_move:
        return None
    return CommandChoice(command=WALK, args={"toward": target})
