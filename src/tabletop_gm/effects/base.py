"""What an effect is, and the registry that makes adding one a one-file change.

An effect has a Params model (validated input), `validate` (may it run here?)
and `apply` (change the working state, return a structured result). Effects
never roll dice unless the effect is itself about chance, and never touch
anything outside the Context they are given (ADR 0002).
"""

from collections.abc import Callable
from typing import Any, ClassVar

from pydantic import BaseModel, ConfigDict

from tabletop_gm.core.context import Context
from tabletop_gm.core.entity import Entity
from tabletop_gm.core.registry import Registry


class Refusal(BaseModel):
    """Why an effect may not run.

    Attributes:
        reason: A short machine-readable reason, e.g. "unknown_target".
        message: A sentence for logs and the narrator.
        constraint: The rule or policy that refused it, if any.
    """

    model_config = ConfigDict(frozen=True)

    reason: str
    message: str
    constraint: str | None = None


class EffectResult(BaseModel):
    """The structured record narrators and checkers read.

    Modelled on Avrae's action attributes.

    Attributes:
        effect: Name of the effect that ran.
        data: What it changed, e.g. hp before and after.
    """

    effect: str
    # Any: each effect reports its own fields; they are only serialised.
    data: dict[str, Any]


class Applied(BaseModel):
    """What applying an effect produced.

    Attributes:
        changed: Changed copies of entities, for the interpreter to swap in.
        result: The record narrators and checkers read.
    """

    model_config = ConfigDict(frozen=True)

    changed: tuple[Entity, ...] = ()
    result: EffectResult


class Effect[P: BaseModel]:
    """Base class of every effect primitive.

    Attributes:
        name: The registered name.
        categories: Labels such as "hostile", read by policy checks.
        Params: The model its parameters are validated against.
    """

    name: ClassVar[str]
    categories: ClassVar[frozenset[str]] = frozenset()
    Params: type[P]

    def validate(self, ctx: Context, params: P) -> Refusal | None:
        """Decides whether the effect may run here.

        Args:
            ctx: The turn's context.
            params: Validated parameters.

        Returns:
            A refusal, or None if it may run.
        """
        return None

    def apply(self, ctx: Context, params: P) -> Applied:
        """Works out the effect without changing the state.

        Design: effects return changed copies; the interpreter swaps them in
        (ADR 0014).

        Args:
            ctx: The turn's context; read only.
            params: Validated parameters.

        Returns:
            The changed entities and the result record.

        Raises:
            NotImplementedError: Subclasses must override this.
        """
        raise NotImplementedError


# Any: the registry holds effects with different parameter models.
EFFECTS: Registry[Effect[Any]] = Registry("effect")


def effect[E: Effect[Any]](
    name: str, categories: frozenset[str] = frozenset()
) -> Callable[[type[E]], type[E]]:
    """Returns a class decorator that registers an effect.

    Example: `@effect("damage", categories=frozenset({"hostile"}))`.

    Args:
        name: The name effect trees use.
        categories: Labels read by policy checks.

    Returns:
        The decorator.
    """

    def register(cls: type[E]) -> type[E]:
        if name in EFFECTS:
            raise ValueError(f"effect {name!r} is registered twice")
        cls.name = name
        cls.categories = categories
        EFFECTS.add(name, cls())
        return cls

    return register


def parameter_schemas() -> dict[str, dict[str, Any]]:
    """Returns the JSON schema of every effect's parameters.

    Used for docs and generated prompts.

    Returns:
        Schemas keyed by effect name, sorted by name.
    """
    return {
        name: EFFECTS.get(name).Params.model_json_schema()
        for name in EFFECTS.names()
    }
