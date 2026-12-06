"""`aggressive`: close in on the nearest player, then attack."""

from tabletop_gm.behaviours.base import Choice, behaviour
from tabletop_gm.core.entity import DEFEATED, Controller
from tabletop_gm.core.state import Band, GameState

WALK = "walk"
ATTACK = "attack"
# Nearest first.
_DISTANCE = {Band.ENGAGED: 0, Band.NEAR: 1, Band.FAR: 2}


def nearest_player(state: GameState, creature: str) -> str | None:
    """Returns the nearest player-controlled character not defeated.

    Args:
        state: The state.
        creature: The creature looking.

    Returns:
        The id of the closest one in the creature's location, ties broken
        by id; None if there is none.
    """
    here = state.location_of(creature)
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
    return min(
        targets,
        key=lambda t: (_DISTANCE[state.band_between(creature, t)], t),
    )


@behaviour("aggressive")
def aggressive(state: GameState, creature: str) -> Choice | None:
    """Walks toward the nearest player until engaged, then attacks.

    Args:
        state: The state.
        creature: The creature whose turn it is.

    Returns:
        `walk` toward the target, `attack` once engaged, or None when there
        is nobody to fight.
    """
    target = nearest_player(state, creature)
    if target is None:
        return None
    if state.band_between(creature, target) == Band.ENGAGED:
        return Choice(command=ATTACK, args={"target": target})
    return Choice(command=WALK, args={"toward": target})
