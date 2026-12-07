"""T4: the reveal effect and sight (ADR 0037)."""

import pytest

from tabletop_gm.core.dice import Dice
from tabletop_gm.core.space.sight import sees
from tabletop_gm.core.state import GameState
from tabletop_gm.core.transaction import CommandTransaction
from tabletop_gm.effects.context import EffectContext
from tabletop_gm.effects.interpreter import TreeRefused, run
from tabletop_gm.effects.tree import Leaf
from tabletop_gm.engine import CommandResult, Engine
from tabletop_gm.modules.knowledge.effects import REVEALED
from tabletop_gm.modules.knowledge.model import (
    KnowledgeState,
    StandaloneFact,
    knows_rule,
    rules_by_ref,
)
from tabletop_gm.ruleset.content import initial_state, load_ruleset, load_world
from tests.conftest import ROOT
from tests.scenarios.runner import Played, load_scenario, play

THORNFIELD = ROOT / "content/worlds/thornfield"
V5 = ROOT / "tests/scenarios/v5_adventure.yaml"
TRAVELER = "pc.traveler"


def knows(state: GameState, actor: str, ref: str) -> bool:
    owner, rule = rules_by_ref(state)[ref]
    return knows_rule(actor, owner, rule)


def reveals(result: CommandResult) -> list[tuple[str, str]]:
    return [
        (str(e.data["ref"]), str(e.data["to"]))
        for e in result.events
        if e.type == REVEALED
    ]


@pytest.fixture
def played() -> Played:
    return play(load_scenario(V5))


def first_reveal(played: Played, ref: str, to: str) -> int:
    return next(
        i
        for i, result in enumerate(played.results)
        if (ref, to) in reveals(result)
    )


def test_entering_the_cave_reveals_the_pillar_but_not_the_hidden_goblin(
    played,
):
    pillar = first_reveal(played, "feat.pillar_1.look", TRAVELER)
    goblin = first_reveal(played, "npc.goblin.look", TRAVELER)
    entered = played.results[pillar]

    assert ("loc.cave.look", TRAVELER) in reveals(entered)
    assert not sees(entered.state, TRAVELER, "npc.goblin").visible
    assert goblin > pillar
    assert sees(played.results[goblin].state, TRAVELER, "npc.goblin").visible


def test_reveals_are_recorded_in_the_command_that_caused_them(played):
    entered = played.results[first_reveal(played, "loc.cave.look", TRAVELER)]
    [command] = {e.command for e in entered.events if e.type == REVEALED}

    assert command is not None
    assert any(e.command == command for e in entered.events)


def test_load_reveals_what_each_character_sees_npcs_included(played):
    loaded = played.results[0]

    assert ("npc.odo.look", TRAVELER) in reveals(loaded)
    assert ("feat.pillar_1.look", "npc.goblin") in reveals(loaded)
    assert all(e.command is None for e in loaded.events)


def test_a_told_fact_is_never_revealed_by_sight(played):
    for ref in ("npc.odo.name", "npc.odo.manner", "npc.odo.lair"):
        assert not knows(played.state, TRAVELER, ref)


def test_a_second_sighting_reveals_nothing_and_records_no_event(played):
    again = played.engine.begin(played.state, Dice(seed=1))

    assert again.events == []


def context(state: GameState) -> tuple[CommandTransaction, EffectContext]:
    ruleset = load_ruleset(ROOT / "content/rulesets/basic")
    tx = CommandTransaction(state, Dice(seed=1), actor=TRAVELER)
    return tx, EffectContext.within(tx.context, ruleset)


def reveal(ctx: EffectContext, ref: str, to: str = TRAVELER) -> None:
    run(Leaf(effect="reveal", params={"ref": ref, "to": to}), ctx)


@pytest.fixture
def state() -> GameState:
    return initial_state(load_world(THORNFIELD))


def test_reveal_adds_the_learner_and_records_the_event(state):
    tx, ctx = context(state)

    reveal(ctx, "item.sword.price")
    committed = tx.commit()

    assert knows(committed.state, TRAVELER, "item.sword.price")
    assert not knows(state, TRAVELER, "item.sword.price")
    [event] = committed.events
    assert event.type == "knowledge.revealed"
    assert event.data == {"ref": "item.sword.price", "to": TRAVELER}


def test_reveal_changes_a_standalone_fact_in_knowledges_state(state):
    clue = StandaloneFact(id="clue.tracks", text="tracks", reveal="sight")
    state.replace_module_data("knowledge", KnowledgeState(facts=(clue,)))
    tx, ctx = context(state)

    reveal(ctx, "clue.tracks")

    assert knows(tx.commit().state, TRAVELER, "clue.tracks")
    assert not knows(state, TRAVELER, "clue.tracks")


@pytest.mark.parametrize(
    ("ref", "to", "reason"),
    [
        ("npc.odo.secret", TRAVELER, "unknown_fact"),
        ("npc.odo.look", "npc.odo", "already_known"),
        ("item.sword.price", "npc.odo", "already_known"),
        ("npc.odo.look", "item.sword", "not_a_character"),
    ],
)
def test_reveal_refuses(state, ref, to, reason):
    _, ctx = context(state)

    with pytest.raises(TreeRefused) as refused:
        reveal(ctx, ref, to)

    assert refused.value.refusal.reason == reason


def test_a_ruleset_without_knowledge_has_no_sight_hook():
    world = load_world(THORNFIELD)
    rules = load_ruleset(ROOT / "content/rulesets/basic")
    without = rules.model_copy(update={"modules": ["trade"]})

    started = Engine(without, world).begin(initial_state(world), Dice(1))

    assert started.events == []
