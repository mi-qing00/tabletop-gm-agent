"""What a procedure hands back to the interpreter, and how it is called.

Design: procedures sit above effects (ADR 0007), so the interpreter calls
them through `ProcedureRunner`, an interface the engine supplies.
"""

from collections.abc import Mapping
from typing import Any, Protocol

from pydantic import BaseModel, ConfigDict

from tabletop_gm.core.outcome import Outcome
from tabletop_gm.effects.base import Refusal
from tabletop_gm.effects.context import EffectContext
from tabletop_gm.effects.tree import Node


class Resolved(BaseModel):
    """A procedure's decision.

    Attributes:
        outcome: The outcome so far; the interpreter fills in `effects` and
            `health` after the branch runs.
        then: Nodes the procedure adds, run before the chosen branch, e.g.
            an attack's damage.
    """

    model_config = ConfigDict(frozen=True)

    outcome: Outcome
    then: tuple[Node, ...] = ()


class ProcedureRunner(Protocol):
    """Runs a named procedure for the interpreter."""

    def resolve(
        self,
        name: str,
        params: Mapping[str, Any],
        ctx: EffectContext,
    ) -> Resolved | Refusal:
        """Runs a procedure.

        Args:
            name: The procedure, e.g. "check".
            params: Its parameters, from the `Resolve` node.
            ctx: The turn's context.

        Returns:
            Its decision, or why it refused.
        """
        ...
