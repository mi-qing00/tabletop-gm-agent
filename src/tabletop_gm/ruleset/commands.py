"""Commands: effect-tree templates whose values bind to parameters.

Design: a value in a command's tree may be a structured binding term, such as
`{param: item, attribute: price}`, instead of a placeholder string, so a
misspelt binding fails at load naming the file (ADR 0027).
"""

import re
from collections.abc import Callable, Mapping
from typing import Any, Literal, Self, cast

from pydantic import BaseModel, ConfigDict, Field, model_validator

from tabletop_gm.core.combat import Cost
from tabletop_gm.core.entity import EntityType
from tabletop_gm.core.state import GameState, UnknownEntity

ACTOR = "actor"
"""The parameter every command has: who acts. The engine supplies it."""
TEXT = "text"
"""A parameter type for a free word, such as a direction."""
ENTITY = "entity"
"""A parameter type for an entity of any type."""

ParamType = Literal[
    "character", "item", "location", "feature", "entity", "text"
]
"""What an argument must be: an entity of a type, any entity, or text."""

_HOLDER_OF = "holder_of"
_PARAMS = "params"
NAME = re.compile(r"^[a-z][a-z0-9_]*$")
"""What an attribute or relation name in a binding must look like."""


class ParamBinding(BaseModel):
    """`{param: p}`, `{param: p, attribute: a}` or `{param: p, relation: r}`.

    Attributes:
        param: The parameter whose value (an entity id or text) is used.
        attribute: If given, that entity's attribute is used instead.
        relation: If given, that entity's relation is used instead.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    param: str
    attribute: str | None = None
    relation: str | None = None

    @model_validator(mode="after")
    def _one_lookup(self) -> Self:
        if self.attribute is not None and self.relation is not None:
            raise ValueError(
                "a binding reads an attribute or a relation, not both"
            )
        return self


class HolderOf(BaseModel):
    """`{holder_of: <binding>}`: the character holding an item (ADR 0022).

    Attributes:
        holder_of: A binding that gives the item's id.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    holder_of: ParamBinding


Binding = ParamBinding | HolderOf
"""Any binding term."""


class BindingFailed(ValueError):
    """An argument is wrong, or a binding has no value in this state.

    Attributes:
        reason: A refusal reason, e.g. "wrong_type".
    """

    def __init__(self, reason: str, message: str) -> None:
        """Creates the error.

        Args:
            reason: A refusal reason.
            message: A sentence for logs and the narrator.
        """
        super().__init__(message)
        self.reason = reason


def parse_binding(value: Mapping[str, object]) -> Binding:
    """Parses a binding term strictly.

    Args:
        value: A mapping found among a node's parameters.

    Returns:
        The binding.

    Raises:
        ValidationError: If it is not a well-formed binding, e.g. a
            misspelt key such as `parm` (ADR 0027).
    """
    if set(value) == {_HOLDER_OF}:
        return HolderOf.model_validate(value)
    return ParamBinding.model_validate(value)


def _map_bindings(
    template: object, fill: Callable[[Binding], object]
) -> object:
    """Copies a tree template, replacing each binding with `fill(binding)`.

    Design: effect and procedure parameters are plain values, so any
    mapping among a node's `params` must be a binding term.
    """
    if isinstance(template, list):
        return [_map_bindings(v, fill) for v in cast(list[object], template)]
    if not isinstance(template, dict):
        return template
    node = cast(dict[str, object], template)
    copied: dict[str, object] = {}
    for key, value in node.items():
        if key == _PARAMS and isinstance(value, dict):
            copied[key] = {
                name: fill(parse_binding(cast(dict[str, object], v)))
                if isinstance(v, dict)
                else v
                for name, v in cast(dict[str, object], value).items()
            }
        else:
            copied[key] = _map_bindings(value, fill)
    return copied


def bindings_in(template: object) -> list[Binding]:
    """Returns every binding term in a tree template, in order.

    Args:
        template: Plain data from YAML.

    Returns:
        The bindings, parsed.

    Raises:
        ValidationError: If a value looks like a binding but is malformed.
    """
    found: list[Binding] = []

    def collect(binding: Binding) -> object:
        found.append(binding)
        return binding

    _map_bindings(template, collect)
    return found


def params_named(binding: Binding) -> ParamBinding:
    """Returns the parameter part of a binding.

    Args:
        binding: Any binding.

    Returns:
        The `ParamBinding` that names the parameter.
    """
    return binding.holder_of if isinstance(binding, HolderOf) else binding


class CommandFile(BaseModel):
    """One file in a ruleset's commands/ folder.

    Attributes:
        name: The command's name, e.g. "buy".
        description: Shown to models.
        cost: What it spends in a combat turn (ADR 0024).
        grants_move: Spending it gives a second move (a dash).
        ends_turn: Taking it ends the actor's combat turn.
        params: Parameter types by name; must include `actor`.
        tree: The effect-tree template, with binding terms as values.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str
    description: str
    cost: Cost
    grants_move: bool = False
    ends_turn: bool = False
    params: dict[str, ParamType] = Field(min_length=1)
    # Any: a template, parsed into an effect tree once its bindings have
    # values (see effects/commands.py).
    tree: dict[str, Any]

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.params.get(ACTOR) != EntityType.CHARACTER:
            raise ValueError("a command needs `actor: character`")
        # Parsing every binding at load makes a misspelt one fail here.
        bindings_in(self.tree)
        return self


def check_args(
    command: CommandFile, args: Mapping[str, str], state: GameState
) -> None:
    """Checks arguments against a command's parameters, before anything runs.

    Args:
        command: The command.
        args: Its arguments, including `actor`.
        state: The state they refer to.

    Raises:
        BindingFailed: `missing_argument`, `unknown_argument`,
            `unknown_entity` or `wrong_type`.
    """
    for name in command.params:
        if name not in args:
            raise BindingFailed(
                "missing_argument", f"{command.name} needs '{name}'"
            )
    for name, value in args.items():
        expected = command.params.get(name)
        if expected is None:
            raise BindingFailed(
                "unknown_argument", f"{command.name} takes no '{name}'"
            )
        if expected == TEXT:
            continue
        try:
            entity = state.get(value)
        except UnknownEntity:
            raise BindingFailed(
                "unknown_entity", f"there is no {value}"
            ) from None
        if expected != ENTITY and entity.type != expected:
            raise BindingFailed(
                "wrong_type",
                f"'{name}' must be a {expected}, but {entity.name} is a "
                f"{entity.type}",
            )


def _value(
    binding: Binding, args: Mapping[str, str], state: GameState
) -> object:
    if isinstance(binding, HolderOf):
        item = _value(binding.holder_of, args, state)
        holder = state.holder_of(str(item))
        if holder is None:
            raise BindingFailed("not_held", f"nobody is holding {item}")
        return holder
    value = args[binding.param]
    if binding.attribute is not None:
        entity = state.get(value)
        if binding.attribute not in entity.attributes:
            raise BindingFailed(
                "unbound", f"{entity.name} has no {binding.attribute}"
            )
        return entity.attributes[binding.attribute]
    if binding.relation is not None:
        return state.get(value).relations.get(binding.relation)
    return value


def bind(
    command: CommandFile, args: Mapping[str, str], state: GameState
) -> dict[str, Any]:
    """Replaces every binding in a command's tree with its value.

    Args:
        command: The command.
        args: Its arguments, including `actor`; checked first.
        state: The state bindings read.

    Returns:
        The tree as plain data, ready to parse.

    Raises:
        BindingFailed: If an argument is wrong or a binding has no value.
    """
    check_args(command, args, state)
    bound = _map_bindings(
        command.tree, lambda binding: _value(binding, args, state)
    )
    return cast(dict[str, Any], bound)
