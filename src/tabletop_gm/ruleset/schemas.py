"""Exports every content model as JSON Schema, for editors.

    uv run python -m tabletop_gm.ruleset.schemas      # rewrites schemas/

Design: the Pydantic models are the content contract; their JSON Schema lets
an editor with a YAML language server autocomplete and flag mistakes while
typing (ADR 0020). A test fails when schemas/ is out of date.
"""

import json
import sys
from pathlib import Path
from typing import Any

from pydantic import TypeAdapter

from tabletop_gm.ruleset.content import COMMAND_FILE, RULESET_FILES, WORLD_FILES

SCHEMA_DIR = Path("schemas")
"""Where the schemas are written, relative to the repository root."""

_INDENT = 2


def content_schemas() -> dict[str, str]:
    """Renders the JSON Schema of every content file.

    Returns:
        File name (e.g. "entity.json") to its JSON text, ending in a newline.
    """
    adapters: dict[str, TypeAdapter[Any]] = {
        **RULESET_FILES,
        "command": COMMAND_FILE,
        **WORLD_FILES,
    }
    return {
        f"{name}.json": json.dumps(
            adapter.json_schema(), indent=_INDENT, sort_keys=True
        )
        + "\n"
        for name, adapter in adapters.items()
    }


def write_schemas(folder: Path) -> list[Path]:
    """Writes every schema into a folder, replacing what is there.

    Args:
        folder: The output folder; created if missing.

    Returns:
        The files written, in name order.
    """
    folder.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for name, text in sorted(content_schemas().items()):
        path = folder / name
        path.write_text(text, encoding="utf-8")
        written.append(path)
    return written


def stale_schemas(folder: Path) -> list[str]:
    """Lists schema files that differ from the current models.

    Args:
        folder: The folder holding the committed schemas.

    Returns:
        Names of files that are missing, changed or no longer produced, in
        name order; empty when the folder is up to date.
    """
    expected = content_schemas()
    on_disk = {path.name for path in folder.glob("*.json")}
    stale = {
        name
        for name, text in expected.items()
        if not (folder / name).exists()
        or (folder / name).read_text(encoding="utf-8") != text
    }
    return sorted(stale | (on_disk - expected.keys()))


def main(argv: list[str] | None = None) -> int:
    """Writes the schemas from the command line.

    Args:
        argv: Arguments; the optional output folder. Defaults to schemas/.

    Returns:
        The exit code, always 0.
    """
    args = sys.argv[1:] if argv is None else argv
    for path in write_schemas(Path(args[0]) if args else SCHEMA_DIR):
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
