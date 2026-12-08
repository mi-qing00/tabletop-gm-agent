"""Locations, layouts and positions in content and the linter (ADR 0031)."""

import pytest
from pydantic import ValidationError

from tabletop_gm.core.entity import Entity
from tabletop_gm.ruleset.content import ContentError
from tabletop_gm.ruleset.lint import LINT_RULES, problems_in
from tabletop_gm.ruleset.stats import speed
from tests.unit.ruleset.helpers import character, ruleset, world

HALL = "loc.hall"
HERO = {"entity": "pc.hero", "at": [5, 5]}
PILLAR = {"template": "tpl.pillar", "at": [15, 15]}


def village() -> dict:
    return {
        "id": "loc.village",
        "type": "location",
        "noun": "place",
        "name": "village",
    }


def hall(*layout: dict, entity_id: str = HALL, **fields: object) -> dict:
    return {
        "id": entity_id,
        "type": "location",
        "noun": "place",
        "name": entity_id,
        "relations": {"parent": "loc.village"},
        "size": [40, 40],
        "layout": list(layout),
        **fields,
    }


def pillar(**fields: object) -> dict:
    return {
        "id": "tpl.pillar",
        "type": "feature",
        "name": "pillar",
        "noun": "pillar",
        "size": [10, 10],
        "blocks": {"movement": True, "sight": True},
        **fields,
    }


def goblin() -> dict:
    return {
        "id": "tpl.goblin",
        "type": "character",
        "name": "goblin",
        "noun": "goblin",
        "controller": "aggressive",
        "menu": [],
        "attributes": {"str": 8},
    }


TEMPLATES = (pillar(), goblin())


def lint(*entities: dict, templates=TEMPLATES) -> list[str]:
    return problems_in(ruleset(), world(*entities, templates=templates))


def test_a_hall_with_a_hero_and_a_pillar_is_clean():
    assert lint(village(), hall(HERO, PILLAR), character()) == []


def test_every_layout_rule_is_registered():
    assert {
        "on_the_grid",
        "location_size",
        "layout_names_exist",
        "placed_once",
        "located_on_a_grid",
        "placed_inside",
        "one_character_per_square",
        "exits_on_the_edge",
        "exits_connected",
        "cover_labels",
    } <= set(LINT_RULES.names())


def test_a_placement_off_the_grid_is_reported():
    [problem] = lint(village(), hall({**HERO, "at": [7, 5]}), character())

    assert problem == (
        "loc.hall.yaml: layout[0] at [7, 5] is not on the 5-ft grid"
    )


def test_a_size_off_the_grid_is_reported():
    [problem] = lint(village(), hall(HERO, size=[42, 40]), character())

    assert problem == "loc.hall.yaml: size [42, 40] is not on the 5-ft grid"


def test_a_template_size_off_the_grid_is_reported():
    [problem] = lint(
        village(), hall(HERO), character(), templates=(pillar(size=[7, 5]),)
    )

    assert problem == (
        "templates/tpl.pillar.yaml: size [7, 5] is not on the 5-ft grid"
    )


def test_a_location_over_300_ft_is_reported():
    [problem] = lint(village(), hall(HERO, size=[305, 40]), character())

    assert problem == (
        "loc.hall.yaml: 'loc.hall' is 305 by 40 ft; at most 300 ft on a side"
    )


@pytest.mark.parametrize(
    ("placement", "message"),
    [
        (
            {"template": "tpl.troll", "at": [0, 0]},
            "loc.hall.yaml: layout[1] names unknown template 'tpl.troll'",
        ),
        (
            {"entity": "npc.ghost", "at": [0, 0]},
            "loc.hall.yaml: layout[1] names unknown entity 'npc.ghost'",
        ),
        (
            {"entity": "loc.village", "at": [0, 0]},
            "loc.hall.yaml: layout[1] places location 'loc.village'",
        ),
        (
            {"template": "tpl.goblin", "at": [0, 0], "size": [10, 10]},
            "only features take a `size`",
        ),
    ],
)
def test_a_placement_naming_nothing_placeable_is_reported(placement, message):
    problems = lint(village(), hall(HERO, placement), character())

    assert any(message in problem for problem in problems), problems


def test_a_copy_id_already_taken_fails_naming_the_location_file():
    taken = {"template": "tpl.goblin", "at": [0, 0], "id": "pc.hero"}

    with pytest.raises(ContentError, match=r"loc\.hall\.yaml: layout\[1\] id"):
        lint(village(), hall(HERO, taken), character())


def test_two_placements_sharing_an_id_fail():
    boss = {"template": "tpl.goblin", "at": [0, 0], "id": "npc.boss"}

    twice = hall(HERO, boss, {**boss, "at": [10, 0]})

    with pytest.raises(ContentError, match=r"'npc\.boss' is already taken"):
        lint(village(), twice, character())


def test_a_template_inventory_naming_an_unknown_template_is_reported():
    armed = {**goblin(), "inventory": ["tpl.axe"]}

    [problem] = lint(
        village(), hall(HERO), character(), templates=(pillar(), armed)
    )

    assert problem == (
        "templates/tpl.goblin.yaml: inventory names unknown template 'tpl.axe'"
    )


def test_a_unique_entity_placed_twice_is_reported():
    yard = hall({**HERO, "at": [0, 0]}, entity_id="loc.yard")

    [problem] = lint(village(), hall(HERO), yard, character())

    assert problem == (
        "loc.yard.yaml: 'pc.hero' is already placed by loc.hall.yaml"
    )


def test_a_character_in_a_location_without_a_size_is_reported():
    hero = character(relations={"location": "loc.village"})

    [problem] = lint(village(), hero)

    assert problem == (
        "loc.village.yaml: 'loc.village' has character 'pc.hero' in it, so "
        "it needs a `size`"
    )


def test_something_in_a_sized_location_but_not_placed_is_reported():
    hero = character(relations={"location": HALL})

    [problem] = lint(village(), hall(), hero)

    assert problem == (
        "pc.hero.yaml: 'pc.hero' is in 'loc.hall' but not placed in its layout"
    )


@pytest.mark.parametrize(
    ("at", "message"),
    [
        ([40, 5], "'pc.hero' at [40, 5] lies outside the location's size"),
        ([15, 20], "'pc.hero' at [15, 20] is on a square blocked by"),
    ],
)
def test_a_badly_placed_character_is_reported(at, message):
    [problem] = lint(village(), hall({**HERO, "at": at}, PILLAR), character())

    # The bad `at` is in the hall's layout, so the hall's file is named.
    assert problem.startswith(f"loc.hall.yaml: {message}")


def test_a_feature_footprint_past_the_edge_is_reported():
    [problem] = lint(
        village(), hall(HERO, {**PILLAR, "at": [35, 35]}), character()
    )

    assert "'feat.pillar_1' at [35, 35] lies outside" in problem
    assert problem.startswith("loc.hall.yaml")


def test_an_open_door_does_not_block_its_doorway():
    door = pillar(
        id="tpl.door",
        size=[5, 5],
        attributes={"open": True},
        blocks_while={
            "attribute": {"entity": "self", "name": "open", "equals": False}
        },
    )
    layout = hall(
        {**HERO, "at": [15, 15]},
        {"template": "tpl.door", "at": [15, 15], "id": "feat.door"},
    )
    door["blocks_while"]["attribute"]["entity"] = "feat.door"

    assert lint(village(), layout, character(), templates=(door,)) == []


def test_two_characters_on_one_square_are_reported():
    goblin_there = {"template": "tpl.goblin", "at": [5, 5]}

    [problem] = lint(village(), hall(HERO, goblin_there), character())

    assert problem == (
        "loc.hall.yaml: 'npc.goblin_1' shares square [5, 5] with 'pc.hero'"
    )


def two_rooms(hall_exit: dict, yard_exit: dict, *walls: dict) -> list[dict]:
    return [
        village(),
        hall(HERO, *walls, exits={"east": {"to": "loc.yard", **hall_exit}}),
        hall(entity_id="loc.yard", exits={"west": {"to": HALL, **yard_exit}}),
        character(),
    ]


def test_an_exit_without_a_square_is_reported():
    [problem] = lint(*two_rooms({}, {"at": [0, 20]}))

    assert problem.startswith("loc.hall.yaml: exit 'east' needs `at`")


def test_an_exit_away_from_the_edge_is_reported():
    [problem] = lint(*two_rooms({"at": [20, 20]}, {"at": [0, 20]}))

    assert problem == (
        "loc.hall.yaml: exit 'east' at [20, 20] is not on the edge of the "
        "location's size"
    )


WALL = {
    "id": "tpl.wall",
    "type": "feature",
    "name": "wall",
    "noun": "wall",
    "size": [5, 5],
    "blocks": {"movement": True, "sight": True},
}


def test_an_exit_cut_off_by_a_wall_is_reported():
    wall = {"template": "tpl.wall", "at": [20, 0], "size": [5, 40]}
    exits = {
        "west": {"to": "loc.yard", "at": [0, 20]},
        "east": {"to": "loc.yard", "at": [35, 20]},
    }
    back = {d: {**e, "to": HALL} for d, e in exits.items()}
    rooms = [
        village(),
        hall(HERO, wall, exits=exits),
        hall(entity_id="loc.yard", exits=back),
        character(),
    ]

    [problem] = lint(*rooms, templates=(WALL,))

    assert problem == (
        "loc.hall.yaml: exit 'east' at [35, 20] cannot be reached from "
        "exit 'west'"
    )


def test_a_diagonal_gap_between_two_walls_is_not_a_way_through():
    # Two walls meet only at a corner: stepping diagonally between them
    # would cut both corners (ADR 0029).
    north = {"template": "tpl.wall", "at": [0, 0], "size": [20, 20]}
    south = {"template": "tpl.wall", "at": [20, 20], "size": [20, 20]}
    exits = {
        "north": {"to": "loc.yard", "at": [20, 0]},
        "south": {"to": "loc.yard", "at": [15, 35]},
    }
    back = {d: {**e, "to": HALL} for d, e in exits.items()}
    rooms = [
        village(),
        hall({**HERO, "at": [35, 5]}, north, south, exits=exits),
        hall(entity_id="loc.yard", exits=back),
        character(),
    ]

    assert lint(*rooms, templates=(WALL,)) == [
        "loc.hall.yaml: exit 'south' at [15, 35] cannot be reached from "
        "exit 'north'"
    ]


@pytest.mark.parametrize(
    ("fields", "message"),
    [
        ({"type": "location", "position": [0, 0]}, "a size, not a position"),
        (
            {"type": "item", "layout": [{"entity": "x.z", "at": [0, 0]}]},
            "only locations have a layout",
        ),
        (
            {"type": "location", "layout": [{"entity": "x.z", "at": [0, 0]}]},
            "needs a size",
        ),
        ({"type": "character", "size": [5, 5]}, "occupy one square"),
        ({"type": "item", "cover": "half"}, "only features have `cover`"),
        ({"type": "location", "size": [0, 5]}, "width and depth"),
    ],
)
def test_geometry_must_fit_the_type(fields, message):
    with pytest.raises(ValidationError, match=message):
        Entity.model_validate({"id": "x.y", "name": "y", **fields})


@pytest.mark.parametrize(
    ("placement", "message"),
    [
        ({"at": [0, 0]}, "a `template` or an `entity`"),
        (
            {"entity": "npc.odo", "at": [0, 0], "id": "npc.odo2"},
            "for template copies",
        ),
    ],
)
def test_a_placement_must_name_one_source(placement, message):
    with pytest.raises(ValidationError, match=message):
        Entity.model_validate(hall(placement))


def test_speed_comes_from_the_ruleset_unless_the_character_sets_it():
    hero = Entity.model_validate(character())
    quick = hero.with_attributes(speed=40)

    assert speed(hero, ruleset()) == 30
    assert speed(quick, ruleset()) == 40


def test_a_cover_missing_from_the_cover_set_is_reported():
    cover = {
        "type": "category",
        "labels": {
            "none": {"description": "n", "modifier": 0},
            "half": {"description": "h", "modifier": 2},
        },
    }
    crate = pillar(cover="three_quarters", blocks=None)
    rules = ruleset(labels={"cover": cover})

    [problem] = problems_in(
        rules, world(village(), hall(HERO), character(), templates=(crate,))
    )

    assert problem == (
        "templates/tpl.pillar.yaml: cover 'three_quarters' is not a label in "
        "the ruleset's 'cover' set ['none', 'half']"
    )
