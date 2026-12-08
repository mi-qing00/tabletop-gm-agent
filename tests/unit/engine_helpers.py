"""An engine on a small world built in code, shared by engine tests."""

from pathlib import Path
from typing import Any

from tabletop_gm.core.dice import Dice
from tabletop_gm.core.entity import LOCATION, WIELDING
from tabletop_gm.core.state import GameState
from tabletop_gm.core.turns import TurnOrder, Used
from tabletop_gm.engine import CommandResult, Engine
from tabletop_gm.ruleset.commands import CommandFile
from tabletop_gm.ruleset.content import LoadedCommand, TagDef, initial_state
from tests.unit.procedures.helpers import RULES
from tests.unit.ruleset.helpers import world

NOTHING = {"type": "sequence", "steps": []}
COMMANDS = {
    "walk": {
        "cost": "move",
        "params": {"actor": "character", "toward": "entity"},
        "tree": {
            "type": "effect",
            "effect": "move",
            "params": {
                "mover": {"param": "actor"},
                "toward": {"param": "toward"},
            },
        },
    },
    "attack": {
        "cost": "action",
        "params": {"actor": "character", "target": "character"},
        "tree": {
            "type": "resolve",
            "procedure": "attack",
            "params": {
                "actor": {"param": "actor"},
                "target": {"param": "target"},
            },
            "on_success": NOTHING,
            "on_failure": NOTHING,
        },
    },
    "retreat": {
        "cost": "move",
        "params": {"actor": "character", "away_from": "entity"},
        "tree": {
            "type": "effect",
            "effect": "move",
            "params": {
                "mover": {"param": "actor"},
                "away_from": {"param": "away_from"},
            },
        },
    },
    "dash": {
        "cost": "action",
        "grants_move": True,
        "params": {"actor": "character"},
        "tree": NOTHING,
    },
    "end_turn": {
        "cost": "free",
        "ends_turn": True,
        "params": {"actor": "character"},
        "tree": NOTHING,
    },
    "talk": {
        "cost": "free",
        "params": {"actor": "character", "target": "character"},
        "tree": NOTHING,
    },
    "refuse": {
        "cost": "free",
        "params": {"actor": "character", "target": "character"},
        "tree": NOTHING,
    },
    "buy": {
        "cost": "action",
        "params": {"actor": "character", "item": "item"},
        "tree": NOTHING,
    },
}
TAGS = {
    "defeated": TagDef(description="down", grants_policy={"harmful": "forbid"}),
    "protected": TagDef(
        description="kept safe", grants_policy={"harmful": "forbid"}
    ),
}
RULESET = RULES.model_copy(
    update={
        "tags": TAGS,
        "commands": {
            name: LoadedCommand(
                command=CommandFile.model_validate(
                    {"name": name, "description": name, **data}
                ),
                path=Path(f"{name}.yaml"),
            )
            for name, data in COMMANDS.items()
        }
    }
)
HERE = {LOCATION: "loc.cave"}
GOBLIN_MENU = ["walk", "attack", "retreat", "dash", "end_turn"]
"""What the test goblins may do; every GM character needs a menu."""


def fighter(entity_id: str, controller: str, **fields) -> dict:
    return {
        "id": entity_id,
        "type": "character",
        "name": entity_id,
        "controller": controller,
        "attributes": {
            "str": 12,
            "dex": 14,
            "hp": 10,
            "max_hp": 10,
            "ac": 12,
            "level": 1,
            **fields.pop("attributes", {}),
        },
        **fields,
    }


ENTITIES = (
    {"id": "loc.cave", "type": "location", "noun": "place", "name": "cave"},
    fighter(
        "pc.hero",
        "player",
        inventory=["item.sword"],
        relations={**HERE, WIELDING: "item.sword"},
    ),
    fighter(
        "npc.goblin",
        "aggressive",
        menu=GOBLIN_MENU,
        attributes={"attitude": "hostile", "hp": 7, "max_hp": 7, "ac": 13},
        inventory=["item.knife"],
        relations={**HERE, WIELDING: "item.knife"},
    ),
    {
        "id": "item.sword",
        "type": "item",
        "name": "sword",
        "attributes": {"damage": "1d8", "finesse": False},
    },
    {
        "id": "item.knife",
        "type": "item",
        "name": "knife",
        "attributes": {"damage": "1d4", "finesse": True},
    },
    {
        "id": "item.bow",
        "type": "item",
        "name": "bow",
        "attributes": {"damage": "1d6", "finesse": False, "range": 80},
    },
)
WORLD = world(*ENTITIES)
ENGINE = Engine(RULESET, WORLD)
SPEED = 30  # the ruleset's default speed
CAVE_SIZE = (120, 40)


def goblin(entity_id: str = "npc.goblin", **fields: Any) -> dict:
    """Another hostile goblin in the cave, with the aggressive behaviour."""
    return fighter(
        entity_id,
        "aggressive",
        menu=fields.pop("menu", GOBLIN_MENU),
        attributes={"attitude": "hostile", "hp": 7, "max_hp": 7, "ac": 13},
        relations=HERE,
        **fields,
    )


def pillar(at=(40, 0), size=(10, 20)) -> dict:
    """A feature that stops movement and sight."""
    return {
        "id": "feat.pillar",
        "type": "feature",
        "name": "pillar",
        "position": list(at),
        "size": list(size),
        "blocks": {"movement": True, "sight": True},
        "relations": HERE,
    }


def arena(
    *extra: dict, size=CAVE_SIZE, **positions: tuple[int, int]
) -> tuple[Engine, GameState]:
    """An engine and a state with entities placed in a sized cave.

    Args:
        extra: Entities added to the world.
        size: The cave's size in feet.
        positions: Squares by entity id, with `_` for `.`, e.g.
            `pc_hero=(0, 0)`.
    """
    built = world(*ENTITIES, *extra)
    state = initial_state(built)
    cave = state.get("loc.cave")
    state.replace(cave.model_copy(update={"size": size}))
    for key, at in positions.items():
        entity = state.get(key.replace("_", ".", 1))
        state.replace(entity.model_copy(update={"position": at}))
    return Engine(RULESET, built), state


def placed(hero_at, goblin_at, size=CAVE_SIZE) -> GameState:
    """The hero and goblin on a grid in a cave of the given size."""
    _, state = arena(size=size, pc_hero=hero_at, npc_goblin=goblin_at)
    return state


def combat_turn(state: GameState, *order: str) -> GameState:
    """Puts the state in combat, at the first one's fresh turn."""
    who = order or ("pc.hero", "npc.goblin")
    state.turn_order = TurnOrder(
        mode="combat",
        order=who,
        current=who[0],
        used=Used(feet_allowed=SPEED),
    )
    return state


def hero_turn(state: GameState) -> GameState:
    """Makes it the hero's combat turn, with nothing spent."""
    return combat_turn(state)


def hero_does(
    state: GameState,
    command: str,
    dice: Dice | None = None,
    engine: Engine = ENGINE,
    **args: str,
) -> CommandResult:
    """Runs one of the hero's commands."""
    return engine.execute(
        state, "pc.hero", command, args, dice or Dice(seed=1)
    )
