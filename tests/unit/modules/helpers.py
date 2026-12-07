"""Fake modules for testing the module machinery (ADR 0038)."""

import sys
import types

import pytest
from pydantic import BaseModel

from tabletop_gm.ruleset.manifest import MODULES_PACKAGE, Module


class FakeModules:
    """Installs fake modules under tabletop_gm.modules for one test."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.monkeypatch = monkeypatch
        self.registered: list[str] = []

    def add(
        self,
        name: str,
        *depends_on: str,
        entity_fields: type[BaseModel] | None = None,
        state: type[BaseModel] | None = None,
    ) -> Module:
        """Adds a module whose `register` notes that it ran."""
        package = types.ModuleType(f"{MODULES_PACKAGE}.{name}")
        made = Module(
            name=name,
            depends_on=depends_on,
            register=lambda: self.registered.append(name),
            entity_fields=entity_fields,
            state=state,
        )
        package.MODULE = made  # type: ignore[attr-defined]
        self.monkeypatch.setitem(sys.modules, package.__name__, package)
        return made


@pytest.fixture
def fake_modules(monkeypatch: pytest.MonkeyPatch) -> FakeModules:
    return FakeModules(monkeypatch)
