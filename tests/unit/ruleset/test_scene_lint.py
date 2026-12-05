"""Sites, scenes and positions in content and in the linter (ADR 0028)."""

import pytest
from pydantic import ValidationError

from tabletop_gm.core.entity import Entity
from tabletop_gm.ruleset.lint import LINT_RULES, problems_in
from tabletop_gm.ruleset.stats import speed
from tests.unit.ruleset.helpers import character, ruleset, world

HALL = "loc.hall"


def site() -> dict:
    return {"id": "loc.village", "kind": "location", "name": "village"}


def scene(entity_id: str = HALL, **fields: object) -> dict:
    return {
        "id": entity_id,
        "kind": "location",
        "name": entity_id,
        "relations": {"parent": "loc.village"},
        "area": [[0, 0, 40, 40]],
        **fields,
    }


def placed(entity_id: str = "pc.hero", at=(5, 5), **fields: object) -> dict:
    return character(
        entity_id,
        relations={"location": HALL},
        position=list(at),
        **fields,
    )


def pillar(**fields: object) -> dict:
    return {
        "id": "feat.pillar",
        "kind": "feature",
        "name": "pillar",
        "relations": {"location": HALL},
        "footprint": [15, 15, 10, 10],
        "blocks": {"movement": True, "sight": True},
        **fields,
    }


def lint(*entities: dict) -> list[str]:
    return problems_in(ruleset(), world(*entities))


def test_a_site_with_a_placed_scene_is_clean():
    assert lint(site(), scene(), placed(), pillar()) == []


def test_every_scene_rule_is_registered():
    assert {
        "on_the_grid",
        "scene_size",
        "sites_have_no_geometry",
        "scenes_have_area",
        "placed_in_scene",
        "one_creature_per_square",
        "exits_on_the_edge",
        "exits_connected",
        "cover_labels",
    } <= set(LINT_RULES.names())


def test_a_position_off_the_grid_is_reported():
    [problem] = lint(site(), scene(), placed(at=(7, 5)))

    assert problem.startswith("pc.hero.yaml: position [7, 5]")
    assert "not on the 5-ft grid" in problem


def test_an_area_off_the_grid_is_reported():
    [problem] = lint(site(), scene(area=[[0, 0, 42, 40]]), placed())

    assert problem.startswith("loc.hall.yaml: area [0, 0, 42, 40]")


def test_a_scene_over_300_ft_is_reported():
    big = scene(area=[[0, 0, 200, 40], [200, 0, 105, 40]])

    [problem] = lint(site(), big, placed())

    assert problem.startswith("loc.hall.yaml: scene is 305 by 40 ft")


def test_a_site_with_an_area_is_reported():
    village = {**site(), "area": [[0, 0, 20, 20]]}

    [problem] = lint(village, scene(), placed())

    assert problem.startswith("loc.village.yaml: 'loc.village' is a site")


def test_something_placed_in_a_site_is_reported():
    hero = character(relations={"location": "loc.village"})

    [problem] = lint(site(), scene(), hero)

    assert problem.startswith("pc.hero.yaml: 'pc.hero' is placed in site")


def test_a_scene_without_an_area_is_reported():
    bare = {k: v for k, v in scene().items() if k != "area"}

    [problem] = lint(site(), bare, character())

    assert problem == "loc.hall.yaml: scene 'loc.hall' has no area"


@pytest.mark.parametrize(
    ("entity", "message"),
    [
        (
            character(relations={"location": HALL}),
            "pc.hero.yaml: 'pc.hero' is in a scene but has no position",
        ),
        (placed(at=(40, 5)), "pc.hero.yaml: 'pc.hero' at [40, 5] is outside"),
        (placed(at=(15, 20)), "inside a feature that blocks movement"),
    ],
)
def test_a_badly_placed_character_is_reported(entity, message):
    [problem] = lint(site(), scene(), entity, pillar())

    assert message in problem


def test_a_feature_needs_a_place_inside_the_area():
    nowhere = pillar(footprint=None)
    outside = pillar(footprint=[35, 35, 10, 10])

    [first] = lint(site(), scene(), placed(), nowhere)
    [second] = lint(site(), scene(), placed(), outside)

    assert first.startswith("feat.pillar.yaml: feature 'feat.pillar' has no")
    assert "lies outside the area" in second


def test_an_open_door_does_not_block_its_doorway():
    door = pillar(
        attributes={"open": True},
        blocks_while={
            "attribute": {
                "entity": "feat.pillar",
                "name": "open",
                "equals": False,
            }
        },
    )

    assert lint(site(), scene(), placed(at=(15, 20)), door) == []


def test_two_creatures_on_one_square_are_reported():
    [problem] = lint(site(), scene(), placed(), placed("npc.odo"))

    assert problem.startswith("npc.odo.yaml: 'npc.odo' shares square [5, 5]")


def two_scenes(hall_exit: dict, yard_exit: dict) -> list[dict]:
    return [
        site(),
        scene(exits={"east": {"to": "loc.yard", **hall_exit}}),
        scene("loc.yard", exits={"west": {"to": HALL, **yard_exit}}),
        placed(),
    ]


def test_an_exit_without_a_square_is_reported():
    [problem] = lint(*two_scenes({}, {"at": [0, 20]}))

    assert problem.startswith("loc.hall.yaml: exit 'east' needs `at`")


def test_an_exit_away_from_the_edge_is_reported():
    [problem] = lint(*two_scenes({"at": [20, 20]}, {"at": [0, 20]}))

    assert problem == (
        "loc.hall.yaml: exit 'east' at [20, 20] is not on the edge of the area"
    )


def test_an_exit_cut_off_by_a_wall_feature_is_reported():
    wall = pillar(footprint=[20, 0, 5, 40])
    hall = scene(
        exits={
            "west": {"to": "loc.yard", "at": [0, 20]},
            "east": {"to": "loc.yard", "at": [35, 20]},
        }
    )
    yard = scene(
        "loc.yard",
        exits={
            "west": {"to": HALL, "at": [0, 20]},
            "east": {"to": HALL, "at": [35, 20]},
        },
    )

    [problem] = lint(site(), hall, yard, placed(), wall)

    assert problem == (
        "loc.hall.yaml: exit 'east' at [35, 20] cannot be reached from "
        "exit 'west'"
    )


def test_a_diagonal_gap_between_two_blocks_is_not_a_way_through():
    # Two blockers meet only at a corner: stepping diagonally between them
    # would cut both corners (ADR 0029).
    north = pillar(footprint=[0, 0, 20, 20])
    south = {**pillar(footprint=[20, 20, 20, 20]), "id": "feat.rock"}
    hall = scene(
        exits={
            "north": {"to": "loc.yard", "at": [20, 0]},
            "south": {"to": "loc.yard", "at": [15, 35]},
        }
    )
    yard = scene(
        "loc.yard",
        exits={
            "north": {"to": HALL, "at": [20, 0]},
            "south": {"to": HALL, "at": [15, 35]},
        },
    )

    problems = lint(site(), hall, yard, placed(at=(35, 5)), north, south)

    assert problems == [
        "loc.hall.yaml: exit 'south' at [15, 35] cannot be reached from "
        "exit 'north'"
    ]


@pytest.mark.parametrize(
    ("fields", "message"),
    [
        ({"kind": "location", "position": [0, 0]}, "has an area"),
        ({"kind": "character", "area": [[0, 0, 5, 5]]}, "only locations"),
        ({"kind": "item", "footprint": [0, 0, 5, 5]}, "only features"),
        (
            {"kind": "feature", "position": [0, 0], "footprint": [0, 0, 5, 5]},
            "a position or a footprint",
        ),
        ({"kind": "location", "area": [[0, 0, 0, 5]]}, "width and depth"),
    ],
)
def test_geometry_must_fit_the_kind(fields, message):
    with pytest.raises(ValidationError, match=message):
        Entity.model_validate({"id": "x.y", "name": "y", **fields})


def test_speed_comes_from_the_ruleset_unless_the_character_sets_it():
    hero = Entity.model_validate(character())
    quick = hero.with_attributes(speed=40)

    assert speed(hero, ruleset()) == 30
    assert speed(quick, ruleset()) == 40


def test_a_cover_missing_from_the_cover_set_is_reported():
    cover = {
        "kind": "category",
        "labels": {
            "none": {"description": "n", "modifier": 0},
            "half": {"description": "h", "modifier": 2},
        },
    }
    crate = pillar(cover="three_quarters", blocks=None)

    rules = ruleset(labels={"cover": cover})

    [problem] = problems_in(rules, world(site(), scene(), placed(), crate))

    assert problem == (
        "feat.pillar.yaml: cover 'three_quarters' is not a label in the "
        "ruleset's 'cover' set ['none', 'half']"
    )
