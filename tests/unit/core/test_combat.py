"""The combat turn budget in feet (ADR 0024)."""

from tabletop_gm.core.combat import (
    NO_ACTION_LEFT,
    NO_MOVEMENT_LEFT,
    Combat,
    Cost,
    Used,
)

SPEED = 30


def fresh() -> Used:
    return Used(feet_allowed=SPEED)


def test_walking_up_and_attacking_is_one_turn():
    used = fresh().spend(Cost.MOVE, feet=10).spend(Cost.ACTION)

    assert not used.done and used.feet_left == 20
    assert used.spend(Cost.MOVE, feet=20).done


def test_a_second_attack_in_the_same_turn_is_refused():
    used = fresh().spend(Cost.ACTION)

    assert used.refusal(Cost.ACTION) == NO_ACTION_LEFT
    assert not used.done


def test_a_move_with_no_feet_left_is_refused():
    used = fresh().spend(Cost.MOVE, feet=SPEED)

    assert used.refusal(Cost.MOVE) == NO_MOVEMENT_LEFT


def test_movement_may_be_split():
    used = fresh().spend(Cost.MOVE, feet=10).spend(Cost.MOVE, feet=15)

    assert used.refusal(Cost.MOVE) is None and used.feet_left == 5


def test_a_dash_adds_the_speed_again_and_spends_the_action():
    used = fresh().spend(Cost.ACTION, granted=SPEED)

    assert used.feet_left == 60
    assert used.refusal(Cost.ACTION) == NO_ACTION_LEFT
    assert used.spend(Cost.MOVE, feet=60).done


def test_free_commands_cost_nothing():
    used = fresh().spend(Cost.MOVE, feet=5).spend(Cost.ACTION)

    assert used.refusal(Cost.FREE) is None
    assert used.spend(Cost.FREE) == used


def test_advancing_skips_those_who_cannot_act_and_counts_rounds():
    combat = Combat(
        order=("a", "b", "c"),
        current="a",
        used=Used(action_used=True, feet_allowed=30, feet_moved=30),
    )
    speeds = {"a": 30, "b": 25, "c": 40}

    second = combat.advance(lambda e: e != "b", speeds.__getitem__)
    third = second.advance(lambda e: e != "b", speeds.__getitem__)

    assert (second.current, second.round) == ("c", 1)
    assert second.used == Used(feet_allowed=40)
    assert (third.current, third.round) == ("a", 2)


def test_advancing_when_nobody_can_act_changes_nothing():
    combat = Combat(order=("a", "b"), current="a")

    assert combat.advance(lambda e: False, lambda e: SPEED) == combat
