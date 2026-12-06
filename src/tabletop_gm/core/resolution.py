"""Totals with their working, and the resolution records built from them.

Design: every number the engine adds up keeps its working, so a log line
shows how a total was reached and the parts always sum to it (ADR 0001).
"""

from enum import StrEnum
from typing import Any, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator


class WorkingLine(BaseModel):
    """One part of a total.

    Attributes:
        term: What the part is, e.g. "dex mod (target)".
        value: Its value.
    """

    model_config = ConfigDict(frozen=True)

    term: str
    value: int


class Total(BaseModel):
    """A sum and the parts it was made from.

    Attributes:
        value: The sum.
        working: The parts, in order. They always sum to `value`.
    """

    model_config = ConfigDict(frozen=True)

    value: int
    working: tuple[WorkingLine, ...] = ()

    @model_validator(mode="after")
    def _check_sum(self) -> Self:
        parts = sum(line.value for line in self.working)
        if parts != self.value:
            raise ValueError(f"working sums to {parts}, not {self.value}")
        return self

    @classmethod
    def of(cls, *lines: WorkingLine) -> Self:
        """Builds a total from its parts.

        Args:
            *lines: The parts.

        Returns:
            Their total, with the parts as its working.
        """
        return cls(value=sum(line.value for line in lines), working=lines)

    def plus(self, *lines: WorkingLine) -> Self:
        """Returns this total with more parts added.

        Args:
            *lines: The parts to add.

        Returns:
            A new total; this one is unchanged.
        """
        return self.of(*self.working, *lines)


class Verdict(StrEnum):
    """How a resolution turned out.

    Design: two verdicts; criticals are a flag on top (ADR 0008).
    """

    SUCCESS = "success"
    FAILURE = "failure"


class EffectResult(BaseModel):
    """The structured record of one effect, read by narrators and checkers.

    Modelled on Avrae's action attributes. It lives in core so resolution
    records can hold it (ADR 0007).

    Attributes:
        effect: Name of the effect that ran.
        data: What it changed, e.g. hp before and after.
    """

    effect: str
    # Any: each effect reports its own fields; they are only serialised.
    data: dict[str, Any]


class Working(BaseModel):
    """The numbers behind a resolution.

    Attributes:
        roll: The roll and its modifiers.
        difficulty: The number it had to meet.
        damage: The damage dealt, on an attack that hit.
    """

    model_config = ConfigDict(frozen=True)

    roll: Total
    difficulty: Total
    damage: Total | None = None


class HealthChange(BaseModel):
    """An entity's health label before and after a resolution.

    Attributes:
        before: The label before, e.g. "healthy".
        after: The label after, e.g. "near_death".
    """

    model_config = ConfigDict(frozen=True)

    before: str
    after: str


class Resolution(BaseModel):
    """What one resolution did: the contract narrators and checkers read.

    Design: one record per resolution; labels come from the translation
    layer, so the narrator never needs a raw number (ADR 0026).

    Attributes:
        procedure: The procedure that resolved it, e.g. "attack".
        actor: Who acted.
        target: Who it was against, if anyone.
        verdict: Success or failure.
        critical: A natural 20 or a natural 1 decided it.
        rolls: Every die rolled, in order.
        working: The totals behind it; None when nothing was rolled.
        margin: The `margin` label of total minus difficulty.
        blow: The `blow` label of the damage, on a hit.
        cover: For an attack, the `cover` label the target had, e.g.
            "none" or "half".
        effects: The results of the effects that followed, in order.
        health: For every entity touched with hit points: its `health`
            label before and after.
    """

    model_config = ConfigDict(frozen=True)

    procedure: str
    actor: str
    target: str | None = None
    verdict: Verdict
    critical: bool = False
    rolls: tuple[int, ...] = ()
    working: Working | None = None
    margin: str | None = None
    blow: str | None = None
    cover: str | None = None
    effects: tuple[EffectResult, ...] = ()
    health: dict[str, HealthChange] = Field(
        default_factory=dict[str, HealthChange]
    )
