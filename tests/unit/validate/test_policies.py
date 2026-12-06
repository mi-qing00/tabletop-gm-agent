from tabletop_gm.core.entity import Entity
from tabletop_gm.ruleset.content import load_ruleset, load_world
from tabletop_gm.validate.policies import policy_for
from tests.conftest import ROOT
from tests.unit.ruleset.helpers import character, ruleset, world


def odo(**fields) -> Entity:
    data = character("npc.odo", controller="gm", **fields)
    return Entity.model_validate(data)


def test_a_tag_alone_forbids_harmful_commands():
    protected = odo(tags=[{"name": "protected"}])

    assert policy_for(protected, "harmful", ruleset(), world()) == "forbid"


def test_the_shipped_odo_is_protected_through_his_tag():
    thornfield = load_world(ROOT / "content/worlds/thornfield")
    basic = load_ruleset(ROOT / "content/rulesets/basic")
    [shipped] = [
        e.entity for e in thornfield.entities if e.entity.id == "npc.odo"
    ]

    assert dict(shipped.policies) == {}
    assert policy_for(shipped, "harmful", basic, thornfield) == "forbid"


def test_the_entity_policy_beats_the_tag():
    entity = odo(tags=[{"name": "protected"}], policies={"harmful": "allow"})

    assert policy_for(entity, "harmful", ruleset(), world()) == "allow"


def test_the_tag_beats_the_world_default():
    protected = odo(tags=[{"name": "protected"}])
    permissive = world()
    permissive.policies["harmful"] = "allow_with_consequences"

    assert policy_for(protected, "harmful", ruleset(), permissive) == "forbid"


def test_the_world_default_applies_without_entity_or_tag_policy():
    strict = world()
    strict.policies["harmful"] = "allow_with_consequences"

    result = policy_for(odo(), "harmful", ruleset(), strict)

    assert result == "allow_with_consequences"


def test_nothing_set_means_allow():
    assert policy_for(odo(), "harmful", ruleset(), world()) == "allow"


def test_the_stricter_of_two_tags_wins():
    rules = ruleset(
        tags={
            "watched": {
                "description": "w",
                "grants_policy": {"harmful": "allow_with_consequences"},
            },
            "protected": {
                "description": "p",
                "grants_policy": {"harmful": "forbid"},
            },
        }
    )
    entity = odo(tags=[{"name": "watched"}, {"name": "protected"}])

    assert policy_for(entity, "harmful", rules, world()) == "forbid"
