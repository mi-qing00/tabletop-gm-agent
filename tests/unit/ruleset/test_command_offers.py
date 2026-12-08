"""Who a command is for and in which modes (ADR 0035 amendment)."""

import pytest

from tabletop_gm.ruleset.commands import CommandFile


def _command(**more) -> CommandFile:
    return CommandFile.model_validate(
        {
            "name": "dash",
            "description": "move again",
            "cost": "action",
            "params": {"actor": "character"},
            "tree": {"type": "sequence", "steps": []},
            **more,
        }
    )


def test_a_command_is_for_anyone_in_every_mode_by_default():
    command = _command()

    assert command.offered("player", "freeform")
    assert command.offered("gm", None)


@pytest.mark.parametrize(("user", "offered"), [("gm", True), ("player", False)])
def test_a_gm_command_is_offered_only_to_gm_characters(user, offered):
    assert _command(**{"for": "gm"}).offered(user, "freeform") is offered


def test_a_combat_command_is_not_offered_in_freeform():
    command = _command(modes=["combat"])

    assert command.offered("player", "combat")
    assert not command.offered("player", "freeform")
