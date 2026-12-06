from tabletop_gm.core.entity import Entity
from tabletop_gm.core.state import GameState
from tabletop_gm.ruleset.translate import Translator
from tests.unit.ruleset.helpers import ruleset


def state(hp: int) -> GameState:
    s = GameState()
    s.add(
        Entity.model_validate(
            {
                "id": "npc.goblin",
                "type": "character",
                "name": "g",
                "attributes": {"hp": hp, "max_hp": 10},
            }
        )
    )
    s.add(
        Entity.model_validate(
            {
                "id": "feat.gate",
                "type": "feature",
                "name": "gate",
                "attributes": {"open": False},
            }
        )
    )
    return s


def translator(split_at: int) -> Translator:
    # A two-label health scale, to show the builder reads labels.yaml.
    return Translator(
        ruleset(
            labels={
                "health": {
                    "type": "range",
                    "measure": "percent",
                    "labels": {
                        "up": {"description": "standing", "min": split_at},
                        "down": {"description": "fallen", "max": split_at - 1},
                    },
                }
            }
        )
    )


def test_health_changes_use_the_translation_layer():
    changes = translator(50).health_changes(state(10), state(4), ["npc.goblin"])

    assert changes["npc.goblin"].model_dump() == {
        "before": "up",
        "after": "down",
    }


def test_moving_the_threshold_moves_the_label():
    changes = translator(30).health_changes(state(10), state(4), ["npc.goblin"])

    assert changes["npc.goblin"].after == "up"


def test_entities_without_hp_are_left_out():
    changes = translator(50).health_changes(
        state(10), state(4), ["feat.gate", "npc.goblin", "npc.ghost"]
    )

    assert list(changes) == ["npc.goblin"]
