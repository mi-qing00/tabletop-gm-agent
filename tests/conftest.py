from pathlib import Path

import pytest

from tabletop_gm.core.entity import Controller, Entity, EntityType
from tabletop_gm.core.state import GameState

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def state() -> GameState:
    """A tiny hand-built state: no content files, so tests don't need YAML."""
    s = GameState()
    s.add(
        Entity(
            id="pc.hero",
            type=EntityType.CHARACTER,
            name="hero",
            controller=Controller.PLAYER,
            attributes={"hp": 10, "max_hp": 10},
        )
    )
    s.add(
        Entity(
            id="npc.goblin",
            type=EntityType.CHARACTER,
            name="goblin",
            controller=Controller.GM,
            attributes={"hp": 7, "max_hp": 7},
        )
    )
    s.add(Entity(id="feat.gate", type=EntityType.FEATURE, name="gate"))
    return s
