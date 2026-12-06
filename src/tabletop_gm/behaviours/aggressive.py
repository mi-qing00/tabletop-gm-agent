"""`aggressive`: close in on the nearest player, then attack."""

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


def nearest_player(state: GameState, character: str) -> str | None:
    """Returns the nearest player character not defeated.

    Args:
        state: The state.
        character: The character looking.

    Returns:
        The id of the closest one in the character's location, ties broken
        by id; one without a position counts as farthest. None if there is
        none.
    """
    here = state.location_of(character)
    targets = [
        e.id
        for e in state.entities.values()
        if e.controller == Controller.PLAYER
        and not e.has_tag(DEFEATED)
        and here is not None
        and state.location_of(e.id) == here
    ]
    if not targets:
        return None

    def key(target: str) -> tuple[bool, int, str]:
        feet = _feet(state, character, target)
        return (feet is None, feet or 0, target)

    return min(targets, key=key)


@behaviour("aggressive")
def aggressive(
    state: GameState, character: str, ruleset: Ruleset
) -> CommandChoice | None:
    """Walks toward the nearest player until in reach, then attacks.

    Args:
        state: The state.
        character: The character whose turn it is.
        ruleset: Supplies the default reach.

    Returns:
        `attack` once the target is within reach and in sight, `walk`
        toward it otherwise, or None when there is nobody to fight or the
        turn can't pay for what it would do next.
    """
    target = nearest_player(state, character)
    if target is None:
        return None
    feet = _feet(state, character, target)
    weapon = wielded(state, state.get(character))
    in_reach = (
        feet is not None
        and feet <= reach(weapon, ruleset)
        and sees(state, character, target).visible
    )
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
