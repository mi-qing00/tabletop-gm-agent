from tabletop_gm.core.combat import (
    NO_ACTION_LEFT,
    NO_MOVE_LEFT,
    Combat,
    Cost,
    Used,
)


def test_walking_up_and_attacking_is_one_turn():
    used = Used().spend(Cost.MOVE).spend(Cost.ACTION)

    assert used.done


def test_a_second_attack_in_the_same_turn_is_refused():
    used = Used().spend(Cost.ACTION)

    assert used.refusal(Cost.ACTION) == NO_ACTION_LEFT
    assert not used.done


def test_a_second_move_without_dashing_is_refused():
    assert Used().spend(Cost.MOVE).refusal(Cost.MOVE) == NO_MOVE_LEFT


def test_dashing_from_far_to_engaged_leaves_no_action():
    used = Used().spend(Cost.MOVE)  # far to near
    used = used.spend(Cost.ACTION, grants_move=True)  # dash
    assert used.refusal(Cost.MOVE) is None
    used = used.spend(Cost.MOVE)  # near to engaged

    assert used.refusal(Cost.ACTION) == NO_ACTION_LEFT
    assert used.done


def test_free_commands_cost_nothing():
    used = Used().spend(Cost.MOVE).spend(Cost.ACTION)

    assert used.refusal(Cost.FREE) is None
    assert used.spend(Cost.FREE) == used


def test_advancing_skips_those_who_cannot_act_and_counts_rounds():
    combat = Combat(order=("a", "b", "c"), current="a", used=Used(action=True))

    second = combat.advance(lambda e: e != "b")
    third = second.advance(lambda e: e != "b")

    assert (second.current, second.round, second.used) == ("c", 1, Used())
    assert (third.current, third.round) == ("a", 2)


def test_advancing_when_nobody_can_act_changes_nothing():
    combat = Combat(order=("a", "b"), current="a")

    assert combat.advance(lambda e: False) == combat
