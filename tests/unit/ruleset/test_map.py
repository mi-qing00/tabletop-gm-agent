"""Locations, exits and range bands in content and in the linter."""

import shutil

import pytest

from tabletop_gm.core.entity import Kind
from tabletop_gm.core.state import Band
from tabletop_gm.ruleset.content import initial_state, load_world
from tabletop_gm.ruleset.lint import WARNING, lint, main, problems_in
from tests.conftest import ROOT
from tests.unit.ruleset.helpers import character, ruleset, world

THORNFIELD = ROOT / "content/worlds/thornfield"


def location(entity_id: str, **relations: str) -> dict:
    return {
        "id": entity_id,
        "kind": "location",
        "name": entity_id,
        "relations": relations,
    }


def test_the_shipped_world_has_three_locations_and_lints_clean():
    thornfield = load_world(THORNFIELD)
    locations = [
        e for e in thornfield.entities if e.entity.kind == Kind.LOCATION
    ]

    assert len(locations) == 3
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
    square = location("loc.square", exit_east="pc.hero")

    [problem] = problems_in(ruleset(), world(character(), square))

    assert "exit 'exit_east' points to 'pc.hero', which is not a location" in (
        problem
    )


def test_a_location_relation_to_a_non_location_is_reported():
    hero = character(relations={"location": "npc.odo"})
    odo = character("npc.odo")

    [problem] = problems_in(ruleset(), world(hero, odo))

    assert "location 'npc.odo' is not a location" in problem


def test_a_one_way_exit_is_a_warning():
    square = location("loc.square", exit_east="loc.road")
    road = location("loc.road")

    [problem] = problems_in(ruleset(), world(character(), square, road))

    assert problem.startswith(WARNING)
    assert "has no exit back to 'loc.square'" in problem


def test_warnings_do_not_fail_the_command(tmp_path, capsys):
    content = tmp_path / "content"
    shutil.copytree(ROOT / "content", content)
    cave = content / "worlds/thornfield/entities/cave.yaml"
    cave.write_text(
        cave.read_text().replace("{exit_west: loc.gate_road}", "{}")
    )

    assert main([str(content)]) == 0
    assert "content OK (1 warning(s))" in capsys.readouterr().out
