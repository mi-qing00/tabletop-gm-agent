"""The prompt builder: instruction and briefing blocks (ADR 0035)."""

import logging

import pytest

from tabletop_gm.agents.prompt import (
    PROMPT_FILE,
    BadPrompt,
    build_prompt,
    load_prompt,
)
from tabletop_gm.briefing.blocks import BriefingBlock
from tabletop_gm.briefing.sources import Perspective, Sources
from tabletop_gm.core.registry import Registry
from tabletop_gm.ruleset.perspective import Perception
from tabletop_gm.ruleset.translate import Translator
from tests.unit.engine_helpers import RULESET, placed


@pytest.fixture
def blocks() -> Registry[BriefingBlock]:
    local: Registry[BriefingBlock] = Registry("test briefing block")
    local.add(
        "words",
        BriefingBlock(
            "words",
            "Player",
            budget=50,
            structured=lambda s: f"said: {s.player_words}",
            prose=lambda s: f'The player says, "{s.player_words}"',
        ),
    )
    local.add(
        "long",
        BriefingBlock(
            "long",
            "Long",
            budget=2,
            structured=lambda s: "x" * 40,
            prose=lambda s: "y" * 40,
        ),
    )
    local.add(
        "empty",
        BriefingBlock(
            "empty",
            "Empty",
            budget=5,
            structured=lambda s: "",
            prose=lambda s: "",
        ),
    )
    return local


def sources(words: str) -> Sources:
    return Sources(
        state=placed((0, 0), (20, 0)),
        ruleset=RULESET,
        translator=Translator(RULESET),
        view=Perspective("pc.hero", Perception(here=None), [], []),
        player_words=words,
    )


def role(tmp_path, yaml_text: str, **instructions: str):
    folder = tmp_path / "interpreter" / "v1"
    folder.mkdir(parents=True)
    (folder / PROMPT_FILE).write_text(yaml_text)
    for name, text in instructions.items():
        (folder / f"{name}.md").write_text(text)
    return tmp_path


CONFIG = """
instructions: [role.md, form.md]
rendering: structured
briefing:
  - {block: words}
  - {block: empty}
  - {block: long}
reminder: Reply by calling the function.
"""


def test_two_calls_of_a_role_and_version_have_identical_system_messages(
    tmp_path, blocks
):
    root = role(
        tmp_path, CONFIG, role="You read players.", form="Fill the form."
    )
    config = load_prompt("interpreter", "v1", root, blocks)

    first = build_prompt(config, sources("go east"), blocks=blocks)
    second = build_prompt(config, sources("attack the goblin"), blocks=blocks)

    assert (
        first.system == second.system == "You read players.\n\nFill the form."
    )
    assert first.user != second.user
    assert [m.role for m in first.messages] == ["system", "user"]


def test_the_user_message_is_blocks_then_input_then_reminder(tmp_path, blocks):
    config = load_prompt(
        "interpreter", "v1", role(tmp_path, CONFIG, role="r", form="f"), blocks
    )

    prompt = build_prompt(
        config, sources("go east"), task="What do they mean?", blocks=blocks
    )

    assert prompt.user == (
        "## Player\nsaid: go east\n\n## Long\n"
        + "x" * 40
        + "\n\nWhat do they mean?"
        "\n\nReply by calling the function."
    )
    assert [s.name for s in prompt.sizes] == ["words", "long"]


def test_switching_a_block_off_in_yaml_removes_it(tmp_path, blocks):
    off = CONFIG.replace("{block: long}", "{block: long, enabled: false}")
    config = load_prompt(
        "interpreter", "v1", role(tmp_path, off, role="r", form="f"), blocks
    )

    prompt = build_prompt(config, sources("go east"), blocks=blocks)

    assert "## Long" not in prompt.user and "x" * 40 not in prompt.user
    on_again = build_prompt(
        config, sources("go"), overrides={"long": True}, blocks=blocks
    )
    assert "## Long" in on_again.user


def test_a_block_over_budget_is_reported_not_cut(tmp_path, blocks, caplog):
    config = load_prompt(
        "interpreter", "v1", role(tmp_path, CONFIG, role="r", form="f"), blocks
    )

    with caplog.at_level(logging.WARNING):
        prompt = build_prompt(config, sources("go east"), blocks=blocks)

    assert prompt.over_budget == ["long"]
    assert "x" * 40 in prompt.user
    assert "long is 10 tokens, over its budget of 2" in caplog.text


def test_the_yaml_can_change_a_blocks_budget(tmp_path, blocks):
    roomy = CONFIG.replace("{block: long}", "{block: long, budget: 100}")
    config = load_prompt(
        "interpreter", "v1", role(tmp_path, roomy, role="r", form="f"), blocks
    )

    assert build_prompt(config, sources("go"), blocks=blocks).over_budget == []


def test_prose_rendering_uses_each_blocks_prose(tmp_path, blocks):
    prose = CONFIG.replace("rendering: structured", "rendering: prose")
    config = load_prompt(
        "interpreter", "v1", role(tmp_path, prose, role="r", form="f"), blocks
    )

    prompt = build_prompt(config, sources("go east"), blocks=blocks)

    assert 'The player says, "go east"' in prompt.user


def test_an_unknown_block_fails_at_load_naming_the_file(tmp_path, blocks):
    bad = CONFIG.replace("{block: empty}", "{block: weather}")
    root = role(tmp_path, bad, role="r", form="f")

    with pytest.raises(
        BadPrompt, match=r"prompt\.yaml: unknown briefing blocks \['weather'\]"
    ):
        load_prompt("interpreter", "v1", root, blocks)


def test_a_missing_instruction_block_fails_naming_the_file(tmp_path, blocks):
    root = role(tmp_path, CONFIG, role="r")

    with pytest.raises(
        BadPrompt, match=r"instruction block 'form\.md' is missing"
    ):
        load_prompt("interpreter", "v1", root, blocks)
