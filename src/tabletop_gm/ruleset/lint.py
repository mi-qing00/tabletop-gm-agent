"""The content linter: every name in the YAML must refer to something real.

    gm-lint content/        (also runs at game start and in CI)

Prints one line per problem with the file it is in, and exits 1 if there are
any.
"""

import sys
from pathlib import Path

from pydantic import ValidationError

from tabletop_gm.core.entity import Controller, Kind
from tabletop_gm.ruleset.content import Ruleset, World, load_ruleset, load_world


def problems_in(ruleset: Ruleset, world: World) -> list[str]:
    """Finds every problem in a loaded world.

    Args:
        ruleset: The ruleset the world uses.
        world: The loaded world.

    Returns:
        One line per problem, naming the file.
    """
    found: list[str] = []
    ids: dict[str, Path] = {}
    for loaded in world.entities:
        entity, path = loaded.entity, loaded.path
        if entity.id in ids:
            found.append(
                f"{path}: id '{entity.id}' is already used in {ids[entity.id]}"
            )
        ids[entity.id] = path
    for loaded in world.entities:
        entity, path = loaded.entity, loaded.path
        for relation, target in entity.relations.items():
            if target not in ids:
                found.append(
                    f"{path}: relation '{relation}' points to unknown "
                    f"entity '{target}'"
                )
        for tag in entity.tags:
            if tag.name not in ruleset.tags:
                found.append(
                    f"{path}: tag '{tag.name}' is not defined in the "
                    "ruleset's tags.yaml"
                )
        if entity.kind == Kind.CHARACTER:
            if entity.controller is None:
                found.append(
                    f"{path}: character '{entity.id}' needs a controller "
                    "(player or gm)"
                )
            missing = [
                a for a in ruleset.abilities if a not in entity.attributes
            ]
            if missing:
                found.append(
                    f"{path}: character '{entity.id}' is missing abilities "
                    f"{missing}"
                )
        elif entity.controller is not None:
            found.append(f"{path}: only characters have a controller")
    if world.info.ruleset != ruleset.id:
        found.append(
            f"world.yaml: uses ruleset '{world.info.ruleset}', but "
            f"'{ruleset.id}' was loaded"
        )
    if not any(
        e.entity.controller == Controller.PLAYER for e in world.entities
    ):
        found.append("world: no entity is controlled by the player")
    return found


def lint(content: Path) -> list[str]:
    """Lints every world in a content folder.

    Args:
        content: The content folder, holding rulesets/ and worlds/.

    Returns:
        One line per problem; empty if the content is clean.
    """
    try:
        world_dirs = sorted(
            p for p in (content / "worlds").iterdir() if p.is_dir()
        )
        found: list[str] = []
        for world_dir in world_dirs:
            world = load_world(world_dir)
            ruleset = load_ruleset(content / "rulesets" / world.info.ruleset)
            found += problems_in(ruleset, world)
        return found
    except ValidationError as error:
        return [f"schema: {error}"]
    except (OSError, ValueError) as error:
        return [f"load: {error}"]


def main(argv: list[str] | None = None) -> int:
    """Runs the linter from the command line.

    Args:
        argv: Arguments; defaults to sys.argv[1:].

    Returns:
        The exit code: 1 if there are problems, else 0.
    """
    args = sys.argv[1:] if argv is None else argv
    found = lint(Path(args[0] if args else "content"))
    for line in found:
        print(line)
    print(f"{len(found)} problem(s)" if found else "content OK")
    return 1 if found else 0


if __name__ == "__main__":
    raise SystemExit(main())
