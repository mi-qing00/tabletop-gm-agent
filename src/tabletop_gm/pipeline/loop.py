"""The turn loop in miniature, for tests until M4 (ADR 0032).

Design: the loop asks whose turn it is, asks that character's controller,
and has the engine run the choice; the engine never calls a controller.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

from tabletop_gm.core.dice import Dice
from tabletop_gm.core.entity import Controller as ControlledBy
from tabletop_gm.core.state import GameState
from tabletop_gm.engine import CommandResult, Engine
from tabletop_gm.pipeline.controllers import Controller

MAX_STEPS = 200
"""Calls into the engine one run may make before it gives up."""


class NoController(LookupError):
    """It is the turn of a character nobody answers for."""


class LoopRanOut(RuntimeError):
    """The predicate did not hold within `MAX_STEPS` calls."""


@dataclass
class Ran:
    """What a run did.

    Attributes:
        state: The state at the end.
        results: One result per command and per ended turn, in order.
    """

    state: GameState
    results: list[CommandResult] = field(default_factory=list[CommandResult])


def run(
    engine: Engine,
    state: GameState,
    controllers: Mapping[str, Controller],
    dice: Dice,
    until: Callable[[GameState], bool],
    max_steps: int = MAX_STEPS,
) -> Ran:
    """Drives turns until a predicate holds or nobody can act.

    A turn ends when its controller chooses nothing or when the engine
    ends it (`end_turn`, or the budget spent). A refused choice ends a GM
    character's turn, so a controller that keeps choosing refused commands
    cannot loop; a player's turn stays open, since a refusal spends
    nothing (ADR 0032). Every refusal is kept in the results (ADR 0025).

    Args:
        engine: The engine.
        state: The state to start from.
        controllers: Who answers for each character, by id.
        dice: The dice for every call.
        until: Checked before each step; the run stops once it holds.
        max_steps: Calls into the engine allowed before giving up.

    Returns:
        The final state and every result.

    Raises:
        NoController: If it is the turn of a character with no controller.
        LoopRanOut: If `until` did not hold within `max_steps` calls.
    """
    ran = Ran(state=state)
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
        choice = controller.choose(ran.state, turn.actor)
        if choice is not None:
            result = engine.execute(
                ran.state,
                turn.actor,
                choice.command,
                choice.args,
                dice,
                decided_by=controller.decided_by,
            ).model_copy(update={"decided_by": controller.decided_by})
            ran.results.append(result)
            ran.state = result.state
            is_player = (
                ran.state.get(turn.actor).controller == ControlledBy.PLAYER
            )
            if result.refusal is None or is_player:
                continue
        if engine.whose_turn(ran.state) == turn:
            ended = engine.end_turn(ran.state, dice)
            ran.results.append(ended)
            ran.state = ended.state
    raise LoopRanOut(f"the loop did not finish in {max_steps} steps")
