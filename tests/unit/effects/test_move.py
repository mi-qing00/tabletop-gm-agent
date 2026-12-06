import pytest

from tabletop_gm.core.entity import LOCATION
from tabletop_gm.core.state import Band
from tests.unit.effects.helpers import (
    apply,
    context,
    entity,
    make_state,
    refused,
)

GATE_OPEN = {
    "attribute": {"entity": "feat.gate", "name": "open", "equals": True}
}


def world(band: Band | None = None):
    road = entity(
        "loc.gate_road",
        "location",
        exits={
            "west": {"to": "loc.square"},
            "east": {
                "to": "loc.cave",
                "requires": GATE_OPEN,
                "blocked_by": "feat.gate",
            },
        },
    )
    here = {"relations": {LOCATION: "loc.gate_road"}}
    entities = [
        entity(
            "loc.square", "location", exits={"east": {"to": "loc.gate_road"}}
        ),
        road,
        entity("loc.cave", "location", exits={"west": {"to": "loc.gate_road"}}),
        entity("pc.hero", **here),
        entity("npc.odo", **here),
        entity("npc.goblin", relations={LOCATION: "loc.cave"}),
        entity("feat.gate", "feature", attributes={"open": False}, **here),
    ]
    bands = {("pc.hero", "npc.odo"): band} if band else {}
    return make_state(*entities, bands=bands)


@pytest.mark.parametrize(
    ("before", "after"),
    [(None, Band.NEAR), (Band.FAR, Band.NEAR), (Band.NEAR, Band.ENGAGED)],
)
def test_moving_toward_closes_one_band(before, after):
    ctx = context(world(before))

    result = apply(ctx, "move", mover="pc.hero", toward="npc.odo")

    assert ctx.state.band_between("pc.hero", "npc.odo") == after
    assert result.data["band_after"] == after


def test_moving_toward_an_engaged_entity_is_refused():
    refusal = refused(
        context(world(Band.ENGAGED)), "move", mover="pc.hero", toward="npc.odo"
    )

    assert refusal.refusal.reason == "already_engaged"


def test_moving_toward_someone_elsewhere_is_refused():
    refusal = refused(
        context(world()), "move", mover="pc.hero", toward="npc.goblin"
    )

    assert refusal.refusal.reason == "different_location"


def test_moving_toward_oneself_is_refused():
    refusal = refused(
        context(world()), "move", mover="pc.hero", toward="pc.hero"
    )

    assert refusal.refusal.reason == "cannot_approach_self"


def test_moving_toward_an_unknown_entity_is_refused():
    refusal = refused(
        context(world()), "move", mover="pc.hero", toward="npc.nobody"
    )

    assert refusal.refusal.reason == "unknown_target"


def test_moving_needs_exactly_one_way():
    refusal = refused(
        context(world()),
        "move",
        mover="pc.hero",
        toward="npc.odo",
        through="west",
    )

    assert refusal.refusal.reason == "bad_params"


def test_moving_through_an_exit_changes_location_and_drops_bands():
    ctx = context(world(Band.ENGAGED))

    result = apply(ctx, "move", mover="pc.hero", through="west")

    assert ctx.state.location_of("pc.hero") == "loc.square"
    assert ctx.state.banded_with("pc.hero") == []
    assert result.data == {
        "mover": "pc.hero",
        "through": "west",
        "from": "loc.gate_road",
        "to": "loc.square",
    }


def test_arriving_starts_far_from_everything():
    ctx = context(world(Band.ENGAGED))
    apply(ctx, "move", mover="pc.hero", through="west")
    apply(ctx, "move", mover="pc.hero", through="east")

    assert ctx.state.band_between("pc.hero", "npc.odo") == Band.FAR


def test_an_unknown_exit_is_refused():
    refusal = refused(
        context(world()), "move", mover="pc.hero", through="north"
    )

    assert refusal.refusal.reason == "unknown_exit"


def test_the_closed_gate_blocks_the_way_east_until_opened():
    ctx = context(world())

    refusal = refused(ctx, "move", mover="pc.hero", through="east").refusal

    assert refusal.reason == "exit_blocked"
    assert refusal.details["blocked_by"] == "feat.gate"
    assert refusal.details["failed"]["type"] == "attribute"
    assert refusal.details["failed"]["requirement"] == GATE_OPEN

    apply(ctx, "set_attribute", entity="feat.gate", name="open", value=True)
    apply(ctx, "move", mover="pc.hero", through="east")

    assert ctx.state.location_of("pc.hero") == "loc.cave"
