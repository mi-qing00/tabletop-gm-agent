"""Module manifests, and the loader that imports the modules a ruleset lists.

Design: a gameplay feature is one module with a manifest; a ruleset lists
the modules it uses, and only those are imported (ADR 0038). There is no
discovery and no entry points: a module is imported by the name the
ruleset gives.
"""

import importlib
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType

from pydantic import BaseModel

from tabletop_gm.core.entity import Entity
from tabletop_gm.core.module_data import ENTITY_FIELDS, STATE_FIELDS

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
        entity_fields: The fields it adds to entities, as a frozen model
            whose fields all have defaults; authors write them flat in
            entity and template files (ADR 0038 amendment).
        state: The state it keeps in the game state, as a frozen model
            whose fields all have defaults.
        load_state: Reads its starting state from a world folder, such as
            the world's standalone facts; None if it starts empty. Raises
            ContentError naming the file on a bad file.
    """

    name: str
    depends_on: tuple[str, ...] = ()
    register: Callable[[], None] = lambda: None
    entity_fields: type[BaseModel] | None = None
    state: type[BaseModel] | None = None
    load_state: Callable[[Path], BaseModel] | None = None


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
    declared_keys(manifests)
    for manifest in manifests:
        if manifest.name not in _registered:
            _register(manifest)
            _registered.add(manifest.name)
    return manifests


def declared_keys(manifests: Sequence[Module]) -> dict[str, str]:
    """Returns which module declared each entity field, for the loader.

    Args:
        manifests: The modules a ruleset lists.

    Returns:
        Field name to the module that declared it.

    Raises:
        ModuleError: If two modules declare one field, naming both, or a
            module declares a field `Entity` already has.
    """
    owners: dict[str, str] = {}
    for manifest in manifests:
        if manifest.entity_fields is None:
            continue
        for key in manifest.entity_fields.model_fields:
            if key in Entity.model_fields:
                raise ModuleError(
                    f"module '{manifest.name}' declares entity field "
                    f"'{key}', which every entity already has"
                )
            if key in owners:
                raise ModuleError(
                    f"modules '{owners[key]}' and '{manifest.name}' both "
                    f"declare entity field '{key}'"
                )
            owners[key] = manifest.name
    return owners


def _register(manifest: Module) -> None:
    for model, registry in (
        (manifest.entity_fields, ENTITY_FIELDS),
        (manifest.state, STATE_FIELDS),
    ):
        if model is None:
            continue
        # Design: module data sits on frozen entities and is copied, never
        # changed in place (ADR 0014).
        if not model.model_config.get("frozen"):
            raise ModuleError(
                f"module '{manifest.name}': {model.__name__} must be frozen"
            )
        registry.add(manifest.name, model)
    manifest.register()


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
