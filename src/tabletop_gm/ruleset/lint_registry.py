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
