"""The procedure interface and registry.

Outcome levels start at two; criticals are hooks (ADR 0008).
"""

from collections.abc import Callable
from enum import StrEnum
from typing import Any, ClassVar

from pydantic import BaseModel

from tabletop_gm.core.context import Context


class Outcome(StrEnum):
    """How an uncertain action turned out."""

    SUCCESS = "success"
    FAILURE = "failure"


class Resolution(BaseModel):
    """What a procedure decided, with every number shown for the log.

    Attributes:
        outcome: Success or failure.
        critical: A natural 20 on a success or a natural 1 on a failure.
        rolls: The dice rolled.
        total: The roll plus modifiers.
        difficulty: The number to meet.
        working: The sum spelled out, e.g.
            "d20 17 + 3 (cha) vs 10 + 3 (wis) + 5 (hostile) = 18".
    """

    outcome: Outcome
    critical: bool = False
    rolls: list[int]
    total: int
    difficulty: int
    working: str


class Procedure:
    """A recipe for settling an uncertain action."""

    name: ClassVar[str]

    def resolve(self, ctx: Context, ruling: dict[str, Any]) -> Resolution:
        """Settles a ruling.

        Args:
            ctx: The turn's context; supplies the dice.
            ruling: The adjudicator's labelled ruling.

        Returns:
            The resolution.

        Raises:
            NotImplementedError: Subclasses must override this.
        """
        raise NotImplementedError


REGISTRY: dict[str, Procedure] = {}


def procedure[P: Procedure](name: str) -> Callable[[type[P]], type[P]]:
    """Returns a class decorator that registers a procedure under `name`.

    Args:
        name: The label rulings use for this procedure.

    Returns:
        The decorator.
    """

    def register(cls: type[P]) -> type[P]:
        if name in REGISTRY:
            raise ValueError(f"procedure {name!r} is registered twice")
        cls.name = name
        REGISTRY[name] = cls()
        return cls

    return register
