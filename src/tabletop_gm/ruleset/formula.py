"""Formulas as structured terms, evaluated with their working.

Design: a formula is a list of typed terms, not an expression string, so a
misspelt term fails at load and every total shows its parts (ADR 0001).
In YAML each term is a one-key mapping, for example
`{ability_mod: {of: target, ability: {input: opposed_by}}}`.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Annotated, Literal, cast

from pydantic import BaseModel, ConfigDict, Discriminator, Field, Tag

from tabletop_gm.core.entity import Entity
from tabletop_gm.core.resolution import Total, WorkingLine
from tabletop_gm.ruleset.stats import (
    ability_mod,
    proficiency_bonus,
    skill_bonus,
)

if TYPE_CHECKING:
    # Only for annotations: content imports this module for its models.
    from tabletop_gm.ruleset.content import Ruleset
    from tabletop_gm.ruleset.translate import Translator

Side = Literal["actor", "target"]
"""Whose numbers a term reads."""


class FormulaError(ValueError):
    """A formula could not be evaluated with the bindings given."""


class _Body(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class InputRef(_Body):
    """A value passed to the formula by its caller, e.g. a circumstance.

    Attributes:
        input: The input's name.
    """

    input: str


class AttributeRef(_Body):
    """An attribute of the actor or the target.

    Attributes:
        of: Whose attribute.
        attribute: Its name.
    """

    of: Side
    attribute: str


Name = str | InputRef
"""A fixed name, or one taken from an input."""


class AbilityModBody(_Body):
    """The body of `ability_mod`."""

    of: Side
    ability: Name


class SkillBonusBody(_Body):
    """The body of `skill_bonus`."""

    of: Side
    skill: Name


class ProficiencyBody(_Body):
    """The body of `proficiency`."""

    of: Side


class TableBody(_Body):
    """The body of `table`: a label set looked up by a bound value.

    Attributes:
        set: A choice label set, e.g. "attitude".
        key: Where the label comes from.
    """

    set: str
    key: InputRef | AttributeRef


class Const(_Body):
    """A fixed number."""

    const: int


class AbilityMod(_Body):
    """An ability modifier of the actor or the target."""

    ability_mod: AbilityModBody


class SkillBonus(_Body):
    """A skill bonus of the actor or the target."""

    skill_bonus: SkillBonusBody


class Proficiency(_Body):
    """The proficiency bonus of the actor or the target."""

    proficiency: ProficiencyBody


class Table(_Body):
    """The modifier of a label, looked up in a label set."""

    table: TableBody


_TYPES = ("const", "ability_mod", "skill_bonus", "proficiency", "table")


def _type_of(data: object) -> str | None:
    if isinstance(data, dict):
        keys = [str(key) for key in cast(dict[object, object], data)]
        return keys[0] if len(keys) == 1 else None
    for part in _TYPES:
        if hasattr(data, part):
            return part
    return None


Term = Annotated[
    Annotated[Const, Tag("const")]
    | Annotated[AbilityMod, Tag("ability_mod")]
    | Annotated[SkillBonus, Tag("skill_bonus")]
    | Annotated[Proficiency, Tag("proficiency")]
    | Annotated[Table, Tag("table")],
    Discriminator(_type_of),
]
"""One term of a formula."""

Formula = Annotated[list[Term], Field(min_length=1)]
"""A formula: terms whose values are summed."""


class Difficulty(_Body):
    """difficulty.yaml: the difficulty formulas of a check.

    Attributes:
        opposed: When the check is made against a target.
        unopposed: When it is made against the situation.
        inspect: When content names the difficulty as a `difficulty`
            label, as an inspect rule does; the label is the input
            `difficulty` (ADR 0037 amendment). None if the ruleset has
            no such checks.
    """

    opposed: Formula
    unopposed: Formula
    inspect: Formula | None = None


@dataclass(frozen=True)
class Bindings:
    """What a formula's terms read.

    Attributes:
        actor: Who acts.
        target: Who the command is against, if anyone.
        inputs: Named values from the caller, e.g. a circumstance label.
    """

    actor: Entity
    target: Entity | None = None
    inputs: Mapping[str, str] = field(default_factory=dict[str, str])

    def side(self, side: Side) -> Entity:
        """Returns the actor or the target.

        Args:
            side: Which one.

        Returns:
            The entity.

        Raises:
            FormulaError: If the formula reads a target and there is none.
        """
        if side == "actor":
            return self.actor
        if self.target is None:
            raise FormulaError("the formula reads a target, but there is none")
        return self.target

    def name(self, name: Name) -> str:
        """Resolves a fixed name or an input.

        Args:
            name: A name, or a reference to an input.

        Returns:
            The name.

        Raises:
            FormulaError: If the input was not given.
        """
        if isinstance(name, str):
            return name
        try:
            return self.inputs[name.input]
        except KeyError:
            raise FormulaError(
                f"the formula needs input '{name.input}'"
            ) from None


def _label(key: InputRef | AttributeRef, bindings: Bindings) -> tuple[str, str]:
    """Returns a table key's label and where it came from."""
    if isinstance(key, InputRef):
        return bindings.name(key), ""
    entity = bindings.side(key.of)
    value = entity.attributes.get(key.attribute)
    if not isinstance(value, str):
        raise FormulaError(
            f"{entity.id} has no label attribute '{key.attribute}'"
        )
    return value, f" ({key.of})"


def _line(
    term: Term,
    bindings: Bindings,
    ruleset: "Ruleset",
    translator: "Translator",
) -> WorkingLine:
    match term:
        case Const(const=value):
            return WorkingLine(term="const", value=value)
        case AbilityMod(ability_mod=body):
            ability = bindings.name(body.ability)
            value = ability_mod(bindings.side(body.of), ability)
            return WorkingLine(term=f"{ability} mod ({body.of})", value=value)
        case SkillBonus(skill_bonus=body):
            skill = bindings.name(body.skill)
            if skill not in ruleset.skills:
                raise FormulaError(f"unknown skill '{skill}'")
            value = skill_bonus(bindings.side(body.of), skill, ruleset)
            return WorkingLine(term=f"{skill} ({body.of})", value=value)
        case Proficiency(proficiency=body):
            value = proficiency_bonus(bindings.side(body.of), ruleset)
            return WorkingLine(term=f"proficiency ({body.of})", value=value)
        case Table(table=body):
            label, whose = _label(body.key, bindings)
            value = translator.modifier(body.set, label)
            return WorkingLine(term=f"{body.set} {label}{whose}", value=value)


def evaluate(
    formula: list[Term],
    bindings: Bindings,
    ruleset: "Ruleset",
    translator: "Translator",
) -> Total:
    """Evaluates a formula.

    Args:
        formula: The terms.
        bindings: The actor, target and inputs the terms read.
        ruleset: For skills and the proficiency table.
        translator: For `table` terms.

    Returns:
        The total, with one working line per term.

    Raises:
        FormulaError: If a term reads something not bound.
        UnknownLabel: If a `table` term's label is not in its set.
    """
    return Total.of(
        *(_line(term, bindings, ruleset, translator) for term in formula)
    )
