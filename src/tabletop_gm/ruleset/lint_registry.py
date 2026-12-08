"""The registry every lint rule is added to.

Design: each check is a small registered function, tested on its own
(ADR 0018). The registry has its own module so rules can live in several
modules without importing each other.
"""

from collections.abc import Callable

from tabletop_gm.core.registry import Registry
from tabletop_gm.ruleset.content import Ruleset, World

LintRule = Callable[[Ruleset, World], list[str]]
"""A check: takes the loaded ruleset and world, returns one line per problem."""

WARNING = "warning: "
"""Prefix of a problem that is reported but does not fail the lint."""

LINT_RULES: Registry[LintRule] = Registry("lint rule")
lint_rule = LINT_RULES.register


def module_rule(module: str, rule: LintRule) -> LintRule:
    """Wraps a module's lint rule so it checks only rulesets listing it.

    Design: registries are shared by the whole process, so a module's rule
    stays registered after a ruleset that lists it has loaded; it must not
    report on a world whose ruleset does without the module (ADR 0038).

    Args:
        module: The module's name.
        rule: The rule.

    Returns:
        A rule that runs `rule` only when the ruleset lists `module`.
    """

    def checked(ruleset: Ruleset, world: World) -> list[str]:
        return rule(ruleset, world) if module in ruleset.modules else []

    return checked
