import shutil

import pytest
from pydantic import ValidationError

from tabletop_gm.core.entity import LOCATION
from tabletop_gm.effects.commands import instantiate
from tabletop_gm.engine import Engine
from tabletop_gm.ruleset.commands import (
    BindingFailed,
    CommandFile,
    HolderOf,
    addressee,
    bind,
)
from tabletop_gm.ruleset.content import ContentError, load_ruleset
from tabletop_gm.ruleset.lint import check_command_bindings
from tests.conftest import ROOT
from tests.unit.effects.helpers import entity, make_state
from tests.unit.ruleset.helpers import character, world

SQUARE = {LOCATION: "loc.square"}

BUY = CommandFile.model_validate(
    {
        "name": "buy",
        "description": "buy",
        "cost": "action",
        "params": {"actor": "character", "item": "item"},
        "tree": {
            "type": "sequence",
            "steps": [
                {
                    "type": "effect",
                    "effect": "pay",
                    "params": {
                        "payer": {"param": "actor"},
                        "payee": {"holder_of": {"param": "item"}},
                        "amount": {"param": "item", "attribute": "price"},
                    },
                },
                {
                    "type": "effect",
                    "effect": "transfer",
                    "params": {
                        "item": {"param": "item"},
                        "to": {"param": "actor"},
                    },
                },
            ],
        },
    }
)


def state(coins: int = 10):
    return make_state(
        entity("loc.square", "location"),
        entity(
            "pc.hero",
            attributes={"coins": coins},
            relations={**SQUARE, "wielding": "item.club"},
        ),
        entity(
            "npc.odo",
            attributes={"coins": 0},
            inventory=["item.sword"],
            relations=SQUARE,
        ),
        entity("item.sword", "item", attributes={"price": 10}),
        entity("item.club", "item", relations=SQUARE),
    )


def test_bindings_take_parameters_attributes_and_holders():
    bound = bind(BUY, {"actor": "pc.hero", "item": "item.sword"}, state())

    assert bound["steps"][0]["params"] == {
        "payer": "pc.hero",
        "payee": "npc.odo",
        "amount": 10,
    }
    assert bound["steps"][1]["params"] == {
        "item": "item.sword",
        "to": "pc.hero",
    }


def test_a_relation_binding_reads_the_relation():
    wielding = CommandFile.model_validate(
        {
            "name": "show",
            "description": "show",
            "cost": "free",
            "params": {"actor": "character"},
            "tree": {
                "type": "effect",
                "effect": "wield",
                "params": {"item": {"param": "actor", "relation": "wielding"}},
            },
        }
    )

    bound = bind(wielding, {"actor": "pc.hero"}, state())

    assert bound["params"]["item"] == "item.club"


@pytest.mark.parametrize(
    ("args", "reason"),
    [
        ({"item": "npc.odo"}, "wrong_type"),
        ({"item": "item.ghost"}, "unknown_entity"),
        ({}, "missing_argument"),
        ({"item": "item.sword", "price": "3"}, "unknown_argument"),
        ({"item": "item.club"}, "not_held"),
    ],
)
def test_bad_arguments_are_refused_before_anything_runs(args, reason):
    with pytest.raises(BindingFailed) as failed:
        instantiate(BUY, {"actor": "pc.hero", **args}, state())

    assert failed.value.reason == reason


def test_a_missing_attribute_is_unbound():
    test_state = state()
    test_state.replace(
        test_state.get("item.sword").model_copy(update={"attributes": {}})
    )

    with pytest.raises(BindingFailed) as failed:
        instantiate(BUY, {"actor": "pc.hero", "item": "item.sword"}, test_state)

    assert failed.value.reason == "unbound"


def command(tree: dict, **fields) -> dict:
    return {
        "name": "poke",
        "description": "poke",
        "cost": "action",
        "params": {"actor": "character"},
        "tree": tree,
        **fields,
    }


@pytest.mark.parametrize(
    "data",
    [
        command(
            {
                "type": "effect",
                "effect": "damage",
                "params": {"target": {"param": "actor", "atribute": "hp"}},
            }
        ),
        command(
            {
                "type": "effect",
                "effect": "damage",
                "params": {
                    "target": {
                        "param": "actor",
                        "attribute": "a",
                        "relation": "r",
                    }
                },
            }
        ),
        command(
            {
                "type": "effect",
                "effect": "damage",
                "params": {"target": {"holder_of": "item"}},
            }
        ),
        command({"type": "sequence", "steps": []}, params={"who": "character"}),
        command({"type": "sequence", "steps": []}, cost="bonus"),
    ],
)
def test_malformed_commands_fail_to_load(data):
    with pytest.raises(ValidationError):
        CommandFile.model_validate(data)


def ruleset_with_command(tmp_path, text: str):
    folder = tmp_path / "basic"
    shutil.copytree(ROOT / "content/rulesets/basic", folder)
    (folder / "commands/poke.yaml").write_text(text)
    return folder


POKE = """
name: poke
description: poke someone
cost: action
params: {actor: character}
tree:
  type: effect
  effect: damage
  params: {target: {param: victim}, amount: 1}
"""


def test_a_binding_naming_an_undeclared_parameter_fails_lint(tmp_path):
    rules = load_ruleset(ruleset_with_command(tmp_path, POKE))

    [problem] = check_command_bindings(rules, world(character()))

    assert "poke.yaml" in problem
    assert "parameter 'victim', which 'poke' does not declare" in problem


def test_a_badly_named_attribute_fails_lint(tmp_path):
    text = POKE.replace(
        "{param: victim}", "{param: actor, attribute: Hit-Points}"
    )
    rules = load_ruleset(ruleset_with_command(tmp_path, text))

    [problem] = check_command_bindings(rules, world(character()))

    assert "'Hit-Points', which is not a valid attribute" in problem


def test_a_misspelt_binding_fails_at_load_naming_the_file(tmp_path):
    folder = ruleset_with_command(
        tmp_path, POKE.replace("{param: victim}", "{parm: actor}")
    )

    with pytest.raises(ContentError, match=r"poke\.yaml"):
        load_ruleset(folder)


def test_two_commands_with_one_name_fail_at_load(tmp_path):
    folder = ruleset_with_command(
        tmp_path, POKE.replace("name: poke", "name: walk")
    )

    with pytest.raises(ContentError, match="already defined"):
        load_ruleset(folder)


REQUIRES = """
requires:
  - requirement: {knows: {subject: {param: victim}, attribute: price}}
    refused_as: price_unknown
"""


def test_a_requirement_binding_naming_an_undeclared_parameter_fails_lint(
    tmp_path,
):
    text = POKE.replace("{param: victim}", "{param: actor}") + REQUIRES
    rules = load_ruleset(ruleset_with_command(tmp_path, text))

    [problem] = check_command_bindings(rules, world(character()))

    assert "parameter 'victim', which 'poke' does not declare" in problem


def test_a_misspelt_requirement_binding_fails_lint_and_the_engine(tmp_path):
    text = POKE.replace("{param: victim}", "{param: actor}") + (
        REQUIRES.replace("{param: victim}", "{parm: actor}")
    )
    rules = load_ruleset(ruleset_with_command(tmp_path, text))

    [problem] = check_command_bindings(rules, world(character()))

    assert "poke.yaml: 'poke' requires" in problem
    with pytest.raises(ValueError, match=r"poke\.yaml"):
        Engine(rules, world(character()))


def test_a_command_addresses_its_target_unless_it_names_someone():
    talk = CommandFile.model_validate(
        command(
            {"type": "sequence", "steps": []},
            params={"actor": "character", "target": "character"},
        )
    )
    args = {"actor": "pc.hero", "item": "item.sword"}

    target = {"actor": "pc.hero", "target": "npc.odo"}
    assert addressee(talk, target, state()) == "npc.odo"
    assert addressee(BUY, args, state()) is None
    selling = BUY.model_copy(
        update={
            "addresses": HolderOf.model_validate(
                {"holder_of": {"param": "item"}}
            )
        }
    )
    assert addressee(selling, args, state()) == "npc.odo"
