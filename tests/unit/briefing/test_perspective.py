"""The perspective provider and its plain-sight fallback (ADR 0040)."""

import pytest

from tabletop_gm.briefing.sources import perspective_of
from tabletop_gm.core.entity import Entity
from tabletop_gm.modules.knowledge import queries
from tabletop_gm.ruleset.content import initial_state, load_ruleset, load_world
from tabletop_gm.ruleset.manifest import load_modules
from tabletop_gm.ruleset.perspective import (
    PERSPECTIVES,
    PLAIN_SIGHT,
    SecondProvider,
    has_provider,
    perspective,
    register_perspective,
)
from tabletop_gm.ruleset.translate import Translator
from tests.conftest import ROOT
from tests.unit.engine_helpers import RULESET, goblin, placed

THORNFIELD = ROOT / "content/worlds/thornfield"
BASIC = ROOT / "content/rulesets/basic"


@pytest.fixture
def labels() -> Translator:
    """The basic ruleset's labels, with no perspective provider registered.

    Loading the basic ruleset registers its modules; the provider is
    removed again so the state is as with a ruleset without knowledge.
    """
    translator = Translator(load_ruleset(BASIC))
    PERSPECTIVES.restore({})
    return translator


def goblins(*more: str):
    state = placed((0, 0), (20, 0))
    for n, entity_id in enumerate(more, 1):
        state.add(
            Entity.model_validate(goblin(entity_id, position=(20 + 5 * n, 0)))
        )
    for entity in list(state.entities.values()):
        if entity.id.startswith("npc.goblin"):
            state.replace(entity.model_copy(update={"noun": "goblin"}))
    return state


def test_with_no_provider_perspectives_come_from_sight_alone(labels):
    # The test ruleset lists no knowledge module.
    assert "knowledge" not in RULESET.modules
    state = goblins()

    seen = perspective_of(state, "pc.hero", labels)

    assert not has_provider() and perspective() is PLAIN_SIGHT
    [goblin_seen] = seen.perception.entities
    assert (goblin_seen.handle, goblin_seen.name) == ("goblin", None)
    assert goblin_seen.visible and goblin_seen.facts == ()
    assert goblin_seen.distance is not None
    assert goblin_seen.health is not None
    assert seen.perception.here is not None
    assert seen.known == [] and seen.own == []


def test_plain_sight_numbers_handles_of_one_noun_in_id_order(labels):
    state = goblins("npc.goblin_b")

    seen = perspective_of(state, "pc.hero", labels)

    assert [e.handle for e in seen.perception.entities] == [
        "goblin",
        "goblin_2",
    ]


def test_plain_sight_sees_nothing_in_another_location(labels):
    state = placed((0, 0), (20, 0))
    state.replace(
        state.get("npc.goblin").model_copy(
            update={"relations": {"location": "loc.elsewhere"}}
        )
    )

    seen = perspective_of(state, "pc.hero", labels)

    assert seen.perception.entities == ()


def test_the_knowledge_module_registers_its_queries():
    world = load_world(THORNFIELD)
    ruleset = load_ruleset(ROOT / "content/rulesets" / world.info.ruleset)
    state = initial_state(world)
    translator = Translator(ruleset)

    seen = perspective_of(state, "pc.traveler", translator)

    assert has_provider() and PERSPECTIVES.names() == ["knowledge"]
    assert seen.perception == queries.perceive(state, "pc.traveler", translator)
    assert seen.known == queries.known_facts(state, "pc.traveler")
    assert seen.own == queries.self_knowledge(state, "pc.traveler")


def test_a_second_provider_is_an_error_at_load():
    load_modules(["knowledge"])

    with pytest.raises(SecondProvider, match="at most one"):
        register_perspective("other", PLAIN_SIGHT)
