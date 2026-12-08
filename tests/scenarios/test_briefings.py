"""Briefings rendered along the v5 adventure (M3 plan, T10).

Design: like the scenario tests, these read content/ to play it.
"""

import re

import pytest

from tabletop_gm.agents.prompt import load_prompt
from tabletop_gm.briefings import (
    DEFAULT_MOMENTS,
    INTERPRETER,
    NARRATOR,
    ROLES,
    SIZE_REPORT,
    STRESS,
    VERSION,
    Briefed,
    render,
)

AUTHOR_ID = re.compile(r"\b(?:pc|npc|item|loc|feat|tpl)\.\w+")
"""What an author id looks like."""
NUMBER = re.compile(r"(?<!\w)\d+")
"""A number on its own; `basket_2` is a handle, not a number."""
STORY_NUMBER = re.compile(r"\b(?:price|coins)(?::| is) \d+")
"""A disclosed story number, which a briefing may say."""
BEFORE_TELLING = 2
"""Messages played before Odo tells the price: walk, then a refused buy."""


@pytest.fixture(scope="module")
def out(tmp_path_factory):
    return tmp_path_factory.mktemp("briefings")


@pytest.fixture(scope="module")
def briefed(out) -> list[Briefed]:
    moments = dict(DEFAULT_MOMENTS["v5"])
    moments |= {f"early{n}": n for n in range(BEFORE_TELLING + 1)}
    return render("v5", moments, out)


def _block(text: str, title: str) -> str:
    for part in text.split("## ")[1:]:
        head, _, body = part.partition("\n")
        if head == title:
            return body
    return ""


@pytest.mark.parametrize("role", ROLES)
def test_each_roles_prompt_loads(role):
    config = load_prompt(role, VERSION)

    assert config.briefing


def test_every_moment_has_an_interpreter_and_a_narrator(briefed):
    for moment in [*DEFAULT_MOMENTS["v5"], STRESS]:
        roles = {b.role for b in briefed if b.moment == moment}
        assert {INTERPRETER, NARRATOR} <= roles


def test_no_briefing_names_an_author_id(briefed):
    for b in briefed:
        assert not AUTHOR_ID.search(b.prompt.user), (b.moment, b.role)


def test_no_briefing_says_a_mechanics_number(briefed):
    for b in briefed:
        told = STORY_NUMBER.sub("", b.prompt.user)
        assert not NUMBER.search(told), (b.moment, b.role, told)


def test_the_goblin_behind_the_pillar_is_not_in_view(briefed):
    [cave] = [
        b for b in briefed if b.moment == "cave" and b.role == INTERPRETER
    ]

    in_view = _block(cave.prompt.user, "In view")
    assert "pillar" in in_view
    assert "goblin" not in in_view


def test_the_goblin_is_in_view_once_combat_starts(briefed):
    [combat] = [
        b for b in briefed if b.moment == "combat" and b.role == INTERPRETER
    ]

    assert "goblin" in _block(combat.prompt.user, "In view")


def test_the_traveler_learns_the_price_only_when_told(briefed):
    early = {f"early{n}" for n in range(BEFORE_TELLING + 1)}
    travelers = [
        b for b in briefed if b.moment in early and b.role != "roleplay"
    ]
    [told] = [b for b in briefed if b.moment == "odo" and b.role == NARRATOR]

    assert travelers
    for b in travelers:
        assert not STORY_NUMBER.search(b.prompt.user), b.moment
    assert "learned: sword's price is 10" in told.prompt.user


def test_the_size_report_covers_every_briefing(briefed, out):
    report = (out / SIZE_REPORT).read_text(encoding="utf-8")

    for b in briefed:
        for size in b.prompt.sizes:
            assert f"| {b.moment} | {b.role} |" in report
            assert f"| {size.name} |" in report
    assert (out / STRESS / f"{INTERPRETER}.md").exists()
