"""What a procedure hands back to the interpreter, and how it is called.

Design: procedures sit above effects (ADR 0007), so the interpreter calls
them through `ProcedureRunner`, an interface the engine supplies.
"""

from collections.abc import Mapping
from typing import Any, Protocol

from pydantic import BaseModel, ConfigDict

from tabletop_gm.core.resolution import Resolution
from tabletop_gm.effects.base import Refusal
from tabletop_gm.effects.context import EffectContext
from tabletop_gm.effects.tree import Node


class Resolved(BaseModel):
    """A procedure's decision.

    Design: a procedure that rolls more than once, such as `inspect` with
    one roll per skill, delegates: it gives no resolution of its own and
    hands back one `Resolve` per roll in `then`, so every roll is its own
    resolution with its own working (ADR 0026, ADR 0037 amendment).

    Attributes:
        resolution: The record so far; the interpreter fills in `effects` and
            `health` after the branch runs. None when the procedure
            delegates: nothing is recorded for its node, only `then` runs,
            and the node's branches do not.
        then: Nodes the procedure adds, run before the chosen branch, e.g.
            an attack's damage; when delegating, the resolutions to run.
    """

    model_config = ConfigDict(frozen=True)

    resolution: Resolution | None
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
            ctx: The command context.

        Returns:
            Its decision, or why it refused.
        """
        ...
