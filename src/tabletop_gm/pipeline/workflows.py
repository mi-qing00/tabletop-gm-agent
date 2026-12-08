"""The `action` and `meta` workflows (ADR 0034).

Design: an action's steps run in code, one by one, through the turn loop
(ADR 0032), and stop at the first refusal or interruption; the steps not
run go back to the player. No model is asked again within a message, so
there is no agent loop.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from tabletop_gm.agents.interpreter import ACTION, META, ResolvedStep
from tabletop_gm.agents.styles import load_styles
from tabletop_gm.behaviours import CommandChoice
from tabletop_gm.core.state import GameState
from tabletop_gm.observe.protocol import Stopped, StopReason
from tabletop_gm.pipeline.controllers import Controller
from tabletop_gm.pipeline.loop import Attempt, Ran, run
from tabletop_gm.pipeline.routes import (
    NOT_SUPPORTED_YET,
    MessageContext,
    MessageResult,
    route,
    say_aside,
)
from tabletop_gm.pipeline.stub_agent import gm_controllers
from tabletop_gm.pipeline.transcript import Step

STOPPED_SHORT = "stopped_short"
"""A move event's flag: the mover ran out of movement first."""
MOVER = "mover"
"""The moving entity in a move event."""
STYLE = "style"
"""The one setting `meta` changes in M3: the narration style."""


def _mode(state: GameState) -> str | None:
    turns = state.turn_order
    return turns.mode if turns is not None else None


def _stopped_short(attempt: Attempt) -> bool:
    return any(
        e.data.get(STOPPED_SHORT) is True and e.data.get(MOVER) == attempt.actor
        for e in attempt.result.events
    )


@dataclass
class StepRunner:
    """The player's controller for one message: its steps, in order.

    It gives the next step each time the player is asked, and stops at
    the first refusal, a move that stopped short, a change of mode, or a
    step no command covers (ADR 0034).

    Attributes:
        player: The player character.
        pending: Steps not yet given.
        mode: The mode the message started in.
        given: Each step given, with its attempt once the engine answers.
        stopped: Why the steps stopped early, if they did.
        unmatched: The unmatched step that stopped them, if one did.
    """

    player: str
    pending: list[ResolvedStep]
    mode: str | None
    given: list[tuple[ResolvedStep, Attempt | None]] = field(
        default_factory=list[tuple[ResolvedStep, Attempt | None]]
    )
    stopped: StopReason | None = None
    unmatched: ResolvedStep | None = None
    decided_by: str | None = None

    def choose(self, state: GameState, actor: str) -> CommandChoice | None:
        """Gives the next step, unless the steps have stopped.

        Args:
            state: The state now.
            actor: The player character.

        Returns:
            The next step's command, or None when there is nothing more.
        """
        del actor
        if self.stopped is not None or not self.pending:
            return None
        if _mode(state) != self.mode:
            self.stopped = "mode_changed"
            return None
        step = self.pending.pop(0)
        if step.command is None:
            self.unmatched = step
            self.stopped = "unmatched"
            return None
        self.given.append((step, None))
        return CommandChoice(command=step.command, args=step.args)

    def saw(self, attempt: Attempt) -> None:
        """Takes the engine's answer to the player's last step.

        Args:
            attempt: Any attempt in the run; only the player's count.
        """
        if attempt.actor != self.player or not self.given:
            return
        step, seen = self.given[-1]
        if seen is not None:
            return
        self.given[-1] = (step, attempt)
        if attempt.result.refusal is not None:
            self.stopped = "refused"
        elif self.pending and _stopped_short(attempt):
            self.stopped = "stopped_short"
        elif self.pending and _mode(attempt.result.state) != self.mode:
            self.stopped = "mode_changed"


def _step(step: ResolvedStep, refusal: str | None = None) -> Step:
    return Step(
        command=step.command,
        args=dict(step.args),
        refusal=refusal,
        unmatched=step.unmatched,
        words=step.words,
    )


def step_json(step: ResolvedStep) -> dict[str, Any]:
    """A step as frames carry it.

    Args:
        step: The step.

    Returns:
        Its command, arguments and unmatched words.
    """
    return _step(step).model_dump(mode="json", exclude_none=True)


@dataclass
class ActionRun:
    """What the action workflow ran, for the roles that follow it.

    Attributes:
        before: The state before the message.
        ran: The loop's run.
        attempts: Every chosen command and its result, in order.
        runner: The player's steps.
    """

    before: GameState
    ran: Ran
    attempts: list[Attempt]
    runner: StepRunner


def controllers_for(
    ctx: MessageContext, runner: StepRunner
) -> Mapping[str, Controller]:
    """Who answers for whom during this message.

    Args:
        ctx: The message.
        runner: The player's steps.

    Returns:
        GM characters' controllers and the player's.
    """
    session = ctx.session
    gm = gm_controllers(session.state, session.engine.ruleset)
    return {**gm, session.player: runner}


def run_steps(ctx: MessageContext) -> ActionRun:
    """Runs the steps and everyone's turns after them, until the player.

    Args:
        ctx: The message.

    Returns:
        What ran.
    """
    session = ctx.session
    before = session.state
    runner = StepRunner(
        session.player, list(ctx.interpreted.steps), _mode(before)
    )
    attempts: list[Attempt] = []

    def saw(attempt: Attempt) -> None:
        attempts.append(attempt)
        runner.saw(attempt)

    ran = run(
        session.engine,
        before,
        controllers_for(ctx, runner),
        session.dice,
        message=ctx.message_id,
        observer=session.observer,
        grids=session.grids,
        on_attempt=saw,
    )
    session.record(ran.results)
    return ActionRun(before, ran, attempts, runner)


def action_result(done: ActionRun) -> MessageResult:
    """The message result of an action's steps.

    Args:
        done: What ran.

    Returns:
        The steps run (refused ones with their reason), the steps left,
        and why they stopped.
    """
    runner = done.runner
    steps = [
        _step(
            step,
            attempt.result.refusal.reason
            if attempt and attempt.result.refusal
            else None,
        )
        for step, attempt in runner.given
    ]
    if runner.unmatched is not None:
        steps.append(_step(runner.unmatched, NOT_SUPPORTED_YET))
    left = [_step(s) for s in runner.pending]
    stopped = None
    if runner.stopped is not None:
        stopped = Stopped(
            reason=runner.stopped,
            steps_left=[
                s.model_dump(mode="json", exclude_none=True) for s in left
            ],
        )
    return MessageResult(
        player_turn=done.ran.player_turn,
        stopped=stopped,
        steps=steps,
        steps_left=left,
    )


@route(ACTION)
def run_action(ctx: MessageContext) -> MessageResult:
    """Runs the steps, then the turns they lead to (ADR 0034).

    Args:
        ctx: The message.

    Returns:
        What ran and what did not.
    """
    return action_result(run_steps(ctx))


@route(META)
def change_setting(ctx: MessageContext) -> MessageResult:
    """Changes a setting or says what can be set; no story.

    Args:
        ctx: The message.

    Returns:
        One aside.
    """
    styles = load_styles()
    asked = ctx.interpreted
    names = ", ".join(styles.names)
    if asked.setting == STYLE and asked.value in styles.styles:
        ctx.session.style = asked.value
        text = f"Narration style is now {asked.value}."
    elif asked.setting == STYLE:
        text = f"Narration styles: {names}. Now: {ctx.session.style}."
    else:
        text = f"You can set the narration style ({names})."
    return MessageResult(asides=[say_aside(ctx, text, "meta")])
