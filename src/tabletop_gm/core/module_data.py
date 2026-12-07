"""Module data: the fields and state a module declares (ADR 0038 amendment).

Design: a module owns its data as well as its behaviour. `Entity` and
`GameState` each hold one slot of it, keyed by module name, and core never
knows what is inside: the models are looked up here by module name, so a
snapshot validates back into the module's own models.
"""

from collections.abc import Mapping
from types import MappingProxyType
from typing import Any, cast

from pydantic import BaseModel

from tabletop_gm.core.registry import Registry

ENTITY_FIELDS: Registry[type[BaseModel]] = Registry("module entity fields")
"""Each module's entity-fields model, by module name."""
STATE_FIELDS: Registry[type[BaseModel]] = Registry("module state")
"""Each module's state model, by module name."""

ModuleValues = Mapping[str, BaseModel]
"""Module name to that module's data."""


class SharedModuleData(dict[str, BaseModel]):
    """The state's module-data slot: copying it shares the frozen values.

    Design: a module's data is frozen, so a deep copy of the state, as a
    transaction makes, may share it, as it shares frozen entities
    (ADR 0014). Read-only mappings inside it could not be deep-copied.
    """

    def __deepcopy__(
        self, memo: dict[int, Any] | None = None
    ) -> "SharedModuleData":
        """Returns a new slot holding the same frozen values.

        Args:
            memo: Unused; part of the deepcopy protocol.

        Returns:
            The copy.
        """
        return SharedModuleData(self)


def shared_module_data(values: Mapping[str, BaseModel]) -> SharedModuleData:
    """Wraps the state's module data so copies share its values.

    Args:
        values: Module name to the module's model.

    Returns:
        The slot.
    """
    return SharedModuleData(values)


def parse_module_data(
    models: Registry[type[BaseModel]], data: object
) -> dict[str, BaseModel]:
    """Validates a module-data slot against the registered models.

    Args:
        models: `ENTITY_FIELDS` or `STATE_FIELDS`.
        data: Module name to the module's model, or to its raw fields, as a
            snapshot holds them.

    Returns:
        Module name to the module's model.

    Raises:
        ValueError: If the slot is not a mapping, or names a module that
            declared no data of this kind; the message names it.
    """
    if not isinstance(data, Mapping):
        raise ValueError("module data must be a mapping of module names")
    parsed: dict[str, BaseModel] = {}
    # Any: raw YAML or JSON, validated by each module's model below.
    for name, value in cast(Mapping[str, Any], data).items():
        if name not in models:
            raise ValueError(
                f"no module named '{name}' declares {models.name} "
                f"(modules that do: {models.names()})"
            )
        model = models.get(name)
        parsed[name] = (
            value if isinstance(value, model) else model.model_validate(value)
        )
    return parsed


def frozen_module_data(values: Mapping[str, BaseModel]) -> ModuleValues:
    """Returns a read-only copy of an entity's module data.

    Args:
        values: Module name to the module's model.

    Returns:
        A read-only mapping.
    """
    return MappingProxyType(dict(values))


def dump_module_data(values: ModuleValues) -> dict[str, Any]:
    """Serialises module data as plain fields under each module's name.

    Args:
        values: Module name to the module's model.

    Returns:
        Module name to its fields, as JSON-ready values.
    """
    # Any: each module's own fields.
    return {
        name: value.model_dump(mode="json", exclude_defaults=True)
        for name, value in values.items()
    }


def data_of[M: BaseModel](
    values: ModuleValues, module: str, model: type[M]
) -> M:
    """Returns one module's data, or its defaults if none is stored.

    Args:
        values: An entity's or the state's module data.
        module: The module's name.
        model: The module's model.

    Returns:
        The stored data, or `model()` when there is none.

    Raises:
        TypeError: If the stored data is not of `model`.
    """
    stored = values.get(module)
    if stored is None:
        return model()
    if not isinstance(stored, model):
        raise TypeError(
            f"module '{module}' data is {type(stored).__name__}, not "
            f"{model.__name__}"
        )
    return stored
