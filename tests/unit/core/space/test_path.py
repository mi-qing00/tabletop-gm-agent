"""Paths (ADR 0029)."""

import random
import time

from tabletop_gm.core.space.geometry import SQUARE
from tabletop_gm.core.space.path import (
    farthest_reachable,
    find_path,
    hostile_to,
    squares_within,
)
from tabletop_gm.core.space.scene import Scene
from tests.unit.core.space.helpers import (
    cave,
    creature,
    feature,
    pillar,
    room,
    scene_of,
    state_of,
)

HERO = "pc.hero"


def hero(at):
    return creature(HERO, at, controller="player")


def path_to_goblin(state):
    scene = scene_of(state)
    goblin = state.get("npc.goblin")
    goals = squares_within(scene, [goblin.position], SQUARE)
    return scene, find_path(scene, state.get(HERO).position, goals, HERO, state)


def assert_no_corner_cut(scene: Scene, start, squares):
    previous = start
    for square in squares:
        assert not scene.blocks_movement(square)
        if previous[0] != square[0] and previous[1] != square[1]:
            assert not scene.blocks_movement((square[0], previous[1]))
            assert not scene.blocks_movement((previous[0], square[1]))
        previous = square


def test_the_path_to_the_goblin_goes_around_the_pillar():
    state = cave(hero((5, 20)))

    scene, path = path_to_goblin(state)

    assert path is not None
    assert not set(path.squares) & scene.movement_blocked
    # The straight line along y=20 crosses the pillar, so the path leaves it.
    assert any(y != 20 for _, y in path.squares)
    assert path.end in squares_within(scene, [(50, 20)], SQUARE)
    # Diagonal steps cost 5 ft, so the bend costs nothing extra (ADR 0028).
    assert path.feet == 40


def test_no_step_cuts_the_corner_of_a_blocked_square():
    # A diagonal from [10, 10] to [15, 5] would cut the block at [15, 10].
    state = state_of(
        room(area=((0, 0, 30, 30),)),
        hero((10, 10)),
        pillar((15, 10, 5, 5)),
    )
    scene = scene_of(state)

    path = find_path(scene, (10, 10), {(15, 5)}, HERO, state)

    assert path is not None
    assert path.feet == 10  # two steps, around the corner
    assert_no_corner_cut(scene, (10, 10), path.squares)


def test_difficult_terrain_costs_double():
    mud = {"rect": [5, 0, 10, 5], "type": "difficult"}
    state = state_of(room(area=((0, 0, 20, 5),), terrain=[mud]), hero((0, 0)))
    scene = scene_of(state)

    path = find_path(scene, (0, 0), {(15, 0)}, HERO, state)

    assert path is not None
    assert path.costs == (10, 10, 5)


def test_a_cheaper_detour_around_difficult_terrain_is_preferred():
    # A 5-ft-wide band of mud across the straight line; one row up is dry.
    mud = {"rect": [10, 5, 5, 5], "type": "difficult"}
    state = state_of(room(area=((0, 0, 30, 15),), terrain=[mud]), hero((0, 5)))
    scene = scene_of(state)

    path = find_path(scene, (0, 5), {(25, 5)}, HERO, state)

    assert path is not None
    assert (10, 5) not in path.squares
    assert path.feet == 25


def corridor(*others):
    """A corridor one square wide, 30 ft long."""
    return state_of(room(area=((0, 0, 30, 5),)), hero((0, 0)), *others)


def test_the_path_passes_through_an_ally_but_does_not_end_on_it():
    state = corridor(creature("npc.odo", (10, 0), attitude="friendly"))
    scene = scene_of(state)

    through = find_path(scene, (0, 0), {(25, 0)}, HERO, state)
    onto = find_path(scene, (0, 0), {(10, 0)}, HERO, state)

    assert through is not None and (10, 0) in through.squares
    assert onto is None


def test_the_path_never_passes_a_hostile_creature():
    state = corridor(creature("npc.goblin", (10, 0), attitude="hostile"))

    path = find_path(scene_of(state), (0, 0), {(25, 0)}, HERO, state)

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
        room(area=((0, 0, 30, 30),)),
        hero((0, 0)),
        pillar((15, 0, 5, 30)),
    )

    assert find_path(scene_of(state), (0, 0), {(25, 25)}, HERO, state) is None


def test_a_start_that_is_a_goal_is_an_empty_path():
    state = corridor()

    path = find_path(scene_of(state), (0, 0), {(0, 0), (5, 0)}, HERO, state)

    assert path is not None and path.squares == () and path.feet == 0


def random_scene(rng: random.Random):
    width, depth = rng.choice([20, 30, 40]), rng.choice([20, 30, 40])
    blocks = [
        feature(
            f"feat.rock{i}",
            position=[rng.randrange(0, width, 5), rng.randrange(0, depth, 5)],
            blocks={"movement": True},
        )
        for i in range(rng.randint(0, 8))
    ]
    state = state_of(room(area=((0, 0, width, depth),)), *blocks)
    scene = scene_of(state)
    free = sorted(scene.floor - scene.movement_blocked)
    start, goal = rng.choice(free), rng.choice(free)
    state.add(hero(start))
    return state, start, goal


def test_the_same_input_always_gives_the_same_path():
    rng = random.Random(2026)
    for _ in range(200):
        state, start, goal = random_scene(rng)

        first = find_path(scene_of(state), start, {goal}, HERO, state)
        again = find_path(scene_of(state), start, {goal}, HERO, state)

        assert first == again
        if first is not None:
            assert_no_corner_cut(scene_of(state), start, first.squares)


def test_pathfinding_across_an_open_300_ft_scene_is_fast():
    state = state_of(room(area=((0, 0, 300, 300),)), hero((0, 0)))
    scene = scene_of(state)

    began = time.perf_counter()
    path = find_path(scene, (0, 0), {(295, 295)}, HERO, state)
    took = time.perf_counter() - began

    assert path is not None and path.feet == 295
    assert took < 0.05


def test_farthest_reachable_runs_from_a_threat_within_budget():
    state = corridor(creature("npc.goblin", (5, 0), attitude="hostile"))
    state.replace(state.get(HERO).model_copy(update={"position": (10, 0)}))
    scene = scene_of(state)

    path = farthest_reachable(scene, (10, 0), [(5, 0)], 10, HERO, state)
    unlimited = farthest_reachable(scene, (10, 0), [(5, 0)], None, HERO, state)

    assert path.end == (20, 0) and path.feet == 10
    assert unlimited.end == (25, 0)


def test_farthest_reachable_stays_put_when_nothing_is_farther():
    state = corridor(creature("npc.goblin", (20, 0), attitude="hostile"))

    path = farthest_reachable(
        scene_of(state), (0, 0), [(20, 0)], None, HERO, state
    )

    assert path.squares == ()
