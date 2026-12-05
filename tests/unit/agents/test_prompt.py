import pytest

from tabletop_gm.agents.prompt import (
    BlockToggle,
    PromptConfig,
    PromptError,
    build_prompt,
)


def test_blocks_fill_their_slots(config, view, blocks):
    prompt = build_prompt(config, view, blocks=blocks)

    assert "Present: npc.odo" in prompt.text
    assert "Precedents: bribes work" in prompt.text
    assert prompt.blocks_on == ("scene", "precedents")


def test_a_block_switched_off_leaves_its_slot_empty(config, view, blocks):
    off = config.model_copy(
        update={
            "blocks": {
                **config.blocks,
                "precedents": BlockToggle(enabled=False),
            }
        }
    )

    prompt = build_prompt(off, view, blocks=blocks)

    assert "Precedents" not in prompt.text
    assert prompt.blocks_on == ("scene",)


def test_an_override_beats_the_config(config, view, blocks):
    overrides = {"precedents": BlockToggle(options={"limit": 2})}

    prompt = build_prompt(config, view, overrides, blocks=blocks)

    assert "Precedents: bribes work; no" in prompt.text


def test_the_same_inputs_give_the_same_hash(config, view, blocks):
    first = build_prompt(config, view, blocks=blocks)
    second = build_prompt(config, view, blocks=blocks)

    assert first.sha256 == second.sha256


def test_changing_one_toggle_changes_the_hash(config, view, blocks):
    overrides = {"precedents": BlockToggle(enabled=False)}

    plain = build_prompt(config, view, blocks=blocks)
    toggled = build_prompt(config, view, overrides, blocks=blocks)

    assert plain.sha256 != toggled.sha256


def test_a_prompt_over_budget_raises(config, view, blocks):
    tight = config.model_copy(update={"budget_chars": 10})

    with pytest.raises(PromptError, match="over the budget of 10"):
        build_prompt(tight, view, blocks=blocks)


def test_a_slot_without_a_toggle_raises(config, view, blocks):
    stray = config.model_copy(update={"template": "{{scene}} {{mood}}"})

    with pytest.raises(PromptError, match="mood"):
        build_prompt(stray, view, blocks=blocks)


def test_config_loads_from_prompt_yaml_and_its_template(tmp_path):
    (tmp_path / "chooser.md").write_text("Hi {{scene}}")
    (tmp_path / "prompt.yaml").write_text(
        "template: chooser.md\n"
        "budget_chars: 100\n"
        "blocks:\n"
        "  scene: {enabled: false, options: {limit: 3}}\n"
    )

    config = PromptConfig.from_file(tmp_path / "prompt.yaml")

    assert config.template == "Hi {{scene}}"
    assert config.blocks["scene"] == BlockToggle(
        enabled=False, options={"limit": 3}
    )
