"""Briefings rendered along the v5 adventure (M3 plan, T10).

Design: like the scenario tests, these read content/ to play it.
"""

import re

import pytest

from tabletop_gm.agents.prompt import load_prompt
from tabletop_gm.briefing.blocks import BRIEFING_BLOCKS, STRUCTURED
from tabletop_gm.briefing.sources import resolve_fact_handle
from tabletop_gm.briefings import (
    DEFAULT_MOMENTS,
    INTERPRETER,
    NARRATOR,
    ROLEPLAY,
    ROLES,
    SIZE_REPORT,
    STRESS,
    VERSION,
    Briefed,
    render,
)
from tabletop_gm.effects.base import Refusal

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


def _one(briefed, moment: str, role: str) -> Briefed:
    [found] = [b for b in briefed if b.moment == moment and b.role == role]
    return found


# --- T10a: from the review of the first samples --------------------------


def test_the_freeform_catalogue_lists_only_what_the_traveler_may_use(
    briefed,
):
    square = _block(
        _one(briefed, "square", INTERPRETER).prompt.user, "Commands"
    )

    listed = {line[2:].split(":")[0] for line in square.splitlines()}
    assert "walk" in listed and "buy" in listed
    assert not listed & {"refuse", "flee", "dash", "end_turn"}


def test_combat_offers_the_combat_commands(briefed):
    combat = _block(
        _one(briefed, "combat", INTERPRETER).prompt.user, "Commands"
    )

    assert "- dash:" in combat and "- end_turn:" in combat


def test_no_block_is_over_budget_anywhere(briefed):
    for b in briefed:
        assert b.prompt.over_budget == [], (b.moment, b.role)


def test_the_stress_room_keeps_every_handle_in_view(briefed):
    for b in briefed:
        if b.moment != STRESS:
            continue
        in_view = _block(b.prompt.user, "In view")
        for seen in b.sources.view.perception.entities:
            carried = b.sources.state.holder_of(seen.entity) == b.sources.actor
            if seen.visible and not carried:
                assert seen.handle in in_view, (b.role, seen.handle)


def test_far_unknown_items_collapse_when_over_budget(briefed):
    stress = _one(briefed, STRESS, INTERPRETER).sources
    block = BRIEFING_BLOCKS.get("in_view")
    tight = 150

    text = block.render(stress, STRUCTURED, tight)

    assert "- also far: " in text
    for seen in stress.view.perception.entities:
        if seen.visible:
            assert seen.handle in text
    for line in text.splitlines():
        if line.startswith("- also"):
            assert "villager" not in line  # characters never collapse


def test_the_traveler_does_not_see_what_it_carries_in_view(briefed):
    combat = _one(briefed, "combat", INTERPRETER).prompt.user

    assert "sword" not in _block(combat, "In view")
    assert "wielding: sword (price: 10 [sword.price])" in combat


def test_odo_is_told_the_refused_buy_and_can_name_the_price(briefed):
    odo = _one(briefed, "odo", ROLEPLAY)

    reacting = _block(odo.prompt.user, "Why you act now")
    assert "asked to buy your sword without knowing its price" in reacting
    assert "[sword.price]" in odo.prompt.user
    assert resolve_fact_handle(odo.sources.view, "sword.price") == (
        "item.sword.price"
    )


def test_a_fact_handle_the_teller_does_not_know_is_refused(briefed):
    traveler = _one(briefed, "square", INTERPRETER).sources.view

    refused = resolve_fact_handle(traveler, "sword.price")

    assert isinstance(refused, Refusal)
    assert refused.reason == "unknown_fact"


def test_a_place_known_by_name_is_named_the_same_everywhere(briefed):
    combat = _one(briefed, "combat", INTERPRETER)
    view = combat.sources.view
    [west] = view.perception.here.exits

    assert west.to == "the road past the eastern gate"
    about_road = [
        k.about for k in view.known if k.ref.startswith(f"{west.location}.")
    ]
    assert about_road and set(about_road) == {west.to}
    assert f"exit west: {west.to}" in combat.prompt.user
    assert f"- {west.to}: " in _block(combat.prompt.user, "Known elsewhere")


def test_self_knowledge_is_grouped(briefed):
    odo = _block(
        _one(briefed, "odo", ROLEPLAY).prompt.user, "What you know of yourself"
    )

    seen, known, secrets = odo.strip().split("\n\n")
    assert seen.startswith("How others see you:")
    assert known.startswith("What you know:") and "[lair]" in known
    assert (
        secrets.startswith("Your secrets") and "map of the village" in secrets
    )
