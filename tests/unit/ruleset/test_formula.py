import itertools
import shutil

import pytest
from pydantic import TypeAdapter, ValidationError

from tabletop_gm.core.entity import Entity
from tabletop_gm.core.resolution import Total, WorkingLine
from tabletop_gm.ruleset.content import ContentError, load_ruleset
from tabletop_gm.ruleset.formula import (
    Bindings,
    Difficulty,
    FormulaError,
    Term,
    evaluate,
)
from tabletop_gm.ruleset.translate import Translator
from tests.conftest import ROOT
from tests.unit.ruleset.helpers import ruleset

TERMS: TypeAdapter[list[Term]] = TypeAdapter(list[Term])
RULES = ruleset(
    skills={"persuasion": {"ability": "str", "opposed_by": "str"}},
    labels={
        "circumstance": {
            "kind": "choice",
            "labels": {
                "favourable": {"description": "f", "modifier": -5},
                "desperate": {"description": "d", "modifier": 5},
            }
        },
        "attitude": {
            "kind": "choice",
            "labels": {"hostile": {"description": "h", "modifier": 5}}
        },
    },
)
TRANSLATOR = Translator(RULES)


def creature(entity_id: str, strength: int, **fields: object) -> Entity:
    return Entity.model_validate(
        {
            "id": entity_id,
            "kind": "character",
            "name": entity_id,
            "attributes": {"str": strength, "attitude": "hostile", "level": 5},
            **fields,
        }
    )


HERO = creature("pc.hero", 16, proficiencies=["persuasion"])
GOBLIN = creature("npc.goblin", 8)
BINDINGS = Bindings(
    actor=HERO,
    target=GOBLIN,
    inputs={"circumstance": "desperate", "ability": "str"},
)


def total(terms: list[object], bindings: Bindings = BINDINGS) -> Total:
    return evaluate(TERMS.validate_python(terms), bindings, RULES, TRANSLATOR)


@pytest.mark.parametrize(
    ("term", "value", "label"),
    [
        ({"const": 10}, 10, "const"),
        (
            {"ability_mod": {"of": "actor", "ability": "str"}},
            3,
            "str mod (actor)",
        ),
        (
            {"ability_mod": {"of": "target", "ability": {"input": "ability"}}},
            -1,
            "str mod (target)",
        ),
        (
            {"skill_bonus": {"of": "actor", "skill": "persuasion"}},
            3 + 3,
            "persuasion (actor)",
        ),
        (
            {"skill_bonus": {"of": "target", "skill": "persuasion"}},
            -1,
            "persuasion (target)",
        ),
        ({"proficiency": {"of": "actor"}}, 3, "proficiency (actor)"),
        (
            {
                "table": {
                    "set": "circumstance",
                    "key": {"input": "circumstance"},
                }
            },
            5,
            "circumstance desperate",
        ),
        (
            {
                "table": {
                    "set": "attitude",
                    "key": {"of": "target", "attribute": "attitude"},
                }
            },
            5,
            "attitude hostile (target)",
        ),
    ],
)
def test_each_term_type(term, value, label):
    result = total([term])

    assert result.value == value
    assert result.working == (WorkingLine(term=label, value=value),)


ALL_TERMS = [
    {"const": 10},
    {"ability_mod": {"of": "target", "ability": "str"}},
    {"skill_bonus": {"of": "actor", "skill": "persuasion"}},
    {"proficiency": {"of": "actor"}},
    {"table": {"set": "circumstance", "key": {"input": "circumstance"}}},
]


@pytest.mark.parametrize("terms", list(itertools.permutations(ALL_TERMS, 3)))
def test_the_working_always_sums_to_the_total(terms):
    result = total(list(terms))

    assert sum(line.value for line in result.working) == result.value
    assert len(result.working) == 3


def test_a_total_whose_working_disagrees_is_rejected():
    with pytest.raises(ValidationError, match="working sums to 3"):
        Total(value=4, working=(WorkingLine(term="const", value=3),))


@pytest.mark.parametrize(
    "terms",
    [
        [{"constant": 10}],
        [{"const": 10, "table": {}}],
        [{"ability_mod": {"of": "bystander", "ability": "str"}}],
        [],
    ],
)
def test_malformed_formulas_fail_to_parse(terms):
    with pytest.raises(ValidationError):
        Difficulty.model_validate(
            {"opposed": terms, "unopposed": [{"const": 1}]}
        )


def test_reading_a_missing_target_or_input_is_an_error():
    with pytest.raises(FormulaError, match="target"):
        total([{"proficiency": {"of": "target"}}], Bindings(actor=HERO))
    with pytest.raises(FormulaError, match="input 'circumstance'"):
        total(
            [
                {
                    "table": {
                        "set": "circumstance",
                        "key": {"input": "circumstance"},
                    }
                }
            ],
            Bindings(actor=HERO),
        )


def test_an_unknown_term_type_fails_at_load_naming_the_file(tmp_path):
    folder = tmp_path / "basic"
    shutil.copytree(ROOT / "content/rulesets/basic", folder)
    difficulty = folder / "difficulty.yaml"
    difficulty.write_text(
        difficulty.read_text().replace("- const: 15", "- constant: 15")
    )

    with pytest.raises(ContentError, match=r"difficulty\.yaml"):
        load_ruleset(folder)
