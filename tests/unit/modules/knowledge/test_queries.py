"""T5: handles and the query interface (ADR 0037)."""

import json

import pytest

from tabletop_gm.core.dice import Dice
from tabletop_gm.core.state import GameState
from tabletop_gm.core.transaction import CommandTransaction
from tabletop_gm.effects.base import Refusal
from tabletop_gm.effects.context import EffectContext
from tabletop_gm.effects.interpreter import run
from tabletop_gm.effects.tree import Leaf
from tabletop_gm.engine import Engine
from tabletop_gm.modules.knowledge.model import knowledge_state
from tabletop_gm.modules.knowledge.queries import (
    known_facts,
    knows,
    perceive,
    resolve_handle,
    self_knowledge,
)
from tabletop_gm.ruleset.content import (
    Ruleset,
    initial_state,
    load_ruleset,
    load_world,
)
from tabletop_gm.ruleset.translate import Translator
from tests.conftest import ROOT
from tests.scenarios.runner import load_scenario, play
from tests.unit.ruleset.helpers import character, world

THORNFIELD = ROOT / "content/worlds/thornfield"
TRAVELER = "pc.traveler"


@pytest.fixture
def rules() -> Ruleset:
    return load_ruleset(ROOT / "content/rulesets/basic")


@pytest.fixture
def started(rules) -> GameState:
    """Thornfield as loaded: the traveler stands in the square with Odo."""
    loaded = load_world(THORNFIELD)
    return Engine(rules, loaded).begin(initial_state(loaded), Dice(1)).state


def told(state: GameState, rules: Ruleset, ref: str) -> GameState:
    tx = CommandTransaction(state, Dice(seed=1), actor=TRAVELER)
    ctx = EffectContext.within(tx.context, rules)
    run(Leaf(effect="reveal", params={"ref": ref, "to": TRAVELER}), ctx)
    return tx.commit().state


def test_the_traveler_perceives_odo_as_a_trader_without_his_secrets(
    started, rules
):
    odo, sword = perceive(started, TRAVELER, Translator(rules)).entities

    assert (odo.handle, odo.noun, odo.name) == ("trader", "trader", None)
    assert [f.text for f in odo.facts] == [
        "a wiry trader in a patched green coat",
        "a sword lies across his stall",
    ]
    assert odo.disclosed == {}
    assert odo.visible
    assert (odo.distance, odo.health, odo.attitude) == (
        "near",
        "healthy",
        "friendly",
    )
    assert (sword.handle, sword.name, sword.disclosed) == (
        "sword",
        "a plain sword",
        {},
    )
    assert [f.text for f in sword.facts] == ["an old but sharp sword"]


def test_once_told_the_name_appears_beside_the_unchanged_handle(
    started, rules
):
    after = told(started, rules, "npc.odo.name")

    odo = perceive(after, TRAVELER, Translator(rules)).entities[0]

    assert (odo.handle, odo.name) == ("trader", "Odo")


def test_out_of_sight_odo_is_gone_but_what_was_learned_remains(rules):
    played = play(load_scenario(ROOT / "tests/scenarios/v5_adventure.yaml"))
    state = played.state

    seen = perceive(state, TRAVELER, Translator(rules)).entities
    handles = [p.handle for p in seen]
    learned = known_facts(state, TRAVELER)

    assert "trader" not in handles
    assert {(k.about, k.text) for k in learned} >= {
        ("trader", "a wiry trader in a patched green coat"),
        ("trader", "a sword lies across his stall"),
    }


def dumped(state: GameState, rules: Ruleset, actor: str) -> str:
    perceived = perceive(state, actor, Translator(rules))
    return json.dumps(
        [perceived.model_dump(mode="json")]
        + [k.model_dump(mode="json") for k in known_facts(state, actor)]
        + [o.model_dump(mode="json") for o in self_knowledge(state, actor)]
    )


def test_no_author_id_or_note_appears_in_what_queries_return(rules):
    played = play(load_scenario(ROOT / "tests/scenarios/v5_adventure.yaml"))
    state = played.state
    odo = state.get("npc.odo")
    state.replace(odo.model_copy(update={"notes": ("NOTE: he lies",)}))
    # Odo told the price in play (T6); his lair is told here.
    assert knows(state, TRAVELER, "item.sword.price")
    state = told(state, rules, "npc.odo.lair")

    for actor in (TRAVELER, "npc.odo"):
        text = dumped(state, rules, actor)
        assert "NOTE" not in text
        assert not [i for i in state.entities if i in text], text


def test_knows_and_resolve_handle(started):
    assert knows(started, TRAVELER, "npc.odo.look")
    assert not knows(started, TRAVELER, "npc.odo.lair")
    assert not knows(started, TRAVELER, "npc.odo.nothing")
    assert resolve_handle(started, TRAVELER, "trader") == "npc.odo"
    refused = resolve_handle(started, TRAVELER, "goblin")
    assert isinstance(refused, Refusal)
    assert refused.reason == "unknown_handle"


GOBLIN = {
    "id": "tpl.goblin",
    "type": "character",
    "name": "goblin",
    "noun": "goblin",
    "controller": "aggressive",
    "menu": [],
    "attributes": {"str": 10},
}
HALL = {
    "id": "loc.hall",
    "type": "location",
    "noun": "place",
    "name": "hall",
    "size": [40, 40],
    "layout": [
        {"entity": "pc.hero", "at": [20, 20]},
        {"template": "tpl.goblin", "at": [5, 5]},
        {"template": "tpl.goblin", "at": [10, 5]},
    ],
}


def test_handles_number_in_perception_order_and_never_change(rules):
    hero = character(relations={"location": "loc.hall"})
    built = world(hero, HALL, templates=(GOBLIN,))
    engine = Engine(rules, built)
    begun = initial_state(built)
    late = begun.get("npc.goblin_1")
    # The first goblin starts out of the hall; it walks in later.
    begun.replace(late.with_relations(location=None))

    first = engine.begin(begun, Dice(1)).state
    first.replace(late)
    second = engine.begin(first, Dice(1)).state

    assert dict(knowledge_state(first).handles_of("pc.hero")) == {
        "loc.hall": "place",
        "npc.goblin_2": "goblin",
    }
    assert dict(knowledge_state(second).handles_of("pc.hero")) == {
        "loc.hall": "place",
        "npc.goblin_2": "goblin",
        "npc.goblin_1": "goblin_2",
    }


def test_the_square_has_a_here_record_and_no_known_facts(started, rules):
    here = perceive(started, TRAVELER, Translator(rules)).here

    assert here is not None
    assert here.name == "the village square"
    assert [f.text for f in here.facts] == [
        "a muddy, quiet square; every door is barred"
    ]
    assert [(e.direction, e.to) for e in here.exits] == [("east", "road")]
    assert known_facts(started, TRAVELER) == []


def test_a_carried_item_is_seen_only_when_wielded_or_shown(rules):
    played = play(load_scenario(ROOT / "tests/scenarios/v5_adventure.yaml"))
    state = played.state
    goblin = state.get("npc.goblin")
    [knife] = goblin.inventory
    handles = knowledge_state(state).handles_of(TRAVELER)
    assert knife in handles  # the goblin wields it

    packed = initial_state(load_world(THORNFIELD))
    packed.replace(
        packed.get("npc.goblin").with_relations(wielding=None)
    )
    cave = packed.get("pc.traveler").with_relations(location="loc.cave")
    packed.replace(cave.model_copy(update={"position": (45, 20)}))
    seen = Engine(rules, load_world(THORNFIELD)).begin(packed, Dice(1)).state

    held = knowledge_state(seen).handles_of(TRAVELER)
    assert "npc.goblin" in held
    assert knife not in held


def test_self_knowledge_holds_ones_own_secrets_only(started):
    odo = [o.text for o in self_knowledge(started, "npc.odo")]
    mine = [o.text for o in self_knowledge(started, TRAVELER)]

    assert "he sold the goblins a map of the village" in odo
    assert [o.attribute for o in self_knowledge(started, "npc.odo")][-1] == (
        "name"
    )
    assert not any("goblins" in (text or "") for text in mine)
