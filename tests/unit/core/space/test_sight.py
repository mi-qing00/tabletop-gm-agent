"""Sight and cover (ADR 0029)."""

import itertools
import random

import pytest

from tabletop_gm.core.space.sight import (
    Sight,
    line_between,
    sees,
    sight_between,
    visible_from,
)
from tabletop_gm.core.state import DifferentLocations
from tests.unit.core.space.helpers import (
    cave,
    creature,
    feature,
    room,
    scene_of,
    state_of,
)


def test_the_pillar_hides_the_west_of_the_cave_from_the_goblin():
    scene = scene_of(cave())

    assert not sight_between(scene, (5, 20), (50, 20)).visible
    assert sight_between(scene, (10, 0), (50, 20)).visible


def test_entities_see_each_other_by_their_squares():
    hidden = cave(creature("pc.hero", (5, 20), controller="player"))
    seen = cave(creature("pc.hero", (10, 0), controller="player"))

    assert sees(hidden, "pc.hero", "npc.goblin") == Sight(visible=False)
    assert sees(seen, "npc.goblin", "pc.hero") == Sight(visible=True)


def test_half_cover_from_a_low_wall_between():
    wall = feature("feat.wall", footprint=[20, 0, 5, 40], cover="half")
    state = state_of(room(), wall)

    assert sight_between(scene_of(state), (5, 20), (50, 20)) == Sight(
        visible=True, cover="half"
    )


def test_the_highest_cover_crossed_applies():
    low = feature("feat.wall", footprint=[15, 0, 5, 40], cover="half")
    high = feature(
        "feat.cart", footprint=[30, 0, 5, 40], cover="three_quarters"
    )
    state = state_of(room(), low, high)

    assert sight_between(scene_of(state), (5, 20), (50, 20)).cover == (
        "three_quarters"
    )


@pytest.mark.parametrize("end", [(5, 20), (50, 20)])
def test_a_feature_at_either_end_square_does_not_count(end):
    crate = feature(
        "feat.crate",
        position=list(end),
        cover="three_quarters",
        blocks={"sight": True},
    )
    state = state_of(room(), crate)

    assert sight_between(scene_of(state), (5, 20), (50, 20)) == Sight(
        visible=True
    )


def test_walls_block_sight_round_a_corner():
    # An L-shaped scene: the two ends of the L can't see each other.
    ell = room(area=((0, 0, 10, 40), (0, 30, 40, 10)))
    scene = scene_of(state_of(ell))

    assert not sight_between(scene, (0, 0), (35, 35)).visible
    assert sight_between(scene, (5, 0), (5, 35)).visible


def test_visible_from_lists_what_the_viewer_sees():
    state = cave(
        creature("pc.hero", (5, 20), controller="player"),
        creature("npc.bat", (10, 0)),
    )

    assert visible_from(state, "pc.hero") == {"npc.bat", "feat.pillar"}
    assert "pc.hero" not in visible_from(state, "npc.goblin")


def test_sight_across_scenes_is_an_error():
    state = cave(
        room(room_id="loc.yard"),
        creature("pc.hero", (0, 0), controller="player", room_id="loc.yard"),
    )

    with pytest.raises(DifferentLocations):
        sees(state, "pc.hero", "npc.goblin")


def random_scene(rng: random.Random):
    blocks = [
        feature(
            f"feat.rock{i}",
            position=[rng.randrange(0, 60, 5), rng.randrange(0, 40, 5)],
            blocks={"sight": rng.random() < 0.5},
            cover=rng.choice([None, "half", "three_quarters"]),
        )
        for i in range(rng.randint(0, 10))
    ]
    return scene_of(state_of(room(), *blocks))


def random_square(rng: random.Random):
    return (rng.randrange(0, 60, 5), rng.randrange(0, 40, 5))


def test_sight_is_symmetric():
    rng = random.Random(2026)
    for _ in range(300):
        scene = random_scene(rng)
        a, b = random_square(rng), random_square(rng)

        assert sight_between(scene, a, b) == sight_between(scene, b, a)


def test_the_line_steps_one_square_at_a_time():
    rng = random.Random(7)
    for _ in range(300):
        a, b = random_square(rng), random_square(rng)
        start, end = sorted((a, b))

        squares = [start, *line_between(a, b), end] if a != b else [a]

        for here, there in itertools.pairwise(squares):
            assert max(abs(here[0] - there[0]), abs(here[1] - there[1])) == 5
