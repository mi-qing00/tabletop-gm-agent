from pathlib import Path

import pytest

# Registers the lint rules that need every registry, as `gm-lint` does, so
# lint tests see the same rules whatever order they run in (ADR 0033).
import tabletop_gm.registry_lint as registry_lint
from tabletop_gm.core.entity import Controller, Entity, EntityType
from tabletop_gm.core.state import GameState

__all__ = ["registry_lint"]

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
            controller="gm",
            attributes={"hp": 7, "max_hp": 7},
        )
    )
    s.add(Entity(id="feat.gate", type=EntityType.FEATURE, name="gate"))
    return s
