import pytest

from tabletop_gm.core.dice import Dice
from tabletop_gm.core.transaction import CommandTransaction


def test_commit_returns_the_new_state_and_leaves_the_old_untouched(state):
    tx = CommandTransaction(state, Dice(seed=1))
    goblin = tx.context.state.get("npc.goblin")
    tx.context.state.replace(goblin.with_attributes(hp=3))
    tx.context.record("effect.damage", {"target": "npc.goblin"})
    done = tx.commit()
    assert done.state.get("npc.goblin").attributes["hp"] == 3
    assert state.get("npc.goblin").attributes["hp"] == 7
    assert [e.kind for e in done.events] == ["effect.damage"]


def test_rollback_discards_everything(state):
    tx = CommandTransaction(state, Dice(seed=1))
    goblin = tx.context.state.get("npc.goblin")
    tx.context.state.replace(goblin.with_attributes(hp=0))
    assert tx.rollback() is state
    assert state.get("npc.goblin").attributes["hp"] == 7


def test_a_closed_transaction_cannot_be_reused(state):
    tx = CommandTransaction(state, Dice(seed=1))
    tx.commit()
    with pytest.raises(RuntimeError):
        tx.commit()


def test_events_and_commands_are_numbered_across_commands(state):
    first = CommandTransaction(state, Dice(seed=1), actor="pc.hero")
    first.context.record("effect.damage", {})
    first.context.record("effect.damage", {})
    after_first = first.commit().state
    second = CommandTransaction(after_first, Dice(seed=1), actor="pc.hero")
    second.context.record("effect.move", {})

    events = second.commit().events

    assert [(e.id, e.command, e.actor) for e in events] == [
        ("e3", "c2", "pc.hero")
    ]


def test_bookkeeping_events_have_no_command(state):
    tx = CommandTransaction(state, Dice(seed=1), is_command=False)

    event = tx.context.record("turn.end", {})

    assert (event.id, event.command) == ("e1", None)
    assert tx.commit().state.commands_executed == 0


def test_a_rolled_back_command_leaves_the_counters_alone(state):
    tx = CommandTransaction(state, Dice(seed=1))
    tx.context.record("effect.damage", {})

    tx.rollback()
    again = CommandTransaction(state, Dice(seed=1))

    assert again.context.command == "c1"
    assert again.context.next_event_id == "e1"
