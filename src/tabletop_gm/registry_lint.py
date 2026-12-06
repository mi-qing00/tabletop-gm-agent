"""Lint rules that check content against the filled registries.

    gm-lint content/        (the command runs this module's `main`)

Design: names such as a mode's order or a character's controller point to
code registered in higher layers (procedures, behaviours, the pipeline).
The ruleset layer cannot import those (ADR 0007), so these rules live at
the top of the package, where every registry is filled, and register with
the shared lint registry (ADR 0033).
"""

# Importing these packages fills every registry the rules read.
import tabletop_gm.procedures as procedures
from tabletop_gm.behaviours import BEHAVIOURS
from tabletop_gm.core.entity import Controller, EntityType
from tabletop_gm.pipeline.controllers import AGENT_NAMES
from tabletop_gm.ruleset import lint
from tabletop_gm.ruleset.content import Ruleset, World
from tabletop_gm.ruleset.lint_registry import lint_rule
from tabletop_gm.ruleset.modes import MOVEMENT_RULES, NO_BUDGET, ORDERS

__all__ = ["main", "procedures"]

MODES_FILE = "modes.yaml"
"""Where a mode's problems are reported."""


@lint_rule("registered_mode_rules")
def check_mode_rules(ruleset: Ruleset, world: World) -> list[str]:
    """Reports a mode whose order or movement rule is not registered."""
    found: list[str] = []
    for name, mode in ruleset.modes.items():
        if mode.order not in ORDERS:
            found.append(
                f"{MODES_FILE}: mode '{name}': order '{mode.order}' is not "
                f"registered {ORDERS.names()}"
            )
        budget = mode.budget
        if budget != NO_BUDGET and budget.movement not in MOVEMENT_RULES:
            found.append(
                f"{MODES_FILE}: mode '{name}': movement rule "
                f"'{budget.movement}' is not registered "
                f"{MOVEMENT_RULES.names()}"
            )
    return found


@lint_rule("known_controllers")
def check_controller_names(ruleset: Ruleset, world: World) -> list[str]:
    """Reports a controller that is no player, behaviour or agent name."""
    known = {Controller.PLAYER, *BEHAVIOURS.names(), *AGENT_NAMES}
    return [
        f"{loaded.path}: controller '{loaded.entity.controller}' of "
        f"'{loaded.entity.id}' is not 'player', a registered behaviour "
        f"{BEHAVIOURS.names()} or an agent {sorted(AGENT_NAMES)}"
        for loaded in [*world.entities, *world.templates.values()]
        if loaded.entity.type == EntityType.CHARACTER
        and loaded.entity.controller is not None
        and loaded.entity.controller not in known
    ]


def main(argv: list[str] | None = None) -> int:
    """Runs `gm-lint` with every rule registered.

    Args:
        argv: Arguments; defaults to sys.argv[1:].

    Returns:
        The exit code of the linter.
    """
    return lint.main(argv)


if __name__ == "__main__":
    raise SystemExit(main())
