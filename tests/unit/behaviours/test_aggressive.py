from tabletop_gm.behaviours import BEHAVIOURS, Choice
from tabletop_gm.core.entity import DEFEATED, LOCATION, Tag
from tabletop_gm.core.state import Band
from tests.unit.effects.helpers import entity, make_state

CAVE = {"relations": {LOCATION: "loc.cave"}}
aggressive = BEHAVIOURS.get("aggressive")


def state(band: Band | None, *extra):
    return make_state(
        entity("loc.cave", "location"),
        entity("pc.hero", controller="player", **CAVE),
        entity("npc.goblin", controller="gm", **CAVE),
        *extra,
        bands={("pc.hero", "npc.goblin"): band} if band else {},
    )


def test_aggressive_walks_until_engaged_then_attacks():
    assert aggressive(state(None), "npc.goblin") == Choice(
        command="walk", args={"toward": "pc.hero"}
    )
    assert aggressive(state(Band.NEAR), "npc.goblin") == Choice(
        command="walk", args={"toward": "pc.hero"}
    )
    assert aggressive(state(Band.ENGAGED), "npc.goblin") == Choice(
        command="attack", args={"target": "pc.hero"}
    )


def test_aggressive_picks_the_nearest_player():
    other = entity("pc.aaron", controller="player", **CAVE)
    s = state(Band.NEAR, other)

    assert aggressive(s, "npc.goblin").args == {"toward": "pc.hero"}


def test_aggressive_ignores_defeated_players_and_rests_without_targets():
    s = state(Band.ENGAGED)
    s.replace(s.get("pc.hero").with_tags(Tag(name=DEFEATED)))

    assert aggressive(s, "npc.goblin") is None
