"""The interpreter: what the player means, and which route handles it.

Design (ADR 0034, ADR 0035 amendment): the interpreter reads a structured
briefing and fills a form. For an action it lists steps, each a command
from its catalogue with arguments as handles, or the player's words when
no command fits. Its reply is checked against the briefing: an unknown
command, handle or label gets one retry with the error, and a second
failure is an `AgentFailed`. It never sees an author id or a number.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from tabletop_gm.agents.call import Caller, call_role
from tabletop_gm.agents.choices import choice_problem, resolve_args
from tabletop_gm.agents.prompt import PromptConfig, build_prompt, load_prompt
from tabletop_gm.briefing.renderers import offered_commands
from tabletop_gm.briefing.sources import Sources
from tabletop_gm.ruleset.commands import CommandFile

INTERPRETER = "interpreter"
"""The role's name in `roles.yaml`."""

Route = Literal["action", "question", "meta", "clarify"]
"""Which workflow handles a message (ADR 0034)."""
ACTION: Route = "action"
QUESTION: Route = "question"
META: Route = "meta"
CLARIFY: Route = "clarify"


class StepForm(BaseModel):
    """One step of an action, as the interpreter fills it.

    Attributes:
        command: A command from the catalogue; None when none fits.
        args: Each parameter but the actor: a handle, an exit's
            direction, a fact handle or a few words.
        labels: Label set to the label chosen, from the sets offered.
        unmatched: The player's words for this step, when no command fits.
        words: For a step that speaks, such as `talk`: what the
            character says, in the player's words.
    """

    model_config = ConfigDict(extra="forbid")

    command: str | None = None
    args: dict[str, str] = Field(default_factory=dict[str, str])
    labels: dict[str, str] = Field(default_factory=dict[str, str])
    unmatched: str | None = None
    words: str | None = None


class Interpretation(BaseModel):
    """The interpreter's form (ADR 0034).

    Attributes:
        route: `action`, `question`, `meta` or `clarify`.
        steps: For `action`: the steps, in the order the player gave them.
        question: For `clarify`: the one question back to the player.
        setting: For `meta`: the setting the player asked about, if any.
        value: For `meta`: the value asked for, if any.
    """

    model_config = ConfigDict(extra="forbid")

    route: Route
    steps: list[StepForm] = Field(default_factory=list[StepForm])
    question: str | None = None
    setting: str | None = None
    value: str | None = None


@dataclass(frozen=True)
class ResolvedStep:
    """A step with its handles resolved, ready for the engine.

    Attributes:
        command: The command; None for an unmatched step.
        args: Its arguments besides the actor, as author ids or words.
        labels: The label choices.
        unmatched: The player's words, for an unmatched step.
        handles: The arguments as the interpreter gave them, for the
            transcript and the narrator.
        words: What the character says, for a step that speaks.
    """

    command: str | None
    args: dict[str, str] = field(default_factory=dict[str, str])
    labels: dict[str, str] = field(default_factory=dict[str, str])
    unmatched: str | None = None
    handles: dict[str, str] = field(default_factory=dict[str, str])
    words: str | None = None


@dataclass(frozen=True)
class Interpreted:
    """A checked interpretation.

    Attributes:
        route: The route.
        steps: For `action`, the resolved steps.
        question: For `clarify`, the question.
        setting: For `meta`, the setting.
        value: For `meta`, the value.
    """

    route: Route
    steps: tuple[ResolvedStep, ...] = ()
    question: str | None = None
    setting: str | None = None
    value: str | None = None


def _step_problem(
    sources: Sources, step: StepForm, offered: dict[str, CommandFile]
) -> str | None:
    if (step.command is None) == (step.unmatched is None):
        return "each step needs either a command or the unmatched words"
    if step.command is None:
        return None
    return choice_problem(
        sources, offered, step.command, step.args, step.labels
    )


def check_interpretation(form: Interpretation, sources: Sources) -> str | None:
    """Checks a reply against the briefing it answered.

    Args:
        form: The parsed reply.
        sources: The briefing's sources.

    Returns:
        What is wrong, for the retry; None if it is usable.
    """
    if form.route == CLARIFY:
        if not form.question or form.steps:
            return "a clarify reply has one question and no steps"
        return None
    if form.route != ACTION:
        return None if not form.steps else f"a {form.route} has no steps"
    if not form.steps:
        return "an action needs at least one step"
    offered = {c.name: c for c in offered_commands(sources)}
    for number, step in enumerate(form.steps, start=1):
        problem = _step_problem(sources, step, offered)
        if problem is not None:
            return f"step {number}: {problem}"
    return None


def resolve_steps(
    steps: Sequence[StepForm], sources: Sources
) -> tuple[ResolvedStep, ...]:
    """Turns checked steps into engine arguments.

    Args:
        steps: Steps that passed `check_interpretation`.
        sources: The briefing's sources.

    Returns:
        The resolved steps, in order.
    """
    commands = sources.ruleset.commands
    resolved: list[ResolvedStep] = []
    for step in steps:
        if step.command is None:
            resolved.append(
                ResolvedStep(command=None, unmatched=step.unmatched)
            )
            continue
        args = resolve_args(sources, commands[step.command].command, step.args)
        resolved.append(
            ResolvedStep(
                command=step.command,
                args=args,
                labels=dict(step.labels),
                handles=dict(step.args),
                words=step.words,
            )
        )
    return tuple(resolved)


def interpret(
    caller: Caller,
    sources: Sources,
    message_id: str | None = None,
    config: PromptConfig | None = None,
) -> Interpreted:
    """Asks the interpreter what the player means.

    Args:
        caller: The session's role caller.
        sources: The interpreter's briefing sources, with the player's
            words.
        message_id: The message it serves.
        config: The prompt; the version in `roles.yaml` if None.

    Returns:
        The checked interpretation, with steps resolved.

    Raises:
        AgentFailed: If both attempts were unusable.
    """
    version = caller.roles.role(INTERPRETER).version
    config = config or load_prompt(INTERPRETER, version)
    prompt = build_prompt(config, sources)
    checked = sources_with_labels(sources, config)
    form = call_role(
        caller,
        INTERPRETER,
        Interpretation,
        prompt.messages,
        message_id,
        check=lambda f: check_interpretation(f, checked),
        over_budget=prompt.over_budget,
    )
    steps = resolve_steps(form.steps, checked) if form.route == ACTION else ()
    return Interpreted(
        route=form.route,
        steps=steps,
        question=form.question,
        setting=form.setting,
        value=form.value,
    )


def sources_with_labels(sources: Sources, config: PromptConfig) -> Sources:
    """The sources as the briefing saw them: with the role's label sets.

    Args:
        sources: The sources.
        config: The role's prompt.

    Returns:
        A copy with `labels` set from the config.
    """
    return replace(sources, labels=tuple(config.labels))
