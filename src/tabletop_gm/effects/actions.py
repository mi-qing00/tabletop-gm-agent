"""Turns an authored action and its arguments into an effect tree.

Design: binding terms are resolved in `ruleset/actions.py`; parsing the
result into typed nodes needs the node models, which live here in effects,
one layer up (ADR 0007, 0015, 0027).
"""

from collections.abc import Mapping

from tabletop_gm.core.state import GameState
from tabletop_gm.effects.tree import Node, parse_tree
from tabletop_gm.ruleset.actions import ActionFile, bind


def instantiate(
    action: ActionFile, args: Mapping[str, str], state: GameState
) -> Node:
    """Binds an action's parameters and parses the result.

    Args:
        action: The authored action.
        args: Its arguments, including `actor`.
        state: The state its bindings read.

    Returns:
        The effect tree to run.

    Raises:
        BindingFailed: If an argument is wrong or a binding has no value;
            nothing has run yet.
        BadTree: If the bound tree is not a valid effect tree.
    """
    return parse_tree(bind(action, args, state))
