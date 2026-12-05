"""One Registry class for every extension point.

Design: effects, procedures, consequences, lint rules and prompt blocks each
create one instance, and tests can create their own instead of touching the
shared ones (ADR 0018).
"""

from collections.abc import Callable


class Registry[T]:
    """Named items, registered once each.

    Attributes:
        kind: What the registry holds, e.g. "effect"; used in error messages.
    """

    def __init__(self, kind: str) -> None:
        """Creates an empty registry.

        Args:
            kind: What the registry holds, e.g. "effect".
        """
        self.kind = kind
        self._items: dict[str, T] = {}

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
            raise ValueError(f"{self.kind} {name!r} is registered twice")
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
                f"no {self.kind} named {name!r} (registry {self.kind!r} has "
                f"{self.names()})"
            ) from None

    def names(self) -> list[str]:
        """Returns every registered name, sorted."""
        return sorted(self._items)

    def __contains__(self, name: object) -> bool:
        """Returns whether `name` is registered."""
        return name in self._items
