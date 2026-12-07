import pytest

from tabletop_gm.ruleset.manifest import load_modules


@pytest.fixture(autouse=True)
def knowledge(isolated_registries: None) -> None:
    """Registers knowledge, as loading a ruleset that lists it does."""
    load_modules(["knowledge"])
