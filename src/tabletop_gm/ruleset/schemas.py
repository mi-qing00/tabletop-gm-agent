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

from pydantic import BaseModel, TypeAdapter, create_model

from tabletop_gm.ruleset.content import (
    COMMAND_FILE,
    RULESET_FILES,
    WORLD_FILES,
    EntityFile,
    TemplateFile,
    validate_file,
)
from tabletop_gm.ruleset.manifest import Module, load_modules

SCHEMA_DIR = Path("schemas")
"""Where the schemas are written, relative to the repository root."""
CONTENT_DIR = Path("content")
"""The content folder whose rulesets get their own entity schemas."""

PROTOCOL_FOLDER = "console"
"""The subfolder of protocol schemas, which this module leaves alone."""

_INDENT = 2


def content_schemas(content: Path = CONTENT_DIR) -> dict[str, str]:
    """Renders the JSON Schema of every content file.

    Each ruleset in `content` also gets its own entity and template
    schemas, `<ruleset>/entity.json`, which accept the fields its listed
    modules declare (ADR 0038 amendment).

    Args:
        content: The content folder holding rulesets/.

    Returns:
        File name (e.g. "entity.json") to its JSON text, ending in a newline.
    """
    adapters: dict[str, TypeAdapter[Any]] = {
        **RULESET_FILES,
        "command": COMMAND_FILE,
        **WORLD_FILES,
    }
    for folder in sorted((content / "rulesets").glob("*/")):
        info = validate_file(RULESET_FILES["ruleset"], folder / "ruleset.yaml")
        modules = load_modules(info.modules)
        for name, base in (("entity", EntityFile), ("template", TemplateFile)):
            model = with_module_fields(base, modules)
            adapters[f"{folder.name}/{name}"] = TypeAdapter(model)
    return {
        f"{name}.json": json.dumps(
            adapter.json_schema(), indent=_INDENT, sort_keys=True
        )
        + "\n"
        for name, adapter in adapters.items()
    }


def with_module_fields(
    base: type[EntityFile], modules: list[Module]
) -> type[BaseModel]:
    """Returns a file model that also has its modules' flat fields.

    For the schema only: the loader routes these fields into module data.

    Args:
        base: `EntityFile` or `TemplateFile`.
        modules: The modules a ruleset lists.

    Returns:
        A subclass of `base` with each declared field.
    """
    # Any: create_model takes each field as (annotation, FieldInfo).
    fields: dict[str, Any] = {
        name: (info.annotation, info)
        for module in modules
        if module.entity_fields is not None
        for name, info in module.entity_fields.model_fields.items()
    }
    return create_model(base.__name__, __base__=base, **fields)


def write_schemas(folder: Path) -> list[Path]:
    """Writes every schema into a folder, replacing what is there.

    Args:
        folder: The output folder; created if missing.

    Returns:
        The files written, in name order.
    """
    written: list[Path] = []
    for name, text in sorted(content_schemas().items()):
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        written.append(path)
    return written


def stale_schemas(folder: Path, content: Path = CONTENT_DIR) -> list[str]:
    """Lists schema files that differ from the current models.

    Args:
        folder: The folder holding the committed schemas.
        content: The content folder whose rulesets have schemas.

    Returns:
        Names of files that are missing, changed or no longer produced, in
        name order; empty when the folder is up to date.
    """
    expected = content_schemas(content)
    # schemas/console/ holds the console protocol's schemas, which
    # observe/schemas.py writes and checks (ADR 0040).
    on_disk = {
        path.relative_to(folder).as_posix()
        for path in folder.rglob("*.json")
        if path.relative_to(folder).parts[0] != PROTOCOL_FOLDER
    }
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
