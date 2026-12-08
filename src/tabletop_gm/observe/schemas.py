"""Exports the console protocol's frames as JSON Schema (ADR 0040).

    uv run python -m tabletop_gm.observe.schemas   # rewrites schemas/console/

The console's TypeScript types are generated from these files; a test
fails when they are out of date.
"""

import json
import sys
from pathlib import Path

from pydantic import BaseModel

from tabletop_gm.observe.protocol import (
    BROWSER_FRAMES,
    SERVER_FRAMES,
    Envelope,
)

CONSOLE_SCHEMA_DIR = Path("schemas/console")
"""Where the protocol's schemas go, relative to the repository root."""

_INDENT = 2


def _schema(model: type[BaseModel]) -> str:
    # Serialization mode: what travels, so fields kept out of the payload
    # (a message's id, which goes in the envelope) are left out.
    schema = model.model_json_schema(mode="serialization")
    return json.dumps(schema, indent=_INDENT, sort_keys=True) + "\n"


def protocol_schemas() -> dict[str, str]:
    """Renders the envelope's and every frame's JSON Schema.

    Returns:
        File name (`envelope.json`, `<frame type>.json`) to its JSON text.
    """
    schemas = {"envelope.json": _schema(Envelope)}
    for frame in (*SERVER_FRAMES, *BROWSER_FRAMES):
        schemas[f"{frame.TYPE}.json"] = _schema(frame)
    return schemas


def write_protocol_schemas(folder: Path = CONSOLE_SCHEMA_DIR) -> list[Path]:
    """Writes every protocol schema, replacing the folder's files.

    Args:
        folder: The output folder; created if missing.

    Returns:
        The files written, in name order.
    """
    folder.mkdir(parents=True, exist_ok=True)
    expected = protocol_schemas()
    for old in folder.glob("*.json"):
        if old.name not in expected:
            old.unlink()
    written: list[Path] = []
    for name, text in sorted(expected.items()):
        path = folder / name
        path.write_text(text, encoding="utf-8")
        written.append(path)
    return written


def stale_protocol_schemas(folder: Path = CONSOLE_SCHEMA_DIR) -> list[str]:
    """Lists protocol schema files that differ from the frame models.

    Args:
        folder: The folder holding the committed schemas.

    Returns:
        Names of missing, changed or extra files, in name order.
    """
    expected = protocol_schemas()
    on_disk = {p.name for p in folder.glob("*.json")}
    changed = {
        name
        for name, text in expected.items()
        if not (folder / name).exists()
        or (folder / name).read_text(encoding="utf-8") != text
    }
    return sorted(changed | (on_disk - expected.keys()))


def main(argv: list[str] | None = None) -> int:
    """Writes the schemas from the command line.

    Args:
        argv: Arguments; the optional output folder.

    Returns:
        The exit code, always 0.
    """
    args = sys.argv[1:] if argv is None else argv
    folder = Path(args[0]) if args else CONSOLE_SCHEMA_DIR
    for path in write_protocol_schemas(folder):
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
