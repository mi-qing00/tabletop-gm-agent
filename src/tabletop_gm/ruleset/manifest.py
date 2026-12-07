"""Module manifests, and the loader that imports the modules a ruleset lists.

Design: a gameplay feature is one module with a manifest; a ruleset lists
the modules it uses, and only those are imported (ADR 0038). There is no
discovery and no entry points: a module is imported by the name the
ruleset gives.
"""

import importlib
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from types import ModuleType

MODULES_PACKAGE = "tabletop_gm.modules"
"""The package every module lives in, one subpackage each."""
MANIFEST = "MODULE"
"""The name a module's `__init__.py` gives its manifest."""


class ModuleError(ValueError):
    """A ruleset's module list cannot be loaded; the message names why."""


@dataclass(frozen=True)
class Module:
    """A module's manifest, in its `__init__.py` as `MODULE`.

    Attributes:
        name: The name rulesets list it by, the same as its folder.
        depends_on: Modules it uses; a ruleset must list them too.
        register: Adds its effects, procedures, requirements, triggers,
            hooks and lint rules to the shared registries. Called once per
            process, when a ruleset that lists it is first loaded.
    """

    name: str
    depends_on: tuple[str, ...] = ()
    register: Callable[[], None] = lambda: None


_registered: set[str] = set()
"""Modules whose `register` has run in this process."""


def load_modules(names: Sequence[str]) -> list[Module]:
    """Imports and registers the modules a ruleset lists.

    Args:
        names: The ruleset's `modules`, in order.

    Returns:
        Their manifests, in the same order.

    Raises:
        ModuleError: If a name is no module, or a module's dependency is not
            listed; the message names both.
    """
    manifests = [_manifest(name) for name in names]
    for manifest in manifests:
        missing = [d for d in manifest.depends_on if d not in names]
        if missing:
            raise ModuleError(
                f"module '{manifest.name}' depends on {missing}, which the "
                f"ruleset does not list (it lists {list(names)})"
            )
    for manifest in manifests:
        if manifest.name not in _registered:
            manifest.register()
            _registered.add(manifest.name)
    return manifests


def _manifest(name: str) -> Module:
    # Design: the one import of a module from outside modules/; by name,
    # so the layers below never depend on a feature (ADR 0038).
    try:
        package: ModuleType = importlib.import_module(
            f"{MODULES_PACKAGE}.{name}"
        )
    except ModuleNotFoundError:
        raise ModuleError(
            f"there is no module '{name}' in {MODULES_PACKAGE}"
        ) from None
    manifest = getattr(package, MANIFEST, None)
    if not isinstance(manifest, Module) or manifest.name != name:
        raise ModuleError(
            f"module '{name}' needs a `{MANIFEST}` manifest named '{name}'"
        )
    return manifest
