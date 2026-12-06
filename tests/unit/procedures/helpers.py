"""A small ruleset with numbers, and contexts that can run procedures."""

from typing import Any

from tabletop_gm.core.dice import Dice
from tabletop_gm.core.state import GameState
from tabletop_gm.core.transaction import CommandTransaction
from tabletop_gm.effects.context import EffectContext
from tabletop_gm.procedures import ProcedureTable
from tests.unit.ruleset.helpers import ruleset


def _range_set(
    measure: str, *labels: tuple[str, int | None, int | None]
) -> dict[str, Any]:
    return {
        "type": "range",
        "measure": measure,
        "labels": {
            name: {
                "description": name,
                **({"min": low} if low is not None else {}),
                **({"max": high} if high is not None else {}),
            }
            for name, low, high in labels
        },
    }


RULES = ruleset(
    abilities=["str", "dex", "wis"],
    skills={
        "athletics": {"ability": "str", "opposed_by": "str"},
        "persuasion": {"ability": "str", "opposed_by": "wis"},
    },
    tags={"defeated": {"description": "down"}},
    labels={
        "circumstance": {
            "type": "choice",
            "labels": {
                "favourable": {"description": "f", "modifier": -5},
                "standard": {"description": "s", "modifier": 0},
                "desperate": {"description": "d", "modifier": 5},
            }
        },
        "attitude": {
            "type": "choice",
            "labels": {
                "hostile": {"description": "h", "modifier": 5},
                "neutral": {"description": "n", "modifier": 0},
            }
        },
        "health": _range_set("percent", ("up", 1, None), ("defeated", 0, 0)),
        "margin": _range_set(
            "value", ("succeeded", 0, None), ("failed", None, -1)
        ),
        "blow": _range_set("percent", ("heavy", 50, None), ("light", None, 49)),
        "cover": {
            "type": "category",
            "labels": {
                "none": {"description": "n", "modifier": 0},
                "half": {"description": "h", "modifier": 2},
                "three_quarters": {"description": "t", "modifier": 5},
            },
        },
    },
    difficulty={
        "opposed": [
            {"const": 10},
            {
                "ability_mod": {
                    "of": "target",
                    "ability": {"input": "opposed_by"},
                }
            },
            {
                "table": {
                    "set": "attitude",
                    "key": {"of": "target", "attribute": "attitude"},
                }
            },
            {
                "table": {
                    "set": "circumstance",
                    "key": {"input": "circumstance"},
                }
            },
        ],
        "unopposed": [
            {"const": 15},
            {
                "table": {
                    "set": "circumstance",
                    "key": {"input": "circumstance"},
                }
            },
        ],
    },
)


def context(state: GameState, dice: Dice) -> EffectContext:
    tx = CommandTransaction(state, dice)
    return EffectContext.within(tx.context, RULES, ProcedureTable())


def resolve(
    procedure: str,
    on_success: Any = None,
    on_failure: Any = None,
    **params: Any,
) -> dict[str, Any]:
    nothing = {"type": "sequence", "steps": []}
    return {
        "type": "resolve",
        "procedure": procedure,
        "params": params,
        "on_success": on_success or nothing,
        "on_failure": on_failure or nothing,
    }
