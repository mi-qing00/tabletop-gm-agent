import importlib
import pkgutil
from collections.abc import Iterator
from pathlib import Path

import pytest

# Registers the lint rules that need every registry, as `gm-lint` does, so
# lint tests see the same rules whatever order they run in (ADR 0033).
import tabletop_gm
import tabletop_gm.registry_lint as registry_lint
from tabletop_gm.core.entity import Controller, Entity, EntityType
from tabletop_gm.core.registry import Registry
from tabletop_gm.core.state import GameState
from tabletop_gm.ruleset import manifest

__all__ = ["registry_lint"]

ROOT = Path(__file__).resolve().parent.parent

# Every registry exists before the first snapshot: one first created by an
# import inside a test would escape `isolated_registries`. Importing a
# module registers nothing (ADR 0038), so importing them all is safe.
for _info in pkgutil.walk_packages(tabletop_gm.__path__, "tabletop_gm."):
    importlib.import_module(_info.name)


@pytest.fixture(autouse=True)
def isolated_registries(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Restores every registry after each test.

    Whatever a test registers, directly or by loading a ruleset's modules,
    is gone for the next test, so no test passes only because another ran
    first. The set of registered modules is restored with them, so a module
    registers again in the next test that loads it.
    """
    snapshots = [(r, r.snapshot()) for r in Registry.every()]
    monkeypatch.setattr(manifest, "_registered", set(manifest._registered))
    yield
    for registry, items in snapshots:
        registry.restore(items)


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
