"""The turn loop: runs turns until the player must act again (ADR 0032).

Design: the loop asks whose turn it is, asks that character's controller,
and has the engine run the choice; the engine never calls a controller.
"""

from collections.abc import Callable, Mapping
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from typing import Literal

from tabletop_gm.core.dice import Dice
from tabletop_gm.core.entity import Controller as ControlledBy
from tabletop_gm.core.state import GameState
from tabletop_gm.engine import CommandResult, Engine, TurnView
from tabletop_gm.observe.observer import NullObserver, Observer, OpenRun
from tabletop_gm.observe.protocol import CommandResultFrame
from tabletop_gm.pipeline.controllers import WAITING, Controller
from tabletop_gm.pipeline.frames import (
    GridWatch,
    command_result_frame,
    location_frame,
)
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
END_TURN = "end_turn"
"""The run name of an `end_turn` call (ADR 0040, hook 5)."""
NO_MESSAGE = "none"
"""Stands for the message id in run keys when there is no message."""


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


@dataclass(frozen=True)
class Attempt:
    """One command a controller chose, and what the engine made of it.

    Attributes:
        actor: Who chose it.
        command: The command's name.
        args: Its arguments besides the actor.
        result: The engine's result; refused or not.
    """

    actor: str
    command: str
    args: Mapping[str, str]
    result: CommandResult


def run(
    engine: Engine,
    state: GameState,
    controllers: Mapping[str, Controller],
    dice: Dice,
    until: Callable[[GameState], bool] = _never,
    max_steps: int = MAX_STEPS,
    *,
    message: str | None = None,
    observer: Observer | None = None,
    grids: GridWatch | None = None,
    on_attempt: Callable[[Attempt], None] | None = None,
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
        observer: Gets a `tool` run and a `command_result` frame for every
            engine call (hook 5); `NullObserver` if None.
        grids: The player's grid as last sent; a `location` frame follows
            any call that changes it. None sends none.
        on_attempt: Told of every chosen command and its result, in
            order, before the next controller is asked.

    Returns:
        The final state, every result, and whether the player's turn is
        new or continues.

    Raises:
        NoController: If it is the turn of a character with no controller.
        LoopRanOut: If the run did not finish within `max_steps` calls.
    """
    ran = Ran(state=state)
    calls = _Calls(engine, dice, message, observer or NullObserver(), grids)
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
            result = calls.execute(
                ran.state,
                turn.actor,
                choice.command,
                choice.args,
                controller.decided_by,
            )
            if on_attempt is not None:
                on_attempt(
                    Attempt(turn.actor, choice.command, choice.args, result)
                )
            if _record(ran, result, engine, turn):
                acted = False
            elif is_player and result.refusal is None:
                acted = True
            if result.refusal is None or is_player:
                continue
        elif is_player and not _ends_on_nothing(engine, turn, acted):
            return ran
        if engine.whose_turn(ran.state) == turn:
            _record(ran, calls.end_turn(ran.state), engine, turn)
            acted = False
    raise LoopRanOut(f"the loop did not finish in {max_steps} steps")


@dataclass
class _Calls:
    """Calls into the engine, each inside a `tool` run (ADR 0040, hook 5).

    Attributes:
        engine: The engine.
        dice: The dice.
        message: The message being handled, if any.
        observer: Where runs and frames go.
        grids: The player's grid as last sent, if watched.
        count: Engine calls made so far; numbers the run keys from 1.
    """

    engine: Engine
    dice: Dice
    message: str | None
    observer: Observer
    grids: GridWatch | None
    count: int = 0

    def execute(
        self,
        state: GameState,
        actor: str,
        command: str,
        args: Mapping[str, str],
        decided_by: str | None,
    ) -> CommandResult:
        """Runs one command inside its run.

        Args:
            state: The state before.
            actor: Who acts.
            command: The command's name.
            args: Its arguments besides the actor.
            decided_by: The behaviour that chose it, if one did.

        Returns:
            The engine's result, naming who decided.
        """
        with self._run(command) as opened:
            result = self.engine.execute(
                state,
                actor,
                command,
                args,
                self.dice,
                decided_by=decided_by,
                message=self.message,
            ).model_copy(update={"decided_by": decided_by})
            frame = command_result_frame(
                "execute", result, actor=actor, command=command, args=args
            )
            self._report(opened, frame, result)
        self._send_grid(result)
        return result

    def end_turn(self, state: GameState) -> CommandResult:
        """Ends the current turn inside its run.

        Args:
            state: The state before.

        Returns:
            The engine's result.
        """
        with self._run(END_TURN) as opened:
            result = self.engine.end_turn(
                state, self.dice, message=self.message
            )
            frame = command_result_frame(END_TURN, result)
            self._report(opened, frame, result)
        self._send_grid(result)
        return result

    def _run(self, name: str) -> AbstractContextManager[OpenRun]:
        self.count += 1
        key = f"{self.message or NO_MESSAGE}/call{self.count}"
        return self.observer.run("tool", name, key)

    def _report(
        self, opened: OpenRun, frame: CommandResultFrame, result: CommandResult
    ) -> None:
        seq = self.observer.emit(frame)
        refusal = result.refusal
        opened.set(
            data={
                "command_result_seq": seq,
                "refusal_reason": refusal.reason if refusal else None,
            }
        )

    def _send_grid(self, result: CommandResult) -> None:
        if self.grids is None:
            return
        grid = self.grids.changed(result.state)
        if grid is not None:
            self.observer.emit(location_frame(grid))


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
