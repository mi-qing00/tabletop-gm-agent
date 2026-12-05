"""The scene grid (ADR 0028)."""

from tabletop_gm.core.space.scene import DIFFICULT_COST, Scene
from tests.unit.core.space.helpers import (
    cave,
    feature,
    room,
    scene_of,
    state_of,
)


def door(is_open: bool):
    return feature(
        "feat.door",
        position=[30, 0],
        attributes={"open": is_open},
        blocks={"movement": True, "sight": True},
        blocks_while={
            "attribute": {
                "entity": "feat.door",
                "name": "open",
                "equals": False,
            }
        },
    )


def test_a_closed_door_blocks_and_an_open_one_does_not():
    closed = scene_of(state_of(room(), door(is_open=False)))
    opened = scene_of(state_of(room(), door(is_open=True)))

    assert closed.blocks_movement((30, 0)) and closed.blocks_sight((30, 0))
    assert not opened.blocks_movement((30, 0))
    assert not opened.blocks_sight((30, 0))


def test_outside_the_area_is_wall():
    scene = scene_of(state_of(room(area=((0, 0, 20, 20), (20, 0, 10, 5)))))

    assert scene.inside((25, 0)) and not scene.inside((25, 5))
    assert scene.blocks_movement((25, 5)) and scene.blocks_sight((-5, 0))
    assert scene.bounds == (0, 0, 30, 20)


def test_the_pillar_blocks_its_four_squares():
    scene = scene_of(cave())

    assert scene.movement_blocked == {(25, 15), (30, 15), (25, 20), (30, 20)}
    assert scene.sight_blocked == scene.movement_blocked


def test_difficult_terrain_costs_double():
    rubble = {"rect": [0, 0, 10, 5], "type": "difficult"}
    scene = scene_of(state_of(room(terrain=[rubble])))

    assert scene.cost((5, 0)) == DIFFICULT_COST == 10
    assert scene.cost((10, 0)) == 5


def test_the_higher_cover_wins_where_features_overlap():
    low = feature("feat.wall", footprint=[0, 0, 10, 5], cover="half")
    high = feature("feat.cart", position=[5, 0], cover="three_quarters")
    scene = scene_of(state_of(room(), low, high))

    assert scene.cover_at((0, 0)) == "half"
    assert scene.cover_at((5, 0)) == "three_quarters"
    assert scene.cover_at((10, 0)) is None


def test_walls_are_reused_and_features_are_rebuilt():
    state = state_of(room(), door(is_open=False))
    first = Scene.build(state, "loc.room")
    state.replace(state.get("feat.door").with_attributes(open=True))

    second = Scene.build(state, "loc.room")

    assert second.floor is first.floor
    assert first.blocks_movement((30, 0))
    assert not second.blocks_movement((30, 0))
