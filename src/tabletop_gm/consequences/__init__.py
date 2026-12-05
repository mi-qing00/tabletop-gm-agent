"""Consequences: the fixed menu the adjudicator chooses from (harm, shift_attitude, escalate, ...).

Each builds an effect tree with magnitudes from data. Registered with `@consequence`. Empty until milestone 3.
"""

from collections.abc import Callable
from typing import Any, ClassVar

from tabletop_gm.core.context import Context


class Consequence:
    name: ClassVar[str]

    def build(self, ctx: Context, choice: dict[str, Any]) -> dict[str, Any]:
        """Return an effect tree for this consequence; sizes come from entity data and the ruleset."""
        raise NotImplementedError


REGISTRY: dict[str, Consequence] = {}


def consequence[C: Consequence](name: str) -> Callable[[type[C]], type[C]]:
    def register(cls: type[C]) -> type[C]:
        if name in REGISTRY:
            raise ValueError(f"consequence {name!r} is registered twice")
        cls.name = name
        REGISTRY[name] = cls()
        return cls

    return register
