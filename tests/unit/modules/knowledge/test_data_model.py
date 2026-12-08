"""T3: knowledge's data model, content and lint (ADR 0037)."""

import shutil
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from tabletop_gm.modules.knowledge import MODULE
from tabletop_gm.modules.knowledge.model import (
    Disclosure,
    InspectRule,
    KnowledgeFields,
    facts_by_ref,
    knowledge_of,
    knows_rule,
    rules_by_ref,
)
from tabletop_gm.ruleset.content import (
    ContentError,
    initial_state,
    load_ruleset,
    load_world,
    route_module_fields,
)
from tabletop_gm.ruleset.formula import Bindings, evaluate
from tabletop_gm.ruleset.lint import problems_in
from tabletop_gm.ruleset.manifest import declared_keys
from tabletop_gm.ruleset.translate import Translator
from tests.conftest import ROOT
from tests.unit.ruleset.helpers import character, ruleset, world

THORNFIELD = ROOT / "content/worlds/thornfield"
KEYS = declared_keys([MODULE])
DIFFICULTY = {
    "type": "choice",
    "labels": {"hard": {"description": "hard", "modifier": 20}},
}


def flat(data: dict[str, Any]) -> dict[str, Any]:
    """Routes knowledge's flat fields as the loader does (ADR 0038)."""
    return route_module_fields(data, KEYS, Path(f"{data['id']}.yaml"))


def rules():
    base = ruleset()
    return ruleset(
        modules=["knowledge"],
        labels={
            **{n: s.model_dump() for n, s in base.labels.items()},
            "difficulty": DIFFICULTY,
        },
    )


def lint(*entities: dict[str, Any]) -> list[str]:
    """Lints a world of the player and `entities`."""
    return problems_in(rules(), world(character(), *map(flat, entities)))


def odo(**fields: Any) -> dict[str, Any]:
    return character(
        "npc.odo", controller="gm_agent", menu=[], persona="odo.md", **fields
    )


LOOK = {"id": "look", "text": "a wiry trader", "reveal": "sight"}


def test_every_reveal_rule_parses():
    fields = KnowledgeFields.model_validate(
        {
            "facts": [
                {**LOOK, "reveal": rule, "id": f"f{n}"}
                for n, rule in enumerate(
                    [
                        "sight",
                        "told",
                        "read",
                        "never",
                        {"inspect": {"skill": "insight", "difficulty": "hard"}},
                    ]
                )
            ],
            "disclose": {
                "price": "told",
                "weight": {"reveal": "sight", "known_by": ["npc.odo"]},
            },
        }
    )

    assert isinstance(fields.facts[4].reveal, InspectRule)
    assert fields.disclose["price"] == Disclosure(reveal="told")
    assert fields.disclose["weight"].known_by == ("npc.odo",)


@pytest.mark.parametrize(
    "fact",
    [
        {**LOOK, "id": "odo.look"},
        {**LOOK, "reveal": "smell"},
        {**LOOK, "reveal": {"inspect": {"skill": "insight"}}},
    ],
)
def test_a_malformed_fact_fails_to_load(fact):
    with pytest.raises(ValidationError):
        KnowledgeFields.model_validate({"facts": [fact]})


def test_a_fact_id_used_twice_on_one_entity_fails_naming_the_file(tmp_path):
    content = tmp_path / "content"
    shutil.copytree(ROOT / "content", content)
    odo_file = content / "worlds/thornfield/entities/odo.yaml"
    odo_file.write_text(
        odo_file.read_text().replace("{id: stall,", "{id: look,")
    )

    with pytest.raises(ContentError, match=r"(?s)odo\.yaml.*'look'.*twice"):
        load_world(content / "worlds/thornfield")


def test_a_fact_named_like_a_disclosed_attribute_fails_lint():
    entity = odo(
        attributes={"str": 10, "price": 3},
        facts=[{**LOOK, "id": "price"}],
        disclose={"price": "told"},
    )

    [problem] = lint(entity)

    assert problem == (
        "npc.odo.yaml: fact 'price' has the name of a disclosed attribute"
    )


def test_known_by_must_name_a_character():
    [problem] = lint(odo(facts=[{**LOOK, "known_by": ["npc.ghost"]}]))

    assert problem == (
        "npc.odo.yaml: 'npc.odo.look' is known by 'npc.ghost', which is no "
        "character"
    )


def test_disclose_must_name_an_existing_attribute():
    [problem] = lint(odo(disclose={"price": "told"}))

    assert problem == (
        "npc.odo.yaml: discloses 'price', which 'npc.odo' does not have"
    )


def test_inspect_must_name_a_skill_and_a_difficulty_label():
    inspect = {"inspect": {"skill": "juggling", "difficulty": "trivial"}}

    problems = lint(odo(facts=[{**LOOK, "reveal": inspect}]))

    assert problems == [
        "npc.odo.yaml: 'npc.odo.look' is inspected with 'juggling', which "
        "is no skill",
        "npc.odo.yaml: 'npc.odo.look' has difficulty 'trivial', which is "
        "not a label of 'difficulty' ['hard']",
    ]


def test_a_valid_inspect_rule_is_clean():
    inspect = {"inspect": {"skill": "athletics", "difficulty": "hard"}}

    assert lint(odo(facts=[{**LOOK, "reveal": inspect}])) == []


def test_every_character_item_and_feature_needs_a_noun():
    sword = {"id": "item.sword", "type": "item", "name": "a sword"}
    no_noun = {k: v for k, v in odo().items() if k != "noun"}

    problems = [p for p in lint(no_noun, sword) if "`noun`" in p]

    assert [p.split(" needs")[0] for p in problems] == [
        "npc.odo.yaml: character 'npc.odo'",
        "item.sword.yaml: item 'item.sword'",
    ]


def test_knowledge_lint_skips_a_ruleset_without_the_module():
    entity = flat(odo(disclose={"price": "told"}))

    assert problems_in(ruleset(), world(character(), entity)) == []


GOBLIN = {
    "id": "tpl.goblin",
    "type": "character",
    "name": "goblin",
    "noun": "goblin",
    "controller": "aggressive",
    "menu": [],
    "attributes": {"str": 10},
    "facts": [{"id": "look", "text": "a scrawny goblin", "reveal": "sight"}],
}
HALL = {
    "id": "loc.hall",
    "type": "location",
    "noun": "place",
    "name": "hall",
    "size": [40, 40],
    "layout": [
        {"template": "tpl.goblin", "at": [5, 5]},
        {"template": "tpl.goblin", "at": [10, 5]},
    ],
}


def test_two_goblins_from_one_template_get_distinct_fact_refs():
    built = world(character(), HALL, templates=(flat(GOBLIN),))

    refs = facts_by_ref(initial_state(built))

    assert {"npc.goblin_1.look", "npc.goblin_2.look"} <= refs.keys()


def write_facts(world_dir: Path, name: str, text: str) -> None:
    folder = world_dir / "facts"
    folder.mkdir(exist_ok=True)
    (folder / name).write_text(text)


@pytest.fixture
def thornfield(tmp_path: Path) -> Path:
    shutil.copytree(ROOT / "content", tmp_path / "content")
    return tmp_path / "content/worlds/thornfield"


CLUE = '- {id: clue.tracks, text: "small muddy footprints", reveal: sight}\n'


def test_standalone_facts_load_into_knowledges_state(thornfield):
    write_facts(thornfield, "clues.yaml", CLUE)

    state = initial_state(load_world(thornfield))

    assert facts_by_ref(state)["clue.tracks"].text == "small muddy footprints"


def test_a_standalone_fact_defined_twice_fails_naming_the_file(thornfield):
    write_facts(thornfield, "a.yaml", CLUE)
    write_facts(thornfield, "b.yaml", CLUE)

    with pytest.raises(ContentError, match=r"b\.yaml: fact 'clue\.tracks'"):
        load_world(thornfield)


def test_a_standalone_fact_with_an_entitys_ref_fails_lint(thornfield):
    write_facts(
        thornfield, "clues.yaml", CLUE.replace("clue.tracks", "npc.odo.look")
    )
    loaded = load_world(thornfield)
    basic = load_ruleset(thornfield.parent.parent / "rulesets/basic")

    problems = problems_in(basic, loaded)

    assert problems == [
        f"{thornfield}/facts/clues.yaml: standalone fact 'npc.odo.look' has "
        f"the reference of something in {thornfield}/entities/odo.yaml"
    ]


def test_the_shipped_world_has_odos_facts_and_the_swords_price():
    state = initial_state(load_world(THORNFIELD))
    odo = knowledge_of(state.get("npc.odo"))
    sword = knowledge_of(state.get("item.sword"))

    assert state.get("npc.odo").noun == "trader"
    assert [f.id for f in odo.facts] == [
        "look",
        "stall",
        "manner",
        "raids",
        "lair",
    ]
    assert odo.disclose["name"] == Disclosure(reveal="told")
    assert sword.disclose["price"] == Disclosure(
        reveal="told", known_by=("npc.odo",)
    )


def test_odo_knows_his_own_facts_and_the_traveler_none_of_them():
    state = initial_state(load_world(THORNFIELD))
    odos = {
        ref: rule
        for ref, (owner, rule) in rules_by_ref(state).items()
        if owner == "npc.odo"
    }

    assert all(not rule.known_by for rule in odos.values())
    assert all(knows_rule("npc.odo", "npc.odo", r) for r in odos.values())
    assert not any(
        knows_rule("pc.traveler", "npc.odo", r) for r in odos.values()
    )


def test_the_sword_and_odo_keep_nothing_learnable_in_notes():
    state = initial_state(load_world(THORNFIELD))

    assert state.get("npc.odo").notes == ()
    assert state.get("item.sword").notes == ()


def test_listing_the_entity_itself_in_known_by_fails_lint():
    [problem] = lint(odo(facts=[{**LOOK, "known_by": ["npc.odo"]}]))

    assert problem == (
        "npc.odo.yaml: 'npc.odo.look' lists 'npc.odo' in known_by; an "
        "entity knows its own facts already"
    )


def test_a_disclosed_name_is_not_a_missing_attribute():
    assert lint(odo(disclose={"name": "told"})) == []


def test_an_inspect_dc_for_hard_is_20():
    basic = load_ruleset(ROOT / "content/rulesets/basic")
    assert basic.difficulty is not None and basic.difficulty.inspect
    actor = initial_state(load_world(THORNFIELD)).get("pc.traveler")

    total = evaluate(
        basic.difficulty.inspect,
        Bindings(actor=actor, inputs={"difficulty": "hard"}),
        basic,
        Translator(basic),
    )

    assert total.value == 20
