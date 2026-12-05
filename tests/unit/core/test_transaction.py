import pytest

from tabletop_gm.core.dice import Dice
from tabletop_gm.core.transaction import TurnTransaction


def test_commit_returns_the_new_state_and_leaves_the_old_untouched(state):
    tx = TurnTransaction(state, Dice(seed=1))
    goblin = tx.context.state.get("npc.goblin")
    tx.context.state.replace(goblin.with_attributes(hp=3))
    tx.context.record("effect.damage", {"target": "npc.goblin"})
    done = tx.commit()
    assert done.state.get("npc.goblin").attributes["hp"] == 3
    assert state.get("npc.goblin").attributes["hp"] == 7
    assert done.state.turn == state.turn + 1
    assert [e.kind for e in done.events] == ["effect.damage"]


def test_rollback_discards_everything(state):
    tx = TurnTransaction(state, Dice(seed=1))
    goblin = tx.context.state.get("npc.goblin")
    tx.context.state.replace(goblin.with_attributes(hp=0))
    assert tx.rollback() is state
    assert state.get("npc.goblin").attributes["hp"] == 7


def test_a_closed_transaction_cannot_be_reused(state):
    tx = TurnTransaction(state, Dice(seed=1))
    tx.commit()
    with pytest.raises(RuntimeError):
        tx.commit()
