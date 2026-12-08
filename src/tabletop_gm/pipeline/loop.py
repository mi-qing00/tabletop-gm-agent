"""The turn loop: runs turns until the player must act again (ADR 0032).

Design: the loop asks whose turn it is, asks that character's controller,
and has the engine run the choice; the engine never calls a controller.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Literal

from tabletop_gm.core.dice import Dice
from tabletop_gm.core.entity import Controller as ControlledBy
from tabletop_gm.core.state import GameState
from tabletop_gm.engine import CommandResult, Engine, TurnView
from tabletop_gm.pipeline.controllers import WAITING, Controller
from tabletop_gm.procedures.turns import TURN_START
from tabletop_gm.ruleset.modes import UNTIL_SPENT

MAX_STEPS = 200
"""Calls into the engine one run may make before it gives up."""
NEW = "new"
"""The player's turn ended and came round again."""
CONTINUES = "continues"
"""The player's turn is still the one it was, waiting with budget left."""

PlayerTurn = Literal["new", "continues"]
"""Whether the player's turn moved on during a run (ADR 0040 protocol)."""

class NoController(LookupError):
    """It is the turn of a character nobody answers for."""


class LoopRanOut(RuntimeError):
    """The run did not finish within `max_steps` calls."""


@dataclass
class Ran:
    """What a run did.

    Attributes:
        state: The state at the end.
        results: One result per command and per ended turn, in order.
        player_turn: `new` if the player's turn ended and came round
            again (or the turn otherwise moved on), `continues` if the
            same turn is still waiting.
    """

    state: GameState
    results: list[CommandResult] = field(default_factory=list[CommandResult])
    player_turn: PlayerTurn = CONTINUES


def _never(_: GameState) -> bool:
    return False


def run(
    engine: Engine,
    state: GameState,
    controllers: Mapping[str, Controller],
    dice: Dice,
    until: Callable[[GameState], bool] = _never,
    max_steps: int = MAX_STEPS,
    *,
    message: str | None = None,
) -> Ran:
    """Drives turns until the player must act again, or nobody can act.

    A GM character's turn ends when its controller chooses nothing, when a
    choice is refused (so a controller cannot loop on refusals), or when
    the engine ends it. A player's turn (ADR 0032 amendment):

    - its controller answers `WAITING`: the run returns;
    - it chooses nothing more: with `per_message` (freeform) the turn
      ends, if a command of this turn was carried out; with `until_spent`
      (combat), or when everything was refused, the run returns. A
      refusal therefore never ends a player's turn;
    - `end_turn` or a spent budget ends it, as for anyone.

    Every refusal is kept in the results (ADR 0025).

    Args:
        engine: The engine.
        state: The state to start from.
        controllers: Who answers for each character, by id.
        dice: The dice for every call.
        until: Checked before each step; the run also stops once it holds.
        max_steps: Calls into the engine allowed before giving up.
        message: The player message being handled; every event the run
            records carries it (ADR 0040).

    Returns:
        The final state, every result, and whether the player's turn is
        new or continues.

    Raises:
        NoController: If it is the turn of a character with no controller.
        LoopRanOut: If the run did not finish within `max_steps` calls.
    """
    ran = Ran(state=state)
    # Whether the player has had a command carried out in the current turn.
    acted = False
    for _ in range(max_steps):
        turn = engine.whose_turn(ran.state)
        if turn is None or until(ran.state):
            return ran
        controller = controllers.get(turn.actor)
        if controller is None:
            named = ran.state.get(turn.actor).controller
            raise NoController(
                f"nobody answers for {turn.actor} (controller: {named})"
            )
        is_player = ran.state.get(turn.actor).controller == ControlledBy.PLAYER
        choice = controller.choose(ran.state, turn.actor)
        if choice is WAITING:
            return ran
        if choice is not None:
            result = engine.execute(
                ran.state,
                turn.actor,
                choice.command,
                choice.args,
                dice,
                decided_by=controller.decided_by,
                message=message,
            ).model_copy(update={"decided_by": controller.decided_by})
            if _record(ran, result, engine, turn):
                acted = False
            elif is_player and result.refusal is None:
                acted = True
            if result.refusal is None or is_player:
                continue
        elif is_player and not _ends_on_nothing(engine, turn, acted):
            return ran
        if engine.whose_turn(ran.state) == turn:
            ended = engine.end_turn(ran.state, dice, message=message)
            _record(ran, ended, engine, turn)
            acted = False
    raise LoopRanOut(f"the loop did not finish in {max_steps} steps")


def _record(
    ran: Ran, result: CommandResult, engine: Engine, before: TurnView
) -> bool:
    """Keeps a result and returns whether a new turn began in it.

    A turn begins when one ends, when a mode starts or ends, and for a
    reaction; any such start makes the player's turn at the end of the
    run a new one, since the run returns only on a player's turn. A mode
    change may begin a turn with no `turn.start` event, so the turn's
    mode, round and actor are compared too.

    Args:
        ran: The run so far.
        result: A command's or an ended turn's result.
        engine: The engine, to ask whose turn it is now.
        before: The turn the result was produced in.

    Returns:
        Whether a turn began in the result.
    """
    ran.results.append(result)
    ran.state = result.state
    now = engine.whose_turn(result.state)
    began = any(e.type == TURN_START for e in result.events) or (
        now is None or _key(now) != _key(before)
    )
    if began:
        ran.player_turn = NEW
    return began


def _key(turn: TurnView) -> tuple[str, int, str]:
    return (turn.mode, turn.round, turn.actor)


def _ends_on_nothing(engine: Engine, turn: TurnView, acted: bool) -> bool:
    """Whether a player choosing nothing more ends its turn.

    Only in a `per_message` mode, and only if a command of this very turn
    was carried out: a turn of refusals, or a fresh turn, waits.
    """
    mode = engine.ruleset.modes[turn.mode]
    return mode.player_turn != UNTIL_SPENT and acted
