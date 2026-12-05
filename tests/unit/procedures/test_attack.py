import pytest

from tabletop_gm.core.dice import Dice
from tabletop_gm.core.entity import DEFEATED, LOCATION, WIELDING, Tag
from tabletop_gm.core.resolution import Verdict
from tabletop_gm.core.state import Band
from tabletop_gm.effects.interpreter import TreeRefused, resolutions_in, run
from tabletop_gm.effects.tree import parse_tree
from tabletop_gm.procedures import PROCEDURES
from tests.unit.effects.helpers import entity, make_state
from tests.unit.procedures.helpers import context, resolve

HERE = {LOCATION: "loc.room"}


def state(band: Band = Band.ENGAGED, weapon: str | None = "item.sword"):
    hero_relations = {**HERE, WIELDING: weapon} if weapon else HERE
    return make_state(
        entity("loc.room", "location"),
        entity(
            "pc.hero",
            attributes={
                "str": 12,
                "dex": 16,
                "level": 1,
                "hp": 10,
                "max_hp": 10,
            },
            inventory=["item.sword", "item.knife"],
            relations=hero_relations,
        ),
        entity(
            "npc.goblin",
            attributes={"hp": 7, "max_hp": 7, "ac": 13, "str": 8, "dex": 14},
            relations=HERE,
        ),
        entity(
            "item.sword", "item", attributes={"damage": "1d8", "finesse": False}
        ),
        entity(
            "item.knife",
            "item",
            attributes={"damage": "1d4+1", "finesse": True},
        ),
        bands={("pc.hero", "npc.goblin"): band},
    )


def attack(dice: Dice, **kwargs):
    ctx = context(state(**kwargs), dice)
    run(
        parse_tree(resolve("attack", actor="pc.hero", target="npc.goblin")), ctx
    )
    [resolution] = resolutions_in(ctx)
    return resolution, ctx


def test_a_hit_rolls_weapon_damage_plus_the_ability_modifier():
    # d20 12 + str 1 + proficiency 2 = 15 vs ac 13; 1d8 shows 3, + str 1.
    resolution, ctx = attack(Dice(replay=[12, 3]))

    assert (resolution.verdict, resolution.critical) == (Verdict.SUCCESS, False)
    assert resolution.working.roll.value == 15
    assert resolution.working.damage.value == 4
    assert resolution.rolls == (12, 3)
    assert ctx.state.get("npc.goblin").number("hp") == 3
    assert resolution.blow == "heavy"
    assert resolution.health["npc.goblin"].after == "up"


def test_a_miss_does_no_damage():
    resolution, ctx = attack(Dice(replay=[9]))

    assert resolution.verdict == Verdict.FAILURE
    assert resolution.effects == () and resolution.blow is None
    assert ctx.state.get("npc.goblin").number("hp") == 7


def test_a_critical_hit_rolls_twice_the_dice_but_not_the_modifier():
    resolution, _ = attack(Dice(replay=[20, 2, 5]))

    assert resolution.critical
    assert resolution.rolls == (20, 2, 5)
    assert [
        (line.term, line.value) for line in resolution.working.damage.working
    ] == [("1d8 doubled", 7), ("str mod (actor)", 1)]


def test_a_finesse_weapon_uses_dexterity():
    resolution, _ = attack(Dice(replay=[10, 1]), weapon="item.knife")

    assert ("dex mod (actor)", 3) in [
        (line.term, line.value) for line in resolution.working.roll.working
    ]
    # 1d4+1 shows 1 + 1, + dex 3.
    assert resolution.working.damage.value == 5


def test_unarmed_damage_is_one_plus_strength():
    resolution, _ = attack(Dice(replay=[15]), weapon=None)

    assert resolution.working.damage.value == 1 + 1
    assert resolution.rolls == (15,)


def test_reaching_zero_hp_adds_defeated():
    resolution, ctx = attack(Dice(replay=[15, 8]))

    assert ctx.state.get("npc.goblin").has_tag(DEFEATED)
    assert resolution.health["npc.goblin"].model_dump() == {
        "before": "up",
        "after": "defeated",
    }


@pytest.mark.parametrize("seed", [1, 2, 3, 42])
def test_seeded_attacks_give_the_same_result_every_run(seed):
    first, _ = attack(Dice(seed=seed))
    second, _ = attack(Dice(seed=seed))

    assert first == second


def refusal_reason(test_state) -> str:
    ctx = context(test_state, Dice(seed=1))
    with pytest.raises(TreeRefused) as refused:
        run(
            parse_tree(resolve("attack", actor="pc.hero", target="npc.goblin")),
            ctx,
        )
    return refused.value.refusal.reason


@pytest.mark.parametrize("band", [Band.NEAR, Band.FAR])
def test_attacking_from_near_or_far_is_refused(band):
    assert refusal_reason(state(band=band)) == "not_engaged"


def test_attacking_a_defeated_target_is_refused():
    test_state = state()
    goblin = test_state.get("npc.goblin")
    test_state.replace(goblin.with_tags(Tag(name=DEFEATED)))

    assert refusal_reason(test_state) == "target_defeated"


def test_attacking_someone_elsewhere_is_not_engaged():
    test_state = state()
    test_state.replace(
        test_state.get("npc.goblin").with_relations(location=None)
    )

    assert refusal_reason(test_state) == "not_engaged"


def test_attack_is_harmful():
    assert "harmful" in PROCEDURES.get("attack").categories
