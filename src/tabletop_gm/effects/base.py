"""What an effect is, and the registry that makes adding one a one-file change.

An effect has a Params model (validated input), `validate` (may it run here?)
and `apply` (change the working state, return a structured result). Effects
never roll dice unless the effect is itself about chance, and never touch
anything outside the CommandContext they are given (ADR 0002).
"""

from collections.abc import Callable
from typing import Any, ClassVar

from pydantic import BaseModel, ConfigDict, Field

from tabletop_gm.core.entity import Entity
from tabletop_gm.core.registry import Registry
from tabletop_gm.core.resolution import EffectResult
from tabletop_gm.core.state import Band, UnknownEntity
from tabletop_gm.effects.context import EffectContext

__all__ = [
    "EFFECTS",
    "Applied",
    "BandChange",
    "Effect",
    "EffectResult",
    "Refusal",
    "effect",
    "lookup",
    "parameter_schemas",
]


class Refusal(BaseModel):
    """Why an effect may not run.

    Attributes:
        reason: A short machine-readable reason, e.g. "unknown_target".
        message: A sentence for logs and the narrator.
        constraint: The rule or policy that refused it, if any.
        details: Structured facts about the refusal, e.g. the failed part of
            an exit's requirement.
    """

    model_config = ConfigDict(frozen=True)

    reason: str
    message: str
    constraint: str | None = None
    # Any: each refusal reports its own facts; they are only serialised.
    details: dict[str, Any] = Field(default_factory=dict[str, Any])


class BandChange(BaseModel):
    """A change to the range band between two entities.

    Attributes:
        first: One entity.
        second: The other.
        band: The new band, or None to forget it (they are `far`).
    """

    model_config = ConfigDict(frozen=True)

    first: str
    second: str
    band: Band | None


class Applied(BaseModel):
    """What applying an effect produced.

    Attributes:
        changed: Changed copies of entities, for the interpreter to swap in.
        bands: Range band changes, applied after the entities.
        result: The record narrators and checkers read.
    """

    model_config = ConfigDict(frozen=True)

    changed: tuple[Entity, ...] = ()
    bands: tuple[BandChange, ...] = ()
    result: EffectResult


class Effect[P: BaseModel]:
    """Base class of every effect primitive.

    Attributes:
        name: The registered name.
        categories: Labels such as "harmful", read by policy checks.
        Params: The model its parameters are validated against.
    """

    name: ClassVar[str]
    categories: ClassVar[frozenset[str]] = frozenset()
    Params: type[P]

    def validate(self, ctx: EffectContext, params: P) -> Refusal | None:
        """Decides whether the effect may run here.

        Args:
            ctx: The command context.
            params: Validated parameters.

        Returns:
            A refusal, or None if it may run.
        """
        return None

    def apply(self, ctx: EffectContext, params: P) -> Applied:
        """Works out the effect without changing the state.

        Design: effects return changed copies; the interpreter swaps them in
        (ADR 0014).

        Args:
            ctx: The command context; read only.
            params: Validated parameters.

        Returns:
            The changed entities and the result record.

        Raises:
            NotImplementedError: Subclasses must override this.
        """
        raise NotImplementedError


HARMFUL = "harmful"
"""The category of effects and procedures that harm their target."""
TARGET = "target"
"""The parameter that names who a harmful effect or procedure acts on."""


def check_harmful_params(
    registry: str,
    name: str,
    categories: frozenset[str],
    params: type[BaseModel],
) -> None:
    """Checks that a harmful effect or procedure names its target `target`.

    Design: the policy check and the rule that turns targets hostile find
    the target by this name, so a harmful one without it would escape both
    (ADR 0024, ADR 0026).

    Args:
        registry: "effect" or "procedure", for the message.
        name: Its registered name.
        categories: Its categories.
        params: Its parameter model.

    Raises:
        ValueError: If it is harmful and `params` has no `target` field.
    """
    if HARMFUL in categories and TARGET not in params.model_fields:
        raise ValueError(
            f"{registry} {name!r} is {HARMFUL}, so its params "
            f"{params.__name__} need a {TARGET!r} field"
        )


# Any: the registry holds effects with different parameter models.
EFFECTS: Registry[Effect[Any]] = Registry("effect")


def effect[E: Effect[Any]](
    name: str, categories: frozenset[str] = frozenset()
) -> Callable[[type[E]], type[E]]:
    """Returns a class decorator that registers an effect.

    Example: `@effect("damage", categories=frozenset({"harmful"}))`.

    Args:
        name: The name effect trees use.
        categories: Labels read by policy checks.

    Returns:
        The decorator. It raises ValueError if the name is taken, or if the
        effect is harmful and its params have no `target` field.
    """

    def register(cls: type[E]) -> type[E]:
        if name in EFFECTS:
            raise ValueError(f"effect {name!r} is registered twice")
        check_harmful_params("effect", name, categories, cls.Params)
        cls.name = name
        cls.categories = categories
        EFFECTS.add(name, cls())
        return cls

    return register


def lookup(ctx: EffectContext, entity_id: str) -> Entity | Refusal:
    """Returns an entity, or a refusal if it doesn't exist.

    Args:
        ctx: The command context.
        entity_id: The id an effect was given.

    Returns:
        The entity, or an `unknown_target` refusal.
    """
    try:
        return ctx.state.get(entity_id)
    except UnknownEntity:
        return Refusal(
            reason="unknown_target", message=f"there is no {entity_id}"
        )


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
