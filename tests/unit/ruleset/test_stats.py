import pytest

from tabletop_gm.core.entity import Entity
from tabletop_gm.ruleset.content import load_ruleset
from tabletop_gm.ruleset.stats import (
    ability_mod,
    modifier,
    proficiency_bonus,
    skill_bonus,
)
from tests.conftest import ROOT
from tests.unit.ruleset.helpers import ruleset

# The D&D 5e table: score -> modifier.
DND_MODIFIERS = {
    1: -5, 2: -4, 3: -4, 4: -3, 5: -3, 6: -2, 7: -2, 8: -1, 9: -1, 10: 0,
    11: 0, 12: 1, 13: 1, 14: 2, 15: 2, 16: 3, 17: 3, 18: 4, 19: 4, 20: 5,
    21: 5, 22: 6, 23: 6, 24: 7, 25: 7, 26: 8, 27: 8, 28: 9, 29: 9, 30: 10,
}  # fmt: skip


@pytest.mark.parametrize(("score", "expected"), DND_MODIFIERS.items())
def test_modifier_matches_the_dnd_table(score, expected):
    assert modifier(score) == expected


def hero(**attributes: object) -> Entity:
    return Entity.model_validate(
        {
            "id": "pc.hero",
            "kind": "character",
            "name": "hero",
            "attributes": {"str": 15, "dex": 8, **attributes},
            "proficiencies": ["athletics"],
        }
    )


@pytest.mark.parametrize(
    ("levels", "bonus"),
    [
        (range(1, 5), 2),
        (range(5, 9), 3),
        (range(9, 13), 4),
        (range(13, 17), 5),
        (range(17, 21), 6),
    ],
)
def test_proficiency_follows_the_shipped_table(levels, bonus):
    basic = load_ruleset(ROOT / "content/rulesets/basic")
    for level in levels:
        assert proficiency_bonus(hero(level=level), basic) == bonus


def test_level_defaults_to_one():
    assert proficiency_bonus(hero(), ruleset()) == 2


def test_a_level_outside_the_table_is_an_error():
    with pytest.raises(ValueError, match="outside the table"):
        proficiency_bonus(hero(level=21), ruleset())


def test_ability_mod_reads_the_score():
    assert ability_mod(hero(), "str") == 2
    assert ability_mod(hero(), "dex") == -1


def test_skill_bonus_adds_proficiency_only_when_proficient():
    rules = ruleset(
        skills={
            "athletics": {"ability": "str", "opposed_by": "str"},
            "stealth": {"ability": "dex", "opposed_by": "wis"},
        }
    )

    assert skill_bonus(hero(), "athletics", rules) == 2 + 2
    assert skill_bonus(hero(), "stealth", rules) == -1


def test_a_gap_in_the_proficiency_table_fails():
    with pytest.raises(ValueError, match="proficiency table"):
        ruleset(
            proficiency=[
                {"levels": [1, 4], "bonus": 2},
                {"levels": [6, 20], "bonus": 3},
            ]
        )
