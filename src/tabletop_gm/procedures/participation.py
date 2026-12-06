"""Who takes part in a fight (ADR 0024).

Design: one place answers "would this character join?", so the move that
stops where combat would start (ADR 0029) and the rule that starts it agree.
"""

from collections.abc import Iterable

from tabletop_gm.core.context import StopMoving
from tabletop_gm.core.entity import DEFEATED, Controller, Entity, EntityType
from tabletop_gm.core.space.distance import feet_between
from tabletop_gm.core.space.geometry import Point
from tabletop_gm.core.space.grid import Grid
from tabletop_gm.core.space.sight import sees, sight_between
from tabletop_gm.core.state import GameState
from tabletop_gm.ruleset.content import ATTITUDE, Ruleset

HOSTILE = "hostile"
"""The attitude of a GM character that fights the players (ADR 0012)."""


def can_act(entity: Entity) -> bool:
    """Whether an entity can take a turn: a character not defeated.

    Args:
        entity: Any entity.

    Returns:
        True for a character without the `defeated` tag (ADR 0021).
    """
    return entity.type == EntityType.CHARACTER and not entity.has_tag(DEFEATED)


def is_hostile_character(entity: Entity) -> bool:
    """Whether an entity is a GM character hostile to the players.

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


def players(state: GameState) -> list[Entity]:
    """Returns the player characters who can act, by id.

    Args:
        state: The state.

    Returns:
        Every player-controlled character not defeated.
    """
    return sorted(
        (
            e
            for e in state.entities.values()
            if e.controller == Controller.PLAYER and can_act(e)
        ),
        key=lambda e: e.id,
    )


def _within(state: GameState, ruleset: Ruleset, a: str, b: str) -> bool:
    here, there = state.get(a).position, state.get(b).position
    if here is None or there is None:
        return False
    return feet_between(here, there) <= ruleset.join_distance


def qualifies(
    state: GameState, ruleset: Ruleset, character: str, participant: str
) -> bool:
    """Whether a hostile character joins because of one player character.

    Args:
        state: The state.
        ruleset: Supplies the join distance.
        character: A hostile character.
        participant: A player character taking part.

    Returns:
        True when they are in one location, within the join distance, and
        the character can see the participant.
    """
    where = state.location_of(character)
    if where is None or where != state.location_of(participant):
        return False
    if not _within(state, ruleset, character, participant):
        return False
    return sees(state, character, participant).visible


def participants(
    state: GameState,
    ruleset: Ruleset,
    location: str,
    targets: Iterable[str] = (),
) -> list[str]:
    """Returns who takes part in a fight at a location (ADR 0024).

    The players there take part, and so does every character a harmful
    command targeted, wherever it is. A hostile character there joins when
    it is within the join distance of a player character taking part and
    can see them.

    Args:
        state: The state.
        ruleset: Supplies the join distance.
        location: Where the fight is.
        targets: Characters a harmful command targeted.

    Returns:
        Participant ids, sorted.
    """
    joined = {
        p.id for p in players(state) if state.location_of(p.id) == location
    }
    joined |= {t for t in targets if can_act(state.get(t))}
    return sorted(joined | joining(state, ruleset, location, joined))


def joining(
    state: GameState, ruleset: Ruleset, location: str, joined: set[str]
) -> set[str]:
    """Returns the hostile characters that qualify, given who has joined.

    Design: joining anchors on player characters taking part, so a goblin
    that sees only an attacked rat stays out (ADR 0024). Newcomers are
    never players, so one pass finds everyone the repeated rule would.

    Args:
        state: The state.
        ruleset: Supplies the join distance.
        location: Where the fight is.
        joined: Who takes part already.

    Returns:
        The newcomers.
    """
    anchors = sorted(p.id for p in players(state) if p.id in joined)
    return {
        e.id
        for e in state.entities.values()
        if is_hostile_character(e)
        and e.id not in joined
        and state.location_of(e.id) == location
        and any(qualifies(state, ruleset, e.id, p) for p in anchors)
    }


def would_start_combat(
    state: GameState,
    ruleset: Ruleset,
    grid: Grid,
    mover: str,
    square: Point,
) -> bool:
    """Whether a player standing on a square would make combat start.

    Args:
        state: The state, with the mover anywhere.
        ruleset: Supplies the join distance.
        grid: The mover's location's grid.
        mover: A player character.
        square: The square to test.

    Returns:
        True if a hostile character there is within the join distance of
        the square and can see it (ADR 0024, ADR 0029).
    """
    for entity in state.entities.values():
        if not is_hostile_character(entity) or entity.position is None:
            continue
        if state.location_of(entity.id) != grid.location or entity.id == mover:
            continue
        if feet_between(entity.position, square) > ruleset.join_distance:
            continue
        if sight_between(grid, entity.position, square).visible:
            return True
    return False


def stop_where_combat_starts(ruleset: Ruleset) -> StopMoving:
    """Returns the `stop_moving` answer for play out of combat.

    Design: `move` asks at each square; this answers "would combat start
    here?" for a player mover, so effects never import this module
    (ADR 0007, ADR 0029).

    Args:
        ruleset: Supplies the join distance.

    Returns:
        A function true on a square where a player mover would start combat.
    """

    def stop(state: GameState, mover: str, square: Point) -> bool:
        moving = state.get(mover)
        location = state.location_of(mover)
        if moving.controller != Controller.PLAYER or location is None:
            return False
        grid = Grid.build(state, location)
        return would_start_combat(state, ruleset, grid, mover, square)

    return stop
