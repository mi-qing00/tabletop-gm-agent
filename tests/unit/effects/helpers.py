"""Small states and a ruleset for effect tests (no content files)."""

from typing import Any

import pytest

from tabletop_gm.core.dice import Dice
from tabletop_gm.core.entity import Entity
from tabletop_gm.core.state import Band, GameState
from tabletop_gm.core.transaction import CommandTransaction
from tabletop_gm.effects.base import EffectResult
from tabletop_gm.effects.context import EffectContext
from tabletop_gm.effects.interpreter import TreeRefused, run
from tabletop_gm.effects.tree import parse_tree
from tests.unit.ruleset.helpers import ruleset

RULES = ruleset(
    tags={
        "protected": {"description": "kept safe"},
        "charmed": {"description": "charmed"},
        "defeated": {"description": "down"},
    },
)


def entity(
    entity_id: str, entity_type: str = "character", **fields: Any
) -> Entity:
    return Entity.model_validate(
        {"id": entity_id, "type": entity_type, "name": entity_id, **fields}
    )


def make_state(
    *entities: Entity, bands: dict[tuple[str, str], Band] | None = None
) -> GameState:
    state = GameState()
    for each in entities:
        state.add(each)
    for (first, second), band in (bands or {}).items():
        state.set_band(first, second, band)
    return state


def context(state: GameState, dice: Dice | None = None) -> EffectContext:
    tx = CommandTransaction(state, dice or Dice(seed=1))
    return EffectContext.within(tx.context, RULES)


def leaf(effect: str, **params: Any) -> dict[str, Any]:
    return {"type": "effect", "effect": effect, "params": params}


def apply(ctx: EffectContext, effect: str, **params: Any) -> EffectResult:
    [result] = run(parse_tree(leaf(effect, **params)), ctx)
    return result


def refused(ctx: EffectContext, effect: str, **params: Any) -> TreeRefused:
    with pytest.raises(TreeRefused) as refusal:
        run(parse_tree(leaf(effect, **params)), ctx)
    return refusal.value
