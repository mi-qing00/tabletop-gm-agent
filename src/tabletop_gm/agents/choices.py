"""Checking a role's chosen command against its briefing (ADR 0035).

Design: roles name commands from their catalogue and things by handle;
these checks say what is wrong, for the one retry, and resolve a valid
choice to the author ids the engine takes. The interpreter and roleplay
check the same way.
"""

from collections.abc import Mapping

from tabletop_gm.briefing.sources import (
    Sources,
    resolve_fact_handle,
    resolve_handle,
)
from tabletop_gm.core.entity import EntityType
from tabletop_gm.effects.base import Refusal
from tabletop_gm.ruleset.commands import ACTOR, CommandFile
from tabletop_gm.ruleset.translate import UnknownLabel

FACT = "fact"
"""A parameter that names a fact, by fact handle."""
LOCATION = "location"
TEXT = "text"
ANY_ENTITY = "entity"
"""Parameter types that are not one entity type."""


def resolve_arg(
    sources: Sources, name: str, param_type: str, value: str
) -> str | Refusal:
    """Resolves one argument, or says why it cannot be.

    Args:
        sources: The briefing's sources.
        name: The parameter.
        param_type: Its type.
        value: What the role gave: a handle, a fact handle, a place's name
            or words.

    Returns:
        The author id or words, or a refusal saying what is wrong.
    """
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


def _label_problem(sources: Sources, label_set: str, label: str) -> str | None:
    if label_set not in sources.labels:
        return f"'{label_set}' is not a label set you may choose"
    try:
        names = [o.name for o in sources.translator.options(label_set)]
    except UnknownLabel:
        return f"'{label_set}' is not a label set you may choose"
    if label not in names:
        return f"'{label}' is not one of {label_set}: {names}"
    return None


def choice_problem(
    sources: Sources,
    offered: Mapping[str, CommandFile],
    command: str,
    args: Mapping[str, str],
    labels: Mapping[str, str] | None = None,
) -> str | None:
    """Checks one chosen command against the briefing.

    Args:
        sources: The briefing's sources.
        offered: The commands its catalogue listed, by name.
        command: The command chosen.
        args: Its arguments, besides the actor.
        labels: Label choices, by label set.

    Returns:
        What is wrong, for the retry; None if it is usable.
    """
    chosen = offered.get(command)
    if chosen is None:
        return f"'{command}' is not in your catalogue"
    wanted = {p for p in chosen.params if p != ACTOR}
    if set(args) != wanted:
        return f"'{command}' takes {sorted(wanted)}, not {sorted(args)}"
    for name, value in args.items():
        found = resolve_arg(sources, name, chosen.params[name], value)
        if isinstance(found, Refusal):
            return f"{command} {name}: {found.message}"
    for label_set, label in (labels or {}).items():
        problem = _label_problem(sources, label_set, label)
        if problem is not None:
            return problem
    return None


def resolve_args(
    sources: Sources, command: CommandFile, args: Mapping[str, str]
) -> dict[str, str]:
    """Resolves checked arguments to what the engine takes.

    Args:
        sources: The briefing's sources.
        command: The command.
        args: Arguments that passed `choice_problem`.

    Returns:
        Each argument as an author id or words.
    """
    return {
        name: str(resolve_arg(sources, name, command.params[name], value))
        for name, value in args.items()
    }
