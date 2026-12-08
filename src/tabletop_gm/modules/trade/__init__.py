"""Trade: paying and handing over items, and the `buy` command (ADR 0038).

Content: content/modules/trade/commands/.
"""

from tabletop_gm.effects.base import effect
from tabletop_gm.modules.trade.effects import Pay, Transfer
from tabletop_gm.ruleset.manifest import Module


def register() -> None:
    """Adds trade's effects to the effect registry."""
    effect("pay")(Pay)
    effect("transfer")(Transfer)


# Design: `buy` requires knowing the price, a `knows` requirement that
# knowledge registers (ADR 0037); trade imports none of its code.
MODULE = Module(
    name="trade", depends_on=("knowledge",), register=register
)
"""Trade's manifest."""
