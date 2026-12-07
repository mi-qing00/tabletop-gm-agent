import pytest

from tabletop_gm.ruleset.manifest import load_modules


@pytest.fixture(autouse=True)
def trade(isolated_registries: None) -> None:
    """Registers trade's effects, as loading a ruleset that lists it does.

    Inside each test, after the registries are snapshotted, so the effects
    are gone again afterwards (ADR 0038).
    """
    load_modules(["knowledge", "trade"])
