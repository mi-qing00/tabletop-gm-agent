import shutil
from pathlib import Path

from tabletop_gm.ruleset.lint import lint, main
from tests.conftest import ROOT


def test_shipped_content_is_clean():
    assert lint(ROOT / "content") == []


def copy_content(tmp_path: Path) -> Path:
    target = tmp_path / "content"
    shutil.copytree(ROOT / "content", target)
    return target


def test_a_misspelt_tag_is_reported_with_its_file(tmp_path):
    content = copy_content(tmp_path)
    odo = content / "worlds/thornfield/entities/odo.yaml"
    odo.write_text(odo.read_text().replace("name: protected", "name: protectd"))
    [problem] = lint(content)
    assert "odo.yaml" in problem and "tag 'protectd' is not defined" in problem


def test_an_unknown_relation_target_is_reported(tmp_path):
    content = copy_content(tmp_path)
    # Design: a placement sets `location`, so the parent relation is the
    # one a content file still declares (ADR 0031).
    town = content / "worlds/thornfield/entities/thornfield.yaml"
    town.unlink()
    problems = lint(content)
    assert any(
        "points to unknown entity 'loc.thornfield'" in p for p in problems
    )


def test_the_command_exits_non_zero_on_problems(tmp_path, capsys):
    content = copy_content(tmp_path)
    (content / "worlds/thornfield/entities/square.yaml").unlink()
    assert main([str(content)]) == 1
    assert "problem(s)" in capsys.readouterr().out


def test_a_duplicate_key_in_content_is_reported(tmp_path):
    content = copy_content(tmp_path)
    odo = content / "worlds/thornfield/entities/odo.yaml"
    odo.write_text(odo.read_text() + "name: Bob\n")

    [problem] = lint(content)

    assert "odo.yaml" in problem and "'name' appears twice" in problem


def test_a_taken_copy_id_in_content_is_reported_naming_the_file(tmp_path):
    content = copy_content(tmp_path)
    cave = content / "worlds/thornfield/entities/cave.yaml"
    cave.write_text(
        cave.read_text().replace("id: npc.goblin", "id: npc.odo")
    )

    [problem] = lint(content)

    assert "cave.yaml: layout[1] id 'npc.odo' is already taken" in problem


def test_a_command_offered_in_an_unknown_mode_is_reported(tmp_path):
    content = copy_content(tmp_path)
    dash = content / "rulesets/basic/commands/dash.yaml"
    dash.write_text(dash.read_text().replace("[combat]", "[combta]"))
    [problem] = lint(content)
    assert "dash.yaml" in problem and "mode 'combta'" in problem


def test_a_gm_agent_without_a_persona_is_reported(tmp_path):
    content = copy_content(tmp_path)
    odo = content / "worlds/thornfield/entities/odo.yaml"
    odo.write_text(odo.read_text().replace("persona: personas/odo.md\n", ""))
    [problem] = lint(content)
    assert "odo.yaml" in problem and "needs a `persona` card" in problem


def test_a_missing_persona_card_is_reported(tmp_path):
    content = copy_content(tmp_path)
    (content / "worlds/thornfield/personas/odo.md").unlink()
    [problem] = lint(content)
    assert "'personas/odo.md'" in problem and "does not exist" in problem


def test_a_persona_card_missing_a_section_is_reported(tmp_path):
    content = copy_content(tmp_path)
    card = content / "worlds/thornfield/personas/odo.md"
    card.write_text(card.read_text().replace("## Fears", "## Worries"))
    problems = lint(content)
    assert any("section 'Fears' is missing" in p for p in problems)
    assert all("odo.md" in p for p in problems)
