"""Distance in feet and its range labels (ADR 0028)."""

import pytest

from tabletop_gm.core.space.distance import (
    NoPosition,
    distance_between,
    feet_between,
)
from tabletop_gm.core.state import DifferentLocations
from tabletop_gm.ruleset.translate import Translator
from tests.unit.core.space.helpers import (
    cave,
    creature,
    feature,
    room,
    state_of,
)
from tests.unit.ruleset.helpers import ruleset

DISTANCE = {
    "kind": "range",
    "measure": "value",
    "labels": {
        "distant": {"description": "d", "min": 121},
        "far": {"description": "f", "min": 31, "max": 120},
        "near": {"description": "n", "min": 6, "max": 30},
        "engaged": {"description": "e", "min": 0, "max": 5},
    },
}


def test_a_diagonal_of_three_squares_is_15_ft():
    assert feet_between((0, 0), (15, 15)) == 15


def test_the_larger_gap_counts():
    assert feet_between((0, 0), (5, 30)) == 30


def test_distance_between_entities_uses_their_squares():
    state = cave(creature("pc.hero", (5, 20), controller="player"))

    assert distance_between(state, "pc.hero", "npc.goblin") == 45
    # The pillar is measured from its nearest square, [25, 20].
    assert distance_between(state, "pc.hero", "feat.pillar") == 20


def test_entities_in_different_scenes_have_no_distance():
    state = cave(
        room(room_id="loc.yard"),
        creature("pc.hero", (5, 5), controller="player", room_id="loc.yard"),
    )

    with pytest.raises(DifferentLocations):
        distance_between(state, "pc.hero", "npc.goblin")


def test_an_entity_without_a_position_has_no_distance():
    state = state_of(room(), feature("feat.smell"), creature("npc.rat", (0, 0)))

    with pytest.raises(NoPosition, match=r"feat\.smell"):
        distance_between(state, "feat.smell", "npc.rat")


@pytest.mark.parametrize(
    ("x", "label"),
    [
        (0, "engaged"),
        (5, "engaged"),
        (30, "near"),
        (35, "far"),
        (120, "far"),
        (125, "distant"),
    ],
)
def test_feet_map_to_distance_labels(x, label):
    translator = Translator(ruleset(labels={"distance": DISTANCE}))
    wide = room(area=((0, 0, 300, 10),))
    state = state_of(
        wide,
        creature("pc.hero", (0, 0), controller="player"),
        creature("npc.rat", (x, 5)),
    )

    assert translator.distance_label(state, "pc.hero", "npc.rat") == label
