"""Persona cards (M3 plan, T11)."""

import pytest

from tabletop_gm.core.entity import Entity
from tabletop_gm.ruleset.content import World, WorldInfo
from tabletop_gm.ruleset.persona import (
    PERSONA_SECTIONS,
    BadPersona,
    load_persona,
    parse_persona,
    persona_problems,
)

CARD = "\n".join(f"## {s}\n{s} text." for s in PERSONA_SECTIONS)


def test_a_card_splits_into_its_sections():
    sections = parse_persona("# Odo\nintro\n" + CARD)

    assert list(sections) == list(PERSONA_SECTIONS)
    assert sections["Voice"] == "Voice text."


def test_a_well_formed_card_has_no_problems():
    assert persona_problems(CARD) == []


def test_an_empty_or_unknown_section_is_a_problem():
    card = CARD.replace("Wants text.", "") + "\n## Secrets\nnone"

    problems = persona_problems(card)

    assert "section 'Wants' is empty" in problems
    assert any("'Secrets' is not one of" in p for p in problems)


def test_only_characters_have_a_persona():
    with pytest.raises(ValueError, match="only characters have a persona"):
        Entity(id="item.x", type="item", name="x", persona="personas/x.md")


def test_loading_a_malformed_card_names_the_file(tmp_path):
    (tmp_path / "odo.md").write_text("## Who\nsomeone")
    world = World(
        info=WorldInfo(id="w", version="1", ruleset="basic"),
        entities=[],
        folder=tmp_path,
    )
    odo = Entity(id="npc.odo", type="character", name="Odo", persona="odo.md")

    with pytest.raises(BadPersona, match=r"odo\.md"):
        load_persona(world, odo)
