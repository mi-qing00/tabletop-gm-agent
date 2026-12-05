from pydantic import TypeAdapter

from tabletop_gm.core.conditions import Condition
from tabletop_gm.ruleset.lint import condition_problems
from tests.unit.ruleset.helpers import character, ruleset, world

CONDITION: TypeAdapter[Condition] = TypeAdapter(Condition)
WHERE = "gate_road.yaml: exit 'east'"


def problems(data: object) -> list[str]:
    key = {"id": "item.key", "kind": "item", "name": "key"}
    return condition_problems(
        CONDITION.validate_python(data),
        WHERE,
        ruleset(),
        world(character(), key),
    )


def test_known_names_have_no_problems():
    condition = {
        "all": [
            {"has_tag": {"entity": "actor", "tag": "protected"}},
            {"actor_has": {"item": "item.key"}},
            {"actor_is": {"entity": "pc.hero"}},
        ]
    }

    assert problems(condition) == []


def test_an_unknown_entity_names_the_file():
    condition = {
        "not": {
            "attribute": {"entity": "feat.gate", "name": "open", "equals": True}
        }
    }

    [problem] = problems(condition)

    assert problem.startswith("gate_road.yaml")
    assert "unknown entity 'feat.gate'" in problem


def test_an_unknown_item_is_reported():
    [problem] = problems({"any": [{"actor_has": {"item": "item.lamp"}}]})

    assert "unknown item 'item.lamp'" in problem


def test_an_item_condition_naming_a_character_is_reported():
    [problem] = problems({"actor_has": {"item": "pc.hero"}})

    assert "unknown item 'pc.hero'" in problem


def test_an_unknown_tag_is_reported():
    [problem] = problems({"has_tag": {"entity": "pc.hero", "tag": "protectd"}})

    assert "tag 'protectd'" in problem
