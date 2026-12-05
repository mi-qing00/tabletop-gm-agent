"""Totals with their working, and the outcome records built from them.

Design: every number the engine adds up keeps its working, so a log line
shows how a total was reached and the parts always sum to it (ADR 0001).
"""

from typing import Self

from pydantic import BaseModel, ConfigDict, model_validator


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
