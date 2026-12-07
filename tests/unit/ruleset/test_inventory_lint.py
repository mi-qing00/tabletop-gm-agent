"""Lint rules for items, inventories, wielding, skills and levels."""

from tabletop_gm.ruleset.lint import problems_in
from tests.unit.ruleset.helpers import character, ruleset, world


def item(item_id: str = "item.sword", **fields: object) -> dict:
    return {
        "id": item_id,
        "type": "item",
        "name": item_id,
        "noun": "thing",
        **fields,
    }


def room(location_id: str = "loc.room") -> dict:
    return {
        "id": location_id,
        "type": "location",
        "noun": "place",
        "name": location_id,
        "size": [20, 20],
    }


def test_an_item_held_once_is_clean():
    hero = character(
        inventory=["item.sword"], relations={"wielding": "item.sword"}
    )

    assert problems_in(ruleset(), world(hero, item())) == []


def test_an_item_on_the_ground_is_clean():
    sword = item(relations={"location": "loc.room"}, position=[5, 5])

    assert problems_in(ruleset(), world(character(), sword, room())) == []


def test_an_item_both_held_and_on_the_ground_is_an_error():
    hero = character(inventory=["item.sword"])
    sword = item(relations={"location": "loc.room"}, position=[5, 5])

    [problem] = problems_in(ruleset(), world(hero, sword, room()))

    assert problem.startswith("item.sword.yaml")
    assert "more than one place" in problem


def test_an_item_in_two_inventories_is_an_error():
    hero = character(inventory=["item.sword"])
    odo = character("npc.odo", inventory=["item.sword"])

    [problem] = problems_in(ruleset(), world(hero, odo, item()))

    assert "more than one place" in problem


def test_an_item_in_no_place_is_an_error():
    [problem] = problems_in(ruleset(), world(character(), item()))

    assert "in no inventory and no location" in problem


def test_an_inventory_entry_must_be_an_item():
    hero = character(inventory=["npc.odo"])
    odo = character("npc.odo")

    [problem] = problems_in(ruleset(), world(hero, odo))

    assert "inventory holds 'npc.odo', which is not an item" in problem


def test_wielding_an_item_not_carried_is_an_error():
    hero = character(relations={"wielding": "item.sword"})
    sword = item(relations={"location": "loc.room"}, position=[5, 5])

    [problem] = problems_in(ruleset(), world(hero, sword, room()))

    assert "wields 'item.sword', which is not in its inventory" in problem


def test_an_unknown_proficiency_is_an_error():
    hero = character(proficiencies=["athletics", "juggling"])

    [problem] = problems_in(ruleset(), world(hero))

    assert "proficiency 'juggling' is not a skill" in problem


def test_a_level_outside_1_to_20_is_an_error():
    found = [
        problems_in(
            ruleset(), world(character(attributes={"str": 10, "level": level}))
        )
        for level in (0, 1, 20, 21)
    ]

    assert [len(problems) for problems in found] == [1, 0, 0, 1]
    assert "outside 1 to 20" in found[0][0]


def test_a_skill_with_an_unknown_ability_is_an_error():
    rules = ruleset(skills={"stealth": {"ability": "dex", "opposed_by": "str"}})

    [problem] = problems_in(rules, world(character()))

    assert "skill 'stealth' uses unknown ability 'dex'" in problem
