"""What an effect is, and the registry that makes adding one a one-file change.

An effect: a Params model (validated input), `validate` (may it run here?) and `apply`
(change the working state, return a structured result). Effects never roll dice unless the
effect is itself about chance, and never touch anything outside the Context they are given.
"""

from collections.abc import Callable
from typing import Any, ClassVar

from pydantic import BaseModel, ConfigDict

from tabletop_gm.core.context import Context


class Refusal(BaseModel):
    """Why an effect may not run. `constraint` names the rule or policy that refused it."""

    model_config = ConfigDict(frozen=True)

    reason: str
    message: str
    constraint: str | None = None


class EffectResult(BaseModel):
    """The structured record narrators and checkers read, in the style of Avrae's action attributes."""

    effect: str
    data: dict[str, Any]


class Effect[P: BaseModel]:
    name: ClassVar[str]
    categories: ClassVar[frozenset[str]] = frozenset()  # e.g. {"hostile"}, used by policy checks
    Params: type[P]

    def validate(self, ctx: Context, params: P) -> Refusal | None:
        return None

    def apply(self, ctx: Context, params: P) -> EffectResult:
        raise NotImplementedError


REGISTRY: dict[str, Effect[Any]] = {}


def effect[E: Effect[Any]](
    name: str, categories: frozenset[str] = frozenset()
) -> Callable[[type[E]], type[E]]:
    """Class decorator: `@effect("damage", categories=frozenset({"hostile"}))` registers the effect."""

    def register(cls: type[E]) -> type[E]:
        if name in REGISTRY:
            raise ValueError(f"effect {name!r} is registered twice")
        cls.name = name
        cls.categories = categories
        REGISTRY[name] = cls()
        return cls

    return register


def parameter_schemas() -> dict[str, dict[str, Any]]:
    """JSON schema of every effect's parameters, for docs and generated prompts."""
    return {name: e.Params.model_json_schema() for name, e in sorted(REGISTRY.items())}
