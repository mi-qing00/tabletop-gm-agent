"""The context effects and procedures run in: a turn plus the rules.

Design: `core.Context` cannot name the ruleset, because `core` imports
nothing above it (ADR 0007). This subclass, one layer up, adds the ruleset,
its translator and the procedure runner the interpreter calls for `Resolve`
nodes. It shares the transaction's working state, dice and event list, so
commit and rollback still cover everything (ADR 0005).
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol

from tabletop_gm.core.context import Context
from tabletop_gm.ruleset.content import Ruleset
from tabletop_gm.ruleset.translate import Translator


class ProcedureRunner(Protocol):
    """Runs a named procedure for the interpreter.

    Design: procedures sit above effects (ADR 0007), so the interpreter
    reaches them only through this interface, supplied by the engine.
    """

    def resolve(
        self,
        name: str,
        params: Mapping[str, Any],
        ctx: "EffectContext",
    ) -> Any:
        """Runs a procedure.

        Args:
            name: The procedure, e.g. "check".
            params: Its parameters, from the `Resolve` node.
            ctx: The turn's context.

        Returns:
            A `Resolved` (see effects/resolution.py) or a `Refusal`.
        """
        ...


@dataclass(kw_only=True)
class EffectContext(Context):
    """A turn's context plus the ruleset.

    Attributes:
        ruleset: The ruleset in play.
        procedures: Runs `Resolve` nodes; None where no tree needs one.
        translator: Labels to numbers and back, for this ruleset.
    """

    ruleset: Ruleset
    procedures: ProcedureRunner | None = None
    translator: Translator = field(init=False)

    def __post_init__(self) -> None:
        """Builds the translator for the ruleset."""
        self.translator = Translator(self.ruleset)

    @classmethod
    def within(
        cls,
        turn: Context,
        ruleset: Ruleset,
        procedures: ProcedureRunner | None = None,
    ) -> "EffectContext":
        """Wraps a transaction's context, sharing its state and events.

        Args:
            turn: The transaction's context.
            ruleset: The ruleset in play.
            procedures: Runs `Resolve` nodes, if any.

        Returns:
            A context whose changes land in the transaction.
        """
        return cls(
            state=turn.state,
            dice=turn.dice,
            versions=turn.versions,
            events=turn.events,
            ruleset=ruleset,
            procedures=procedures,
        )
