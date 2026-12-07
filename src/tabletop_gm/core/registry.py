"""One Registry class for every extension point.

Design: effects, procedures, consequences, lint rules and prompt blocks each
create one instance, and tests can create their own instead of touching the
shared ones (ADR 0018).
"""

import weakref
from collections.abc import Callable, Mapping
from typing import Any, ClassVar


class Registry[T]:
    """Named items, registered once each.

    Attributes:
        name: What the registry holds, e.g. "effect"; used in error messages.
    """

    # Any: the registries hold different item types; `every` only snapshots.
    _every: ClassVar[weakref.WeakSet["Registry[Any]"]] = weakref.WeakSet()

    def __init__(self, name: str) -> None:
        """Creates an empty registry.

        Args:
            name: What the registry holds, e.g. "effect".
        """
        self.name = name
        self._items: dict[str, T] = {}
        Registry._every.add(self)

    @classmethod
    def every(cls) -> "list[Registry[Any]]":
        """Returns every registry that exists, so tests can snapshot them all.

        Returns:
            The registries, in no particular order.
        """
        return list(cls._every)

    def snapshot(self) -> dict[str, T]:
        """Returns a copy of what is registered, for `restore`.

        Returns:
            The registered items by name.
        """
        return dict(self._items)

    def restore(self, items: Mapping[str, T]) -> None:
        """Replaces what is registered with an earlier snapshot.

        Design: registries are process-global, so tests snapshot and
        restore them to stay independent of each other (ADR 0018).

        Args:
            items: A snapshot taken with `snapshot`.
        """
        self._items = dict(items)

    def register(self, name: str) -> Callable[[T], T]:
        """Returns a decorator that registers a class or function as `name`.

        Args:
            name: The name to register under.

        Returns:
            A decorator that registers its argument and returns it unchanged.
        """

        def decorate(item: T) -> T:
            self.add(name, item)
            return item

        return decorate

    def add(self, name: str, item: T) -> None:
        """Registers an item.

        Args:
            name: The name to register under.
            item: The item.

        Raises:
            ValueError: If the name is already registered.
        """
        if name in self._items:
            raise ValueError(f"{self.name} {name!r} is registered twice")
        self._items[name] = item

    def get(self, name: str) -> T:
        """Returns the item registered as `name`.

        Args:
            name: The registered name.

        Returns:
            The item.

        Raises:
            KeyError: If nothing is registered under that name. The message
                names the registry and the missing name.
        """
        try:
            return self._items[name]
        except KeyError:
            raise KeyError(
                f"no {self.name} named {name!r} (registry {self.name!r} has "
                f"{self.names()})"
            ) from None

    def names(self) -> list[str]:
        """Returns every registered name, sorted."""
        return sorted(self._items)

    def __contains__(self, name: object) -> bool:
        """Returns whether `name` is registered."""
        return name in self._items
