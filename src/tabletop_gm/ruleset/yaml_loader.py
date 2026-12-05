"""A strict YAML loader: no duplicate keys, no YAML 1.1 booleans.

Design: PyYAML's `safe_load` silently keeps the last of two equal keys, so a
file with `name: Odo` then `name: Bob` would load as Bob. Content is loaded
with this loader instead, which fails naming the file and line (ADR 0016).

Design: PyYAML follows YAML 1.1, where `yes`, `no`, `on` and `off` are
booleans, so `name: no` would load as False. Here only `true` and `false`
are booleans; the other words load as strings (ADR 0020).
"""

import re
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


_BOOL_TAG = "tag:yaml.org,2002:bool"
# YAML 1.2's booleans, in the three spellings it allows.
_BOOL = re.compile(r"^(?:true|True|TRUE|false|False|FALSE)$")


def _without_yaml11_booleans(
    resolvers: dict[str, list[tuple[str, re.Pattern[str]]]],
) -> dict[str, list[tuple[str, re.Pattern[str]]]]:
    """Returns implicit resolvers whose boolean rule knows only true/false.

    Args:
        resolvers: PyYAML's implicit resolvers, by first character.

    Returns:
        A copy with the boolean rule narrowed. Words that no longer resolve
        to a boolean fall through to plain strings.
    """
    narrowed = {
        first: [(tag, rx) for tag, rx in rules if tag != _BOOL_TAG]
        for first, rules in resolvers.items()
    }
    for first in "tTfF":
        narrowed[first] = [(_BOOL_TAG, _BOOL), *narrowed.get(first, [])]
    return narrowed


class _StrictLoader(yaml.SafeLoader):
    path: Path = Path("<string>")
    # The PyYAML stubs leave the resolver table's element types unknown.
    yaml_implicit_resolvers = _without_yaml11_booleans(
        yaml.SafeLoader.yaml_implicit_resolvers  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
    )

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
    """Reads one YAML file strictly.

    Duplicate keys are errors, and only `true` and `false` are booleans.

    Args:
        path: The file.

    Returns:
        The parsed data. Any: its shape is checked by the caller's schema.

    Raises:
        DuplicateKeyError: If any mapping repeats a key.
        OSError: If the file can't be read.
    """
    return load_yaml_text(path.read_text(encoding="utf-8"), path)


def load_yaml_text(text: str, path: Path = Path("<string>")) -> Any:
    """Parses YAML text strictly, as `load_yaml` does.

    Args:
        text: The YAML document.
        path: The file it came from, for error messages.

    Returns:
        The parsed data. Any: its shape is checked by the caller's schema.

    Raises:
        DuplicateKeyError: If any mapping repeats a key.
    """
    loader = _StrictLoader(text)
    loader.path = path
    try:
        return loader.get_single_data()
    finally:
        loader.dispose()
