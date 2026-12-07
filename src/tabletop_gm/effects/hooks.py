"""after_command hooks: module code the engine runs after every command.

Design: a module may need to react to whatever a command changed, such as
revealing what a character now sees. The engine cannot import modules
(ADR 0038), so it runs whatever is registered here, inside the command's
transaction, for the modules its ruleset lists (ADR 0005). `Engine.begin`
runs them once more on a freshly loaded world.
"""

from collections.abc import Callable
from dataclasses import dataclass

from tabletop_gm.core.registry import Registry
from tabletop_gm.effects.context import EffectContext

AfterCommand = Callable[[EffectContext], None]
"""A hook: changes the working state through effects and records events."""


@dataclass(frozen=True)
class Hook:
    """An after_command hook and the module it belongs to.

    Attributes:
        module: The module; the hook runs only when the ruleset lists it.
        run: The hook.
    """

    module: str
    run: AfterCommand


AFTER_COMMAND: Registry[Hook] = Registry("after_command hook")
"""Every after_command hook, by name; run in name order."""


def run_after_command(ctx: EffectContext) -> None:
    """Runs the hooks of the ruleset's modules, after a command's tree.

    Args:
        ctx: The command's context; hooks change its working state.
    """
    for name in AFTER_COMMAND.names():
        hook = AFTER_COMMAND.get(name)
        if hook.module in ctx.ruleset.modules:
            hook.run(ctx)
