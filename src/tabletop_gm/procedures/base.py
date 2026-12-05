"""The procedure interface and registry. Outcome levels start at two; criticals are hooks."""

from collections.abc import Callable
from enum import StrEnum
from typing import Any, ClassVar

from pydantic import BaseModel

from tabletop_gm.core.context import Context


class Outcome(StrEnum):
    SUCCESS = "success"
    FAILURE = "failure"


class Resolution(BaseModel):
    """What a procedure decided, with every number shown so the log can explain it."""

    outcome: Outcome
    critical: bool = False  # natural 20 on a success or natural 1 on a failure
    rolls: list[int]
    total: int
    difficulty: int
    working: str  # e.g. "d20 17 + 3 (cha) vs 10 + 3 (wis) + 5 (hostile) + 5 (desperate) = 23"


class Procedure:
    name: ClassVar[str]

    def resolve(self, ctx: Context, ruling: dict[str, Any]) -> Resolution:
        raise NotImplementedError


REGISTRY: dict[str, Procedure] = {}


def procedure[P: Procedure](name: str) -> Callable[[type[P]], type[P]]:
    def register(cls: type[P]) -> type[P]:
        if name in REGISTRY:
            raise ValueError(f"procedure {name!r} is registered twice")
        cls.name = name
        REGISTRY[name] = cls()
        return cls

    return register
