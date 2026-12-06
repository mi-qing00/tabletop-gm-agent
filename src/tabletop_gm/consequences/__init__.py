"""Consequences: the fixed menu the adjudicator chooses from.

Examples: harm, shift_attitude, escalate. Each builds an effect tree with
magnitudes from data. Registered with `@consequence`. Empty until milestone 3.
"""

from collections.abc import Callable
from typing import Any, ClassVar

from tabletop_gm.core.context import CommandContext
from tabletop_gm.core.registry import Registry


class Consequence:
    """A consequence the adjudicator may choose for a success or a failure."""

    name: ClassVar[str]

    def build(
        self, ctx: CommandContext, choice: dict[str, Any]
    ) -> dict[str, Any]:
        """Builds the effect tree for this consequence.

        Args:
            ctx: The command context.
            choice: The adjudicator's labelled choice.

        Returns:
            An effect tree whose sizes come from entity data and the ruleset.

        Raises:
            NotImplementedError: Subclasses must override this.
        """
        raise NotImplementedError


CONSEQUENCES: Registry[Consequence] = Registry("consequence")


def consequence[C: Consequence](name: str) -> Callable[[type[C]], type[C]]:
    """Returns a class decorator that registers a consequence under `name`.

    Args:
        name: The label the adjudicator uses for this consequence.

    Returns:
        The decorator.
    """

    def register(cls: type[C]) -> type[C]:
        CONSEQUENCES.add(name, cls())
        cls.name = name
        return cls

    return register
