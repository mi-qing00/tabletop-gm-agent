"""Locations, exits and range bands in content and in the linter."""

import shutil

import pytest

from tabletop_gm.core.entity import EntityType
from tabletop_gm.core.state import Band
from tabletop_gm.ruleset.content import initial_state, load_world
from tabletop_gm.ruleset.lint import WARNING, lint, main, problems_in
from tests.conftest import ROOT
from tests.unit.ruleset.helpers import character, ruleset, world

THORNFIELD = ROOT / "content/worlds/thornfield"


# Each exit sits on the matching edge of a 20 by 20 ft scene.
EDGE = {"east": [15, 10], "west": [0, 10], "north": [10, 0], "south": [10, 15]}


def location(entity_id: str, **exits: object) -> dict:
    return {
        "id": entity_id,
        "type": "location",
        "name": entity_id,
        "area": [[0, 0, 20, 20]],
        "exits": {
            direction: {
                "at": EDGE[direction],
                **(way if isinstance(way, dict) else {"to": way}),
            }
            for direction, way in exits.items()
        },
    }


def test_the_shipped_world_has_a_site_and_three_scenes_and_lints_clean():
    thornfield = load_world(THORNFIELD)
    locations = [
        e for e in thornfield.entities if e.entity.type == EntityType.LOCATION
    ]

    assert len(locations) == 4
    assert lint(ROOT / "content") == []


def test_starting_bands_reach_the_initial_state():
    state = initial_state(load_world(THORNFIELD))

    assert state.band_between("npc.odo", "pc.traveler") == Band.NEAR


@pytest.mark.parametrize(
    ("bands", "message"),
    [
        ("- {between: [pc.traveler, npc.nobody], band: near}\n", "unknown"),
        ("- {between: [pc.traveler, loc.cave], band: near}\n", "same location"),
    ],
)
def test_bad_starting_bands_fail_at_load(tmp_path, bands, message):
    folder = tmp_path / "thornfield"
    shutil.copytree(THORNFIELD, folder)
    (folder / "bands.yaml").write_text(bands)

    with pytest.raises(ValueError, match=message):
        load_world(folder)


def test_an_exit_to_a_non_location_is_reported():
    square = location("loc.square", east="pc.hero")

    [problem] = problems_in(ruleset(), world(character(), square))

    assert "exit 'east' points to 'pc.hero', which is not a location" in (
        problem
    )


def test_an_exit_to_an_unknown_entity_is_reported():
    square = location("loc.square", east="loc.nowhere")

    [problem] = problems_in(ruleset(), world(character(), square))

    assert "exit 'east' points to unknown entity 'loc.nowhere'" in problem


def test_exits_belong_to_locations():
    hero = character(exits={"east": {"to": "loc.road"}})
    road = location("loc.road")

    problems = problems_in(ruleset(), world(hero, road))

    assert any("only locations have exits" in p for p in problems)


def test_an_unknown_blocker_is_reported():
    square = location(
        "loc.square", east={"to": "loc.road", "blocked_by": "feat.gate"}
    )
    road = location("loc.road", west="loc.square")

    [problem] = problems_in(ruleset(), world(character(), square, road))

    assert "blocked_by unknown entity 'feat.gate'" in problem


def gate(**attributes: object) -> dict:
    return {
        "id": "feat.gate",
        "type": "feature",
        "name": "gate",
        "attributes": attributes,
    }


def gated_square(requires: dict) -> dict:
    return location(
        "loc.square",
        east={
            "to": "loc.road",
            "requires": requires,
            "blocked_by": "feat.gate",
        },
    )


def test_an_exit_requirement_naming_an_unknown_entity_names_the_file():
    square = gated_square(
        {"has_tag": {"entity": "npc.troll", "tag": "protected"}}
    )
    road = location("loc.road", west="loc.square")

    [problem] = problems_in(ruleset(), world(character(), square, road, gate()))

    assert problem.startswith("loc.square.yaml: exit 'east'")
    assert "unknown entity 'npc.troll'" in problem


def test_an_exit_requirement_on_a_missing_attribute_is_reported():
    square = gated_square(
        {"attribute": {"entity": "feat.gate", "name": "opne", "equals": True}}
    )
    road = location("loc.road", west="loc.square")

    [problem] = problems_in(
        ruleset(), world(character(), square, road, gate(open=False))
    )

    assert "tests 'feat.gate.opne', which 'feat.gate' does not have" in problem


def test_a_valid_gated_exit_is_clean():
    square = gated_square(
        {"attribute": {"entity": "feat.gate", "name": "open", "equals": True}}
    )
    road = location("loc.road", west="loc.square")

    assert (
        problems_in(
            ruleset(), world(character(), square, road, gate(open=False))
        )
        == []
    )


def test_a_location_relation_to_a_non_location_is_reported():
    hero = character(relations={"location": "npc.odo"})
    odo = character("npc.odo")

    [problem] = problems_in(ruleset(), world(hero, odo))

    assert "location 'npc.odo' is not a location" in problem


def test_a_one_way_exit_is_a_warning():
    square = location("loc.square", east="loc.road")
    road = location("loc.road")

    [problem] = problems_in(ruleset(), world(character(), square, road))

    assert problem.startswith(WARNING)
    assert "has no exit back to 'loc.square'" in problem


def test_warnings_do_not_fail_the_command(tmp_path, capsys):
    content = tmp_path / "content"
    shutil.copytree(ROOT / "content", content)
    cave = content / "worlds/thornfield/entities/cave.yaml"
    cave.write_text(
        cave.read_text().replace(
            "exits:\n  west: {to: loc.gate_road, at: [0, 20]}\n", ""
        )
    )

    assert main([str(content)]) == 0
    assert "content OK (1 warning(s))" in capsys.readouterr().out
