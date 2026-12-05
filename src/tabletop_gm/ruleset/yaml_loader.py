"""A YAML loader that rejects duplicate keys.

Design: PyYAML's `safe_load` silently keeps the last of two equal keys, so a
file with `name: Odo` then `name: Bob` would load as Bob. Content is loaded
with this loader instead, which fails naming the file and line (ADR 0016).
"""

from collections.abc import Hashable
from pathlib import Path
from typing import Any

import yaml
from yaml.nodes import MappingNode


class DuplicateKeyError(ValueError):
    """A YAML mapping repeats a key.

    Attributes:
        path: The file.
        line: The 1-based line of the repeated key.
        key: The repeated key.
    """

    def __init__(self, path: Path, line: int, key: object) -> None:
        """Creates the error.

        Args:
            path: The file.
            line: The 1-based line of the repeated key.
            key: The repeated key.
        """
        super().__init__(f"{path}:{line}: key {key!r} appears twice")
        self.path = path
        self.line = line
        self.key = key


class _StrictLoader(yaml.SafeLoader):
    path: Path = Path("<string>")

    def construct_mapping(
        self, node: MappingNode, deep: bool = False
    ) -> dict[Hashable, Any]:
        seen: set[object] = set()
        for key_node, _ in node.value:
            # The PyYAML stubs leave construct_object's node type unknown.
            key = self.construct_object(  # pyright: ignore[reportUnknownMemberType]
                key_node, deep=deep
            )
            if key in seen:
                line = key_node.start_mark.line + 1
                raise DuplicateKeyError(self.path, line, key)
            seen.add(key)
        return super().construct_mapping(node, deep=deep)


def load_yaml(path: Path) -> Any:
    """Reads one YAML file, rejecting duplicate keys.

    Args:
        path: The file.

    Returns:
        The parsed data. Any: its shape is checked by the caller's schema.

    Raises:
        DuplicateKeyError: If any mapping repeats a key.
        OSError: If the file can't be read.
    """
    loader = _StrictLoader(path.read_text(encoding="utf-8"))
    loader.path = path
    try:
        return loader.get_single_data()
    finally:
        loader.dispose()
