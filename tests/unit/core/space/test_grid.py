"""A location's grid (ADR 0028, ADR 0031)."""

from tabletop_gm.core.space.grid import Grid
from tests.unit.core.space.helpers import (
    cave,
    feature,
    grid_of,
    placed,
    room,
    state_of,
    wall,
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
    closed = grid_of(state_of(room(), door(is_open=False)))
    opened = grid_of(state_of(room(), door(is_open=True)))

    assert closed.blocks_movement((30, 0)) and closed.blocks_sight((30, 0))
    assert not opened.blocks_movement((30, 0))
    assert not opened.blocks_sight((30, 0))


def test_outside_the_size_is_wall():
    grid = grid_of(state_of(room(size=(30, 20))))

    assert grid.inside((25, 15)) and not grid.inside((30, 0))
    assert grid.blocks_movement((0, 20)) and grid.blocks_sight((-5, 0))
    assert grid.bounds == (0, 0, 30, 20)


def test_a_location_without_a_size_has_no_floor():
    grid = grid_of(state_of(room(size=None)))

    assert grid.floor == frozenset() and grid.blocks_movement((0, 0))


def test_a_wall_feature_blocks_inside_the_box():
    walled = wall((20, 5, 10, 15), "feat.w")
    grid = grid_of(state_of(room(size=(30, 20)), walled))

    assert grid.inside((25, 10)) and grid.blocks_movement((25, 10))
    assert not grid.blocks_movement((25, 0))


def test_the_pillar_blocks_its_four_squares():
    grid = grid_of(cave())

    assert grid.movement_blocked == {(25, 15), (30, 15), (25, 20), (30, 20)}
    assert grid.sight_blocked == grid.movement_blocked


def test_every_square_costs_five_feet():
    grid = grid_of(cave())

    assert {grid.cost(square) for square in grid.floor} == {5}


def test_the_higher_cover_wins_where_features_overlap():
    low = placed("feat.wall", (0, 0, 10, 5), cover="half")
    high = feature("feat.cart", position=[5, 0], cover="three_quarters")
    grid = grid_of(state_of(room(), low, high))

    assert grid.cover_at((0, 0)) == "half"
    assert grid.cover_at((5, 0)) == "three_quarters"
    assert grid.cover_at((10, 0)) is None


def test_walls_are_reused_and_features_are_rebuilt():
    state = state_of(room(), door(is_open=False))
    first = Grid.build(state, "loc.room")
    state.replace(state.get("feat.door").with_attributes(open=True))

    second = Grid.build(state, "loc.room")

    assert second.floor is first.floor
    assert first.blocks_movement((30, 0))
    assert not second.blocks_movement((30, 0))
