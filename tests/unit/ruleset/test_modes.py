"""Modes: the loader checks each mode's player turn (ADR 0032 amendment)."""

import pytest
from pydantic import ValidationError

from tabletop_gm.ruleset.modes import PER_MESSAGE, UNTIL_SPENT, Mode


def test_a_mode_takes_either_player_turn():
    for player_turn in (PER_MESSAGE, UNTIL_SPENT):
        mode = Mode(order="initiative", budget="none", player_turn=player_turn)
        assert mode.player_turn == player_turn


def test_an_unknown_player_turn_is_refused_at_load():
    with pytest.raises(ValidationError, match="player_turn"):
        Mode.model_validate(
            {"order": "initiative", "budget": "none", "player_turn": "forever"}
        )


def test_a_mode_without_a_player_turn_is_refused_at_load():
    with pytest.raises(ValidationError, match="player_turn"):
        Mode.model_validate({"order": "initiative", "budget": "none"})
