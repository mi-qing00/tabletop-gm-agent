"""The context effects and procedures run in: a command plus the rules.

Design: `core.CommandContext` cannot name the ruleset, because `core` imports
nothing above it (ADR 0007). This subclass, one layer up, adds the ruleset,
its translator and the procedure runner the interpreter calls for `Resolve`
nodes. It shares the transaction's working state, dice and event list, so
commit and rollback still cover everything (ADR 0005).
"""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from tabletop_gm.core.context import CommandContext
from tabletop_gm.ruleset.content import Ruleset
from tabletop_gm.ruleset.translate import Translator

if TYPE_CHECKING:
    # Only for annotations: resolution imports this module.
    from tabletop_gm.effects.resolution import ProcedureRunner


@dataclass(kw_only=True)
class EffectContext(CommandContext):
    """A command context plus the ruleset.

    Attributes:
        ruleset: The ruleset in play.
        procedures: Runs `Resolve` nodes; None where no tree needs one.
        translator: Labels to numbers and back, for this ruleset.
    """

    ruleset: Ruleset
    procedures: "ProcedureRunner | None" = None
    translator: Translator = field(init=False)

    def __post_init__(self) -> None:
        """Builds the translator for the ruleset."""
        self.translator = Translator(self.ruleset)

    @classmethod
    def within(
        cls,
        context: CommandContext,
        ruleset: Ruleset,
        procedures: "ProcedureRunner | None" = None,
    ) -> "EffectContext":
        """Wraps a transaction's context, sharing its state and events.

        Args:
            context: The transaction's context.
            ruleset: The ruleset in play.
            procedures: Runs `Resolve` nodes, if any.

        Returns:
            A context whose changes land in the transaction.
        """
        return cls(
            state=context.state,
            dice=context.dice,
            versions=context.versions,
            events=context.events,
            command=context.command,
            actor=context.actor,
            message=context.message,
            stop_moving=context.stop_moving,
            ruleset=ruleset,
            procedures=procedures,
        )
