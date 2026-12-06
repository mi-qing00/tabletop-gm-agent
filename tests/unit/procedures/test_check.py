import pytest

from tabletop_gm.core.dice import Dice
from tabletop_gm.core.entity import LOCATION
from tabletop_gm.core.resolution import Verdict
from tabletop_gm.effects.interpreter import (
    RESOLUTION,
    RESOLUTION_SETTLED,
    TreeRefused,
    resolutions_in,
    run,
)
from tabletop_gm.effects.tree import parse_tree
from tests.unit.effects.helpers import entity, leaf, make_state
from tests.unit.procedures.helpers import context, resolve

HERE = {"relations": {LOCATION: "loc.room"}}


def state(strength: int = 10):
    return make_state(
        entity("loc.room", "location"),
        entity(
            "pc.hero",
            attributes={"str": strength, "hp": 10, "max_hp": 10},
            proficiencies=["athletics"],
            **HERE,
        ),
        entity(
            "npc.odo",
            attributes={
                "str": 10,
                "wis": 14,
                "attitude": "hostile",
                "hp": 8,
                "max_hp": 8,
            },
            **HERE,
        ),
    )


def check(dice: Dice, strength: int = 10, **params):
    ctx = context(state(strength), dice)
    run(parse_tree(resolve("check", actor="pc.hero", **params)), ctx)
    [resolution] = resolutions_in(ctx)
    return resolution, ctx


def test_a_natural_20_always_succeeds():
    # str 1 (-5) + proficiency 2 + 20 = 17 against desperate 20.
    resolution, _ = check(
        Dice(replay=[20]),
        strength=1,
        skill="athletics",
        circumstance="desperate",
    )

    assert resolution.working.roll.value < resolution.working.difficulty.value
    assert (resolution.verdict, resolution.critical) == (Verdict.SUCCESS, True)


def test_a_natural_1_always_fails():
    # str 30 (+10) + proficiency 2 + 1 = 13 against favourable 10.
    resolution, _ = check(
        Dice(replay=[1]),
        strength=30,
        skill="athletics",
        circumstance="favourable",
    )

    assert resolution.working.roll.value >= resolution.working.difficulty.value
    assert (resolution.verdict, resolution.critical) == (Verdict.FAILURE, True)


@pytest.mark.parametrize(
    ("face", "verdict", "margin"),
    [(13, Verdict.SUCCESS, "succeeded"), (12, Verdict.FAILURE, "failed")],
)
def test_an_unopposed_check_meets_the_base_difficulty(face, verdict, margin):
    # d20 + str 0 + proficiency 2 against standard 15.
    resolution, _ = check(Dice(replay=[face]), skill="athletics")

    assert resolution.working.difficulty.value == 15
    assert (resolution.verdict, resolution.critical, resolution.margin) == (
        verdict,
        False,
        margin,
    )


def test_an_opposed_check_reads_the_target():
    resolution, _ = check(
        Dice(replay=[10]),
        skill="persuasion",
        target="npc.odo",
        circumstance="favourable",
    )

    assert [
        (line.term, line.value)
        for line in resolution.working.difficulty.working
    ] == [
        ("const", 10),
        ("wis mod (target)", 2),
        ("attitude hostile (target)", 5),
        ("circumstance favourable", -5),
    ]


def test_the_resolution_event_working_matches_its_total():
    _, ctx = check(Dice(replay=[11]), skill="athletics")

    [event] = [e for e in ctx.events if e.type == RESOLUTION]
    roll = event.data["working"]["roll"]
    assert sum(line["value"] for line in roll["working"]) == roll["value"] == 13
    assert event.rolls == [11]


def damage_odo(amount: int):
    return leaf("damage", target="npc.odo", amount=amount)


@pytest.mark.parametrize(
    ("face", "hp"), [(20, 8 - 3), (15, 8 - 1), (1, 8 - 2), (5, 8 - 2)]
)
def test_a_missing_critical_branch_runs_the_normal_branch(face, hp):
    tree = resolve(
        "check",
        on_success=damage_odo(1),
        on_failure=damage_odo(2),
        actor="pc.hero",
        skill="athletics",
    )
    tree["on_critical_success"] = damage_odo(3)
    ctx = context(state(), Dice(replay=[face]))

    run(parse_tree(tree), ctx)

    assert ctx.state.get("npc.odo").number("hp") == hp


def test_branch_effects_join_the_resolution_with_health_labels():
    tree = resolve(
        "check", on_success=damage_odo(8), actor="pc.hero", skill="athletics"
    )
    ctx = context(state(), Dice(replay=[18]))

    run(parse_tree(tree), ctx)

    [resolution] = resolutions_in(ctx)
    assert [r.effect for r in resolution.effects] == ["damage"]
    assert resolution.health["npc.odo"].model_dump() == {
        "before": "up",
        "after": "defeated",
    }
    resolution, damage, settled = ctx.events
    assert damage.caused_by == resolution.id
    assert settled.type == RESOLUTION_SETTLED
    assert settled.data["resolution_id"] == resolution.id
    assert settled.data["effect_events"] == [damage.id]


@pytest.mark.parametrize(
    ("params", "reason"),
    [
        ({"skill": "juggling"}, "unknown_skill"),
        ({"skill": "athletics", "circumstance": "dire"}, "unknown_label"),
        ({"skill": "athletics", "target": "npc.nobody"}, "unknown_target"),
        ({"skill": "athletics", "luck": 3}, "bad_params"),
    ],
)
def test_check_refusals(params, reason):
    ctx = context(state(), Dice(seed=1))

    with pytest.raises(TreeRefused) as refused:
        run(parse_tree(resolve("check", actor="pc.hero", **params)), ctx)

    assert refused.value.refusal.reason == reason
    assert ctx.events == []
