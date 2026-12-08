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
from tabletop_gm.agents.prompt import PromptConfig, build_prompt, load_prompt
from tabletop_gm.briefing.renderers import offered_commands
from tabletop_gm.briefing.sources import (
    Sources,
    resolve_fact_handle,
    resolve_handle,
)
from tabletop_gm.core.entity import EntityType
from tabletop_gm.effects.base import Refusal
from tabletop_gm.ruleset.commands import ACTOR, CommandFile
from tabletop_gm.ruleset.translate import UnknownLabel

INTERPRETER = "interpreter"
"""The role's name in `roles.yaml`."""

Route = Literal["action", "question", "meta", "clarify"]
"""Which workflow handles a message (ADR 0034)."""
ACTION: Route = "action"
QUESTION: Route = "question"
META: Route = "meta"
CLARIFY: Route = "clarify"

FACT = "fact"
"""A parameter that names a fact, by fact handle."""
LOCATION = "location"
TEXT = "text"
ANY_ENTITY = "entity"
"""Parameter types that are not one entity type."""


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


def _arg(
    sources: Sources, name: str, param_type: str, value: str
) -> str | Refusal:
    """Resolves one argument, or says why it cannot be."""
    if name == FACT:
        return resolve_fact_handle(sources.view, value)
    if param_type == TEXT:
        return value
    if param_type == LOCATION:
        found = sources.view.places().get(value)
        if found is None:
            return Refusal(
                reason="unknown_place", message=f"no place called '{value}'"
            )
        return found
    entity = resolve_handle(sources.view, value)
    if isinstance(entity, Refusal) or param_type == ANY_ENTITY:
        return entity
    if sources.state.get(entity).type != EntityType(param_type):
        return Refusal(
            reason="wrong_type", message=f"'{value}' is not a {param_type}"
        )
    return entity


def _step_problem(
    sources: Sources, step: StepForm, offered: dict[str, CommandFile]
) -> str | None:
    if (step.command is None) == (step.unmatched is None):
        return "each step needs either a command or the unmatched words"
    if step.command is None:
        return None
    command = offered.get(step.command)
    if command is None:
        return f"'{step.command}' is not in your catalogue"
    wanted = {p for p in command.params if p != ACTOR}
    if set(step.args) != wanted:
        return (
            f"'{step.command}' takes {sorted(wanted)}, not {sorted(step.args)}"
        )
    for name, value in step.args.items():
        found = _arg(sources, name, command.params[name], value)
        if isinstance(found, Refusal):
            return f"{step.command} {name}: {found.message}"
    for label_set, label in step.labels.items():
        if label_set not in sources.labels:
            return f"'{label_set}' is not a label set you may choose"
        try:
            names = [o.name for o in sources.translator.options(label_set)]
        except UnknownLabel:
            return f"'{label_set}' is not a label set you may choose"
        if label not in names:
            return f"'{label}' is not one of {label_set}: {names}"
    return None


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
        params = commands[step.command].command.params
        args = {
            name: str(_arg(sources, name, params[name], value))
            for name, value in step.args.items()
        }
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
