"""Commands: effect-tree templates whose values bind to parameters.

Design: a value in a command's tree may be a structured binding term, such as
`{param: item, attribute: price}`, instead of a placeholder string, so a
misspelt binding fails at load naming the file (ADR 0027).
"""

import re
from collections.abc import Callable, Mapping
from typing import Any, Literal, Self, cast

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    TypeAdapter,
    ValidationError,
    model_validator,
)

from tabletop_gm.core.entity import EntityType
from tabletop_gm.core.requirements import Requirement, evaluate
from tabletop_gm.core.state import GameState, UnknownEntity
from tabletop_gm.core.turns import Cost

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

TARGET = "target"
"""The parameter a command addresses unless it says otherwise (ADR 0033)."""

_HOLDER_OF = "holder_of"
_PARAM = "param"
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


def _is_binding(value: Mapping[str, object]) -> bool:
    """Whether a mapping in a requirement template is a binding term."""
    return _PARAM in value or set(value) == {_HOLDER_OF}


def _map_values(
    template: object, fill: Callable[[Binding], object]
) -> object:
    """Copies a requirement template, replacing each binding term.

    Design: unlike a tree, a requirement nests mappings of its own, so a
    mapping is a binding only if it has `param` or is `{holder_of: ...}`.
    """
    if isinstance(template, list):
        return [_map_values(v, fill) for v in cast(list[object], template)]
    if not isinstance(template, dict):
        return template
    node = cast(dict[str, object], template)
    if _is_binding(node):
        return fill(parse_binding(node))
    return {key: _map_values(value, fill) for key, value in node.items()}


def params_named(binding: Binding) -> ParamBinding:
    """Returns the parameter part of a binding.

    Args:
        binding: Any binding.

    Returns:
        The `ParamBinding` that names the parameter.
    """
    return binding.holder_of if isinstance(binding, HolderOf) else binding


class Requires(BaseModel):
    """A requirement a command checks before it runs (ADR 0023, 0037).

    Attributes:
        requirement: A requirement whose values may be binding terms,
            e.g. `{knows: {subject: {param: item}, attribute: price}}`.
        refused_as: The refusal reason when it does not hold, e.g.
            "price_unknown".
        story: How the refusal reads in the story, after the attempt,
            e.g. "without knowing its price"; for briefings (ADR 0035
            amendment).
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    # Any: a template, validated as a requirement once its bindings have
    # values, since a module may register the requirement's type.
    requirement: dict[str, Any]
    refused_as: str = Field(pattern=NAME.pattern)
    story: str | None = None

    @model_validator(mode="after")
    def _check(self) -> Self:
        # Parsing every binding at load makes a misspelt one fail here.
        _map_values(self.requirement, lambda binding: binding)
        return self


_REQUIREMENT: TypeAdapter[Requirement] = TypeAdapter(Requirement)
_STAND_IN = "bound.value"
"""Stands for a binding's value when a requirement is checked before play."""


CommandUser = Literal["player", "gm", "any"]
"""Who may use a command: the player's character, GM characters, or both."""
PLAYER_USE: CommandUser = "player"
GM_USE: CommandUser = "gm"
ANY_USE: CommandUser = "any"


class CommandFile(BaseModel):
    """One file in a ruleset's commands/ folder.

    Attributes:
        name: The command's name, e.g. "buy".
        description: Shown to models.
        cost: What it spends in a combat turn (ADR 0024).
        grants_move: Spending it gives a second move (a dash).
        ends_turn: Taking it ends the actor's combat turn.
        params: Parameter types by name; must include `actor`.
        requires: Requirements checked, in order, after the arguments and
            before anything runs; the first unmet one refuses the command.
        addresses: Who an attempt speaks to, for the `addressed` trigger;
            None means the `target` argument, if there is one.
        tree: The effect-tree template, with binding terms as values.
        used_by: Who may use it, written `for:`; catalogues list a command
            only to those it is for (ADR 0035 amendment).
        modes: The modes it is offered in; None for every mode.
        synonyms: Other verbs or verb phrases a player may type for it,
            for the fast path (ADR 0034).
    """

    # Design: `for` is a Python keyword, so the field is `used_by` and the
    # YAML key, its alias, is `for` (ADR 0035 amendment).
    model_config = ConfigDict(
        frozen=True, extra="forbid", populate_by_name=True
    )

    name: str
    description: str
    cost: Cost
    grants_move: bool = False
    ends_turn: bool = False
    params: dict[str, ParamType] = Field(min_length=1)
    requires: tuple[Requires, ...] = ()
    addresses: Binding | None = None
    # Any: a template, parsed into an effect tree once its bindings have
    # values (see effects/commands.py).
    tree: dict[str, Any]
    used_by: CommandUser = Field(default=ANY_USE, alias="for")
    modes: tuple[str, ...] | None = None
    synonyms: tuple[str, ...] = ()

    def offered(self, user: CommandUser, mode: str | None) -> bool:
        """Whether a catalogue lists this command.

        Args:
            user: `player` or `gm`.
            mode: The current mode; None outside any.

        Returns:
            True if it is for this user and offered in this mode.
        """
        for_user = self.used_by in (ANY_USE, user)
        in_mode = self.modes is None or mode in self.modes
        return for_user and in_mode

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


def command_bindings(command: CommandFile) -> list[Binding]:
    """Returns every binding a command uses: tree, requirements, addressee.

    Args:
        command: The command.

    Returns:
        The bindings, in that order.
    """
    found = bindings_in(command.tree)

    def collect(binding: Binding) -> object:
        found.append(binding)
        return binding

    for requires in command.requires:
        _map_values(requires.requirement, collect)
    if command.addresses is not None:
        found.append(command.addresses)
    return found


def addressee(
    command: CommandFile, args: Mapping[str, str], state: GameState
) -> str | None:
    """Returns who a command's attempt addresses (ADR 0033, ADR 0037).

    Args:
        command: The command.
        args: Its checked arguments, including `actor`.
        state: The state before it runs.

    Returns:
        The `addresses` binding's value, else the `target` argument; None
        if there is neither or the binding has no value.
    """
    if command.addresses is None:
        return args.get(TARGET)
    try:
        value = _value(command.addresses, args, state)
    except BindingFailed:
        return None
    return value if isinstance(value, str) else None


class Unmet(BaseModel):
    """A command requirement that did not hold.

    Attributes:
        reason: The requirement's `refused_as`.
        message: Why it failed, for logs and the narrator.
    """

    model_config = ConfigDict(frozen=True)

    reason: str
    message: str


def unmet_requirement(
    command: CommandFile, args: Mapping[str, str], state: GameState
) -> Unmet | None:
    """Checks a command's requirements for its actor, in order.

    Args:
        command: The command.
        args: Its checked arguments, including `actor`.
        state: The state before it runs.

    Returns:
        The first requirement that does not hold, or None.

    Raises:
        BindingFailed: If a binding in a requirement has no value.
        ValueError: If a bound requirement is not a valid requirement, a
            content error; the message names the command.
    """
    for requires in command.requires:
        bound = _map_values(
            requires.requirement,
            lambda binding: _value(binding, args, state),
        )
        try:
            requirement = _REQUIREMENT.validate_python(bound)
        except ValidationError as error:
            raise ValueError(
                f"command '{command.name}' requires {bound!r}, which is no "
                f"requirement: {error}"
            ) from None
        result = evaluate(requirement, state, args[ACTOR])
        if not result.holds:
            assert result.failed is not None  # set whenever it fails
            return Unmet(
                reason=requires.refused_as, message=result.failed.message
            )
    return None


def requires_problems(command: CommandFile) -> list[str]:
    """Reports `requires` entries that are no requirement, before play.

    Design: a binding's value is known only in play, so each binding is
    replaced by a stand-in and only errors about other values count, such
    as a misspelt key (ADR 0027). Run once the ruleset's modules are
    loaded, since a module may register the requirement's type.

    Args:
        command: The command.

    Returns:
        One line per bad requirement.
    """
    found: list[str] = []
    for requires in command.requires:
        stood_in = _map_values(requires.requirement, lambda _: _STAND_IN)
        try:
            _REQUIREMENT.validate_python(stood_in)
        except ValidationError as error:
            errors = [e for e in error.errors() if e["input"] != _STAND_IN]
            if errors:
                found.append(
                    f"'{command.name}' requires {requires.requirement!r}, "
                    f"which is no requirement: {errors[0]['msg']}"
                )
    return found
