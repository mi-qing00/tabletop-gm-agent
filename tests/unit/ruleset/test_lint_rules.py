"""Each lint rule triggered on its own; every other rule stays quiet."""

from tabletop_gm.ruleset.lint import LINT_RULES, problems_in
from tests.unit.ruleset.helpers import character, ruleset, world


def test_a_clean_world_has_no_problems():
    assert problems_in(ruleset(), world(character())) == []


def test_every_ported_rule_is_registered():
    assert {
        "duplicate_ids",
        "unknown_relation_targets",
        "unknown_tags",
        "character_needs_controller",
        "character_needs_abilities",
        "controller_only_on_characters",
        "ruleset_mismatch",
        "player_controlled_entity",
    } <= set(LINT_RULES.names())


def test_duplicate_ids():
    [problem] = problems_in(ruleset(), world(character(), character()))

    assert "id 'pc.hero' is already used" in problem


def test_unknown_relation_targets():
    hero = character(relations={"friend": "npc.nobody"})

    [problem] = problems_in(ruleset(), world(hero))

    assert "points to unknown entity 'npc.nobody'" in problem


def test_unknown_tags():
    hero = character(tags=[{"name": "protectd"}])

    [problem] = problems_in(ruleset(), world(hero))

    assert "tag 'protectd' is not defined" in problem


def test_character_needs_controller():
    npc = character("npc.odo", controller=None)

    [problem] = problems_in(ruleset(), world(character(), npc))

    assert "character 'npc.odo' needs a controller" in problem


def test_character_needs_abilities():
    weak = character(attributes={})

    [problem] = problems_in(ruleset(), world(weak))

    assert "missing abilities ['str']" in problem


def test_controller_only_on_characters():
    rock = {
        "id": "feat.rock",
        "type": "feature",
        "name": "r",
        "noun": "rock",
        "controller": "gm",
    }

    [problem] = problems_in(ruleset(), world(character(), rock))

    assert "feat.rock.yaml: only characters have a controller" in problem


def test_ruleset_mismatch():
    [problem] = problems_in(ruleset(), world(character(), ruleset="other"))

    assert "uses ruleset 'other', but 'basic' was loaded" in problem


def test_player_controlled_entity():
    npc = character(
        "npc.odo", controller="gm_agent", menu=[], persona="odo.md"
    )

    [problem] = problems_in(ruleset(), world(npc))

    assert problem == "world: no entity is controlled by the player"


def test_check_modifier_labels():
    rules = ruleset(
        tags={
            "charmed": {
                "description": "c",
                "check_modifier": {"against_source": "favorable"},
            }
        }
    )

    [problem] = problems_in(rules, world(character()))

    assert "tag 'charmed' check_modifier uses 'favorable'" in problem


def test_attitude_on_scale():
    hero = character(attributes={"str": 10, "attitude": "grumpy"})

    [problem] = problems_in(ruleset(), world(hero))

    assert "attitude 'grumpy', which is not on the scale" in problem


def test_an_attitude_on_the_scale_is_fine():
    hero = character(attributes={"str": 10, "attitude": "friendly"})

    assert problems_in(ruleset(), world(hero)) == []


def test_unknown_menu_commands():
    npc = character(
        "npc.odo",
        controller="gm_agent",
        persona="odo.md",
        menu=["haggle"],
        reacts_to={"addressed": "shrug", "harmful_in_view": "join_combat"},
    )

    problems = problems_in(ruleset(), world(character(), npc))

    assert len(problems) == 2
    assert "names command 'haggle'" in problems[0]
    assert "names command 'shrug'" in problems[1]
