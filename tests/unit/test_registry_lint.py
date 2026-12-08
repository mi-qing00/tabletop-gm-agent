"""`gm-lint` checks names against the filled registries (ADR 0033, T8a)."""

import shutil
from pathlib import Path

import pytest

from tabletop_gm.registry_lint import main
from tests.conftest import ROOT

ODO = "worlds/thornfield/entities/odo.yaml"
MODES = "rulesets/basic/modes.yaml"


@pytest.fixture
def content(tmp_path: Path) -> Path:
    copied = tmp_path / "content"
    shutil.copytree(ROOT / "content", copied)
    return copied


def edit(content: Path, name: str, old: str, new: str) -> None:
    path = content / name
    text = path.read_text()
    assert old in text
    path.write_text(text.replace(old, new))


def lint_output(content: Path, capsys: pytest.CaptureFixture[str]) -> str:
    assert main([str(content)]) == 1
    return capsys.readouterr().out


def test_a_misspelt_mode_order_fails_naming_the_file(content, capsys):
    edit(content, MODES, "order: initiative", "order: initiativ")

    out = lint_output(content, capsys)

    assert "modes.yaml: mode 'combat': order 'initiativ' is not registered" in (
        out
    )


def test_an_unknown_controller_fails_naming_the_file(content, capsys):
    edit(content, ODO, "controller: gm_agent", "controller: gm_agnet")

    out = lint_output(content, capsys)

    assert "odo.yaml: controller 'gm_agnet' of 'npc.odo'" in out


def test_a_gm_character_without_a_menu_fails(content, capsys):
    edit(content, ODO, "menu: [talk, tell, refuse]\n", "")

    out = lint_output(content, capsys)

    assert "odo.yaml: 'npc.odo' is not player-controlled, so it needs" in out


def test_the_shipped_content_passes(capsys):
    assert main([str(ROOT / "content")]) == 0
    assert "content OK" in capsys.readouterr().out


INSPECT = "modules/knowledge/commands/inspect.yaml"
ATTACK = "rulesets/basic/commands/attack.yaml"


def test_a_branch_on_a_delegating_procedure_fails_naming_the_file(
    content, capsys
):
    # Design: inspect hands back one resolution per skill, so a branch on
    # its node would never run (ADR 0026 amendment).
    path = content / INSPECT
    path.write_text(
        path.read_text() + "  on_success: {type: sequence, steps: []}\n"
    )

    out = lint_output(content, capsys)

    assert "inspect.yaml: procedure 'inspect' delegates" in out
    assert "remove on_success" in out


def test_a_settling_procedure_without_both_branches_fails(content, capsys):
    text = (content / ATTACK).read_text()
    start = text.index("  on_failure:")
    (content / ATTACK).write_text(text[:start])

    out = lint_output(content, capsys)

    assert "attack.yaml: procedure 'attack' needs both on_success" in out
