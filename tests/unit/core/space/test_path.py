"""Paths (ADR 0029)."""

import random
import time

from tabletop_gm.core.space.geometry import SQUARE
from tabletop_gm.core.space.grid import Grid
from tabletop_gm.core.space.path import (
    farthest_reachable,
    find_path,
    hostile_to,
    squares_within,
)
from tests.unit.core.space.helpers import (
    cave,
    creature,
    feature,
    grid_of,
    pillar,
    room,
    state_of,
    wall,
)

HERO = "pc.hero"


def hero(at):
    return creature(HERO, at, controller="player")


def path_to_goblin(state):
    grid = grid_of(state)
    goblin = state.get("npc.goblin")
    goals = squares_within(grid, [goblin.position], SQUARE)
    return grid, find_path(grid, state.get(HERO).position, goals, HERO, state)


def assert_no_corner_cut(grid: Grid, start, squares):
    previous = start
    for square in squares:
        assert not grid.blocks_movement(square)
        if previous[0] != square[0] and previous[1] != square[1]:
            assert not grid.blocks_movement((square[0], previous[1]))
            assert not grid.blocks_movement((previous[0], square[1]))
        previous = square


def test_the_path_to_the_goblin_goes_around_the_pillar():
    state = cave(hero((5, 20)))

    grid, path = path_to_goblin(state)

    assert path is not None
    assert not set(path.squares) & grid.movement_blocked
    # The straight line along y=20 crosses the pillar, so the path leaves it.
    assert any(y != 20 for _, y in path.squares)
    assert path.end in squares_within(grid, [(50, 20)], SQUARE)
    # Diagonal steps cost 5 ft, so the bend costs nothing extra (ADR 0028).
    assert path.feet == 40


def test_no_step_cuts_the_corner_of_a_blocked_square():
    # A diagonal from [10, 10] to [15, 5] would cut the block at [15, 10].
    state = state_of(
        room(size=(30, 30)),
        hero((10, 10)),
        pillar((15, 10, 5, 5)),
    )
    grid = grid_of(state)

    path = find_path(grid, (10, 10), {(15, 5)}, HERO, state)

    assert path is not None
    assert path.feet == 10  # two steps, around the corner
    assert_no_corner_cut(grid, (10, 10), path.squares)


def test_an_l_shaped_room_is_walked_around_its_wall():
    # Design: a wall placement cuts the L out of the box (ADR 0031).
    state = state_of(
        room(size=(40, 40)), hero((0, 0)), wall((10, 0, 30, 30), "feat.w")
    )
    grid = grid_of(state)

    path = find_path(grid, (0, 0), {(35, 0)}, HERO, state)
    straight = find_path(grid, (0, 0), {(5, 35)}, HERO, state)

    assert path is None  # the wall reaches the north edge
    assert straight is not None and straight.feet == 35


def test_the_path_around_a_wall_never_enters_it():
    state = state_of(
        room(size=(40, 40)), hero((35, 35)), wall((10, 0, 20, 30), "feat.w")
    )
    grid = grid_of(state)

    path = find_path(grid, (35, 35), {(0, 0)}, HERO, state)

    assert path is not None
    assert not set(path.squares) & grid.movement_blocked
    assert any(y >= 30 for _, y in path.squares)


def corridor(*others):
    """A corridor one square wide, 30 ft long."""
    return state_of(room(size=(30, 5)), hero((0, 0)), *others)


def test_the_path_passes_through_an_ally_but_does_not_end_on_it():
    state = corridor(creature("npc.odo", (10, 0), attitude="friendly"))
    grid = grid_of(state)

    through = find_path(grid, (0, 0), {(25, 0)}, HERO, state)
    onto = find_path(grid, (0, 0), {(10, 0)}, HERO, state)

    assert through is not None and (10, 0) in through.squares
    assert onto is None


def test_the_path_never_passes_a_hostile_creature():
    state = corridor(creature("npc.goblin", (10, 0), attitude="hostile"))

    path = find_path(grid_of(state), (0, 0), {(25, 0)}, HERO, state)

    assert path is None


def test_hostility_is_between_players_and_hostile_creatures():
    player = hero((0, 0))
    goblin = creature("npc.goblin", (5, 0), attitude="hostile")
    odo = creature("npc.odo", (10, 0), attitude="friendly")

    assert hostile_to(player, goblin) and hostile_to(goblin, player)
    assert not hostile_to(player, odo)
    assert not hostile_to(goblin, odo)


def test_an_unreachable_goal_returns_none():
    # A wall feature splits the room in two.
    state = state_of(
        room(size=(30, 30)),
        hero((0, 0)),
        pillar((15, 0, 5, 30)),
    )

    assert find_path(grid_of(state), (0, 0), {(25, 25)}, HERO, state) is None


def test_a_start_that_is_a_goal_is_an_empty_path():
    state = corridor()

    path = find_path(grid_of(state), (0, 0), {(0, 0), (5, 0)}, HERO, state)

    assert path is not None and path.squares == () and path.feet == 0


def test_equal_paths_prefer_the_one_nearest_the_straight_line():
    # 3 squares east and 2 south: diagonal, east, diagonal (ADR 0029).
    state = state_of(room(size=(40, 40)), hero((0, 0)))

    path = find_path(grid_of(state), (0, 0), {(15, 10)}, HERO, state)

    assert path is not None
    assert path.squares == ((5, 5), (10, 5), (15, 10))


def test_a_straight_run_does_not_zig_zag():
    state = state_of(room(size=(60, 30)), hero((55, 15)))

    path = find_path(grid_of(state), (55, 15), {(10, 15)}, HERO, state)

    assert path is not None
    assert {y for _, y in path.squares} == {15}


def random_room(rng: random.Random):
    width, depth = rng.choice([20, 30, 40]), rng.choice([20, 30, 40])
    blocks = [
        feature(
            f"feat.rock{i}",
            position=[rng.randrange(0, width, 5), rng.randrange(0, depth, 5)],
            blocks={"movement": True},
        )
        for i in range(rng.randint(0, 8))
    ]
    state = state_of(room(size=(width, depth)), *blocks)
    grid = grid_of(state)
    free = sorted(grid.floor - grid.movement_blocked)
    start, goal = rng.choice(free), rng.choice(free)
    state.add(hero(start))
    return state, start, goal


def test_the_same_input_always_gives_the_same_path():
    rng = random.Random(2026)
    for _ in range(200):
        state, start, goal = random_room(rng)

        first = find_path(grid_of(state), start, {goal}, HERO, state)
        again = find_path(grid_of(state), start, {goal}, HERO, state)

        assert first == again
        if first is not None:
            assert_no_corner_cut(grid_of(state), start, first.squares)


def test_pathfinding_across_an_open_300_ft_location_is_fast():
    state = state_of(room(size=(300, 300)), hero((0, 0)))
    grid = grid_of(state)

    began = time.perf_counter()
    path = find_path(grid, (0, 0), {(295, 295)}, HERO, state)
    took = time.perf_counter() - began

    assert path is not None and path.feet == 295
    assert took < 0.05


def test_farthest_reachable_runs_from_a_threat_within_budget():
    state = corridor(creature("npc.goblin", (5, 0), attitude="hostile"))
    state.replace(state.get(HERO).model_copy(update={"position": (10, 0)}))
    grid = grid_of(state)

    path = farthest_reachable(grid, (10, 0), [(5, 0)], 10, HERO, state)
    unlimited = farthest_reachable(grid, (10, 0), [(5, 0)], None, HERO, state)

    assert path.end == (20, 0) and path.feet == 10
    assert unlimited.end == (25, 0)


def test_farthest_reachable_stays_put_when_nothing_is_farther():
    state = corridor(creature("npc.goblin", (20, 0), attitude="hostile"))

    path = farthest_reachable(
        grid_of(state), (0, 0), [(20, 0)], None, HERO, state
    )

    assert path.squares == ()
