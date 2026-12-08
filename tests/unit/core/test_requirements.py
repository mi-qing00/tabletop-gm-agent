import json

import pytest
from pydantic import BaseModel, ConfigDict, TypeAdapter, ValidationError

from tabletop_gm.core.entity import Entity
from tabletop_gm.core.requirements import (
    REQUIREMENT_TYPES,
    Requirement,
    RequirementType,
    evaluate,
    names_in,
    register_requirement,
)
from tabletop_gm.core.state import GameState, UnknownEntity

REQUIREMENT: TypeAdapter[Requirement] = TypeAdapter(Requirement)


def parse(data: object) -> Requirement:
    return REQUIREMENT.validate_python(data)


@pytest.fixture
def state() -> GameState:
    state = GameState()
    for data in (
        {
            "id": "pc.hero",
            "type": "character",
            "name": "hero",
            "inventory": ["item.key"],
            "tags": [{"name": "brave"}],
        },
        {"id": "npc.odo", "type": "character", "name": "Odo"},
        {"id": "item.key", "type": "item", "name": "key"},
        {
            "id": "feat.gate",
            "type": "feature",
            "name": "gate",
            "attributes": {"open": False, "bars": 1},
        },
    ):
        state.add(Entity.model_validate(data))
    return state


GATE_OPEN = {
    "attribute": {"entity": "feat.gate", "name": "open", "equals": True}
}
GATE_SHUT = {
    "attribute": {"entity": "feat.gate", "name": "open", "equals": False}
}
HAS_KEY = {"actor_has": {"item": "item.key"}}
BRAVE = {"has_tag": {"entity": "actor", "tag": "brave"}}
IS_HERO = {"actor_is": {"entity": "pc.hero"}}


@pytest.mark.parametrize(
    ("requirement", "actor", "holds"),
    [
        (GATE_SHUT, "pc.hero", True),
        (GATE_OPEN, "pc.hero", False),
        (HAS_KEY, "pc.hero", True),
        (HAS_KEY, "npc.odo", False),
        (BRAVE, "pc.hero", True),
        (BRAVE, "npc.odo", False),
        (IS_HERO, "pc.hero", True),
        (IS_HERO, "npc.odo", False),
        ({"all": [HAS_KEY, BRAVE]}, "pc.hero", True),
        ({"all": [HAS_KEY, GATE_OPEN]}, "pc.hero", False),
        ({"any": [GATE_OPEN, HAS_KEY]}, "pc.hero", True),
        ({"any": [GATE_OPEN, IS_HERO]}, "npc.odo", False),
        ({"not": GATE_OPEN}, "pc.hero", True),
        ({"not": GATE_SHUT}, "pc.hero", False),
    ],
)
def test_each_requirement_holds_or_fails(state, requirement, actor, holds):
    result = evaluate(parse(requirement), state, actor)

    assert result.holds is holds
    assert (result.failed is None) is holds


def test_a_failed_attribute_names_the_value(state):
    failed = evaluate(parse(GATE_OPEN), state, "pc.hero").failed

    assert failed is not None
    assert failed.type == "attribute"
    assert "feat.gate.open is False, not True" in failed.message


def test_an_integer_never_equals_a_boolean(state):
    bars = {
        "attribute": {"entity": "feat.gate", "name": "bars", "equals": True}
    }

    assert not evaluate(parse(bars), state, "pc.hero").holds


def test_all_reports_its_first_failing_part(state):
    requirement = parse({"all": [HAS_KEY, GATE_OPEN, IS_HERO]})

    failed = evaluate(requirement, state, "npc.odo").failed

    assert failed is not None
    assert failed.type == "actor_has"
    assert failed.requirement == parse(HAS_KEY)


def test_all_reports_the_innermost_part(state):
    requirement = parse({"all": [HAS_KEY, {"all": [BRAVE, GATE_OPEN]}]})

    failed = evaluate(requirement, state, "pc.hero").failed

    assert failed is not None and failed.requirement == parse(GATE_OPEN)


def test_any_reports_that_none_held(state):
    requirement = parse({"any": [GATE_OPEN, IS_HERO]})

    failed = evaluate(requirement, state, "npc.odo").failed

    assert failed is not None
    assert failed.type == "any" and failed.requirement == requirement
    assert "none of 2" in failed.message


def test_not_reports_its_inner_part(state):
    failed = evaluate(parse({"not": GATE_SHUT}), state, "pc.hero").failed

    assert failed is not None
    assert failed.type == "attribute" and failed.requirement == parse(GATE_SHUT)


def test_an_unknown_entity_raises(state):
    missing = {"has_tag": {"entity": "npc.nobody", "tag": "brave"}}

    with pytest.raises(UnknownEntity):
        evaluate(parse(missing), state, "pc.hero")


@pytest.mark.parametrize(
    "data",
    [
        {"atribute": {"entity": "feat.gate", "name": "open", "equals": True}},
        {"actor_has": {"item": "item.key"}, "actor_is": {"entity": "pc.hero"}},
        {"all": []},
        {"actor_has": {"item": "key"}},
        {"actor_has": {"item": "item.key", "count": 2}},
    ],
)
def test_malformed_requirements_fail_to_parse(data):
    with pytest.raises(ValidationError):
        parse(data)


def test_a_requirement_round_trips_through_json():
    requirement = parse(
        {"all": [{"not": GATE_OPEN}, {"any": [HAS_KEY, BRAVE]}]}
    )

    dumped = REQUIREMENT.dump_python(requirement, by_alias=True, mode="json")

    assert parse(json.loads(json.dumps(dumped))) == requirement


def test_names_in_collects_entities_items_and_tags():
    names = names_in(
        parse({"all": [GATE_OPEN, HAS_KEY, {"not": BRAVE}, IS_HERO]})
    )

    assert names.entities == {"feat.gate", "pc.hero"}
    assert names.items == {"item.key"}
    assert names.tags == {"brave"}


class SaysSpec(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    word: str


class Says(RequirementType):
    """Holds when its word is "yes"; a stand-in for a module's type."""

    Spec = SaysSpec

    def failure(self, spec, state, actor):
        assert isinstance(spec, SaysSpec)
        return None if spec.word == "yes" else f"{actor} hears {spec.word}"


@pytest.fixture
def says(monkeypatch):
    monkeypatch.setitem(REQUIREMENT_TYPES._items, "says", Says())


def test_a_registered_requirement_type_parses_evaluates_and_dumps(says, state):
    data = {
        "all": [
            {"has_tag": {"entity": "actor", "tag": "brave"}},
            {"says": {"word": "no"}},
        ]
    }

    requirement = parse(data)
    result = evaluate(requirement, state, "pc.hero")

    assert result.failed.type == "says"
    assert result.failed.message == "pc.hero hears no"
    assert evaluate(parse({"says": {"word": "yes"}}), state, "pc.hero").holds
    assert REQUIREMENT.dump_python(requirement) == data


def test_a_registered_requirement_body_is_validated(says):
    with pytest.raises(ValidationError, match="word"):
        parse({"says": {"wurd": "yes"}})


def test_a_requirement_type_cannot_take_a_built_in_name():
    with pytest.raises(ValueError, match="'not' is built in"):
        register_requirement("not", Says())


def test_within_is_a_core_requirement_needing_no_module():
    # Design: earshot is core, beside distance and sight (ADR 0037
    # amendment); no module registers it.
    placed = GameState()
    for data in (
        {
            "id": "loc.yard",
            "type": "location",
            "name": "yard",
            "size": [60, 10],
        },
        {
            "id": "pc.hero",
            "type": "character",
            "name": "hero",
            "position": [0, 0],
            "relations": {"location": "loc.yard"},
        },
        {
            "id": "npc.odo",
            "type": "character",
            "name": "Odo",
            "position": [30, 0],
            "relations": {"location": "loc.yard"},
        },
    ):
        placed.add(Entity.model_validate(data))

    near = parse({"within": {"of": "npc.odo", "feet": 30}})
    far = parse({"within": {"of": "npc.odo", "feet": 25}})

    assert "within" not in REQUIREMENT_TYPES
    assert evaluate(near, placed, "pc.hero").holds
    failed = evaluate(far, placed, "pc.hero").failed
    assert failed is not None
    assert failed.message == "npc.odo is 30 ft away, beyond 25 ft"
