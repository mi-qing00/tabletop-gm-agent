"""Small in-code rulesets and worlds for linter tests (no content files)."""

from pathlib import Path
from typing import Any

from tabletop_gm.core.entity import Entity
from tabletop_gm.ruleset.content import (
    LoadedEntity,
    Ruleset,
    TagDef,
    TemplateFile,
    World,
    WorldInfo,
    apply_layouts,
)


def ruleset(**changes: Any) -> Ruleset:
    data: dict[str, Any] = {
        "id": "basic",
        "version": "0",
        "default_speed": 30,
        "default_reach": 5,
        "join_distance": 30,
        "modes": {
            "freeform": {
                "order": "player_led",
                "budget": "none",
                "player_turn": "per_message",
            },
            "combat": {
                "order": "initiative",
                "budget": {"movement": "speed", "actions": 1},
                "player_turn": "until_spent",
            },
        },
        "proficiency": [
            {"levels": [1, 4], "bonus": 2},
            {"levels": [5, 20], "bonus": 3},
        ],
        "abilities": ["str"],
        "skills": {"athletics": {"ability": "str", "opposed_by": "str"}},
        "tags": {
            "protected": TagDef(
                description="kept safe", grants_policy={"harmful": "forbid"}
            ),
        },
        "labels": {
            "circumstance": {
                "type": "choice",
                "labels": {
                    "favourable": {"description": "helps", "modifier": -5}
                }
            },
            "attitude": {
                "type": "choice",
                "labels": {
                    "hostile": {"description": "h", "modifier": 5},
                    "friendly": {"description": "f", "modifier": -2},
                }
            },
        },
    }
    return Ruleset.model_validate({**data, **changes})


def character(entity_id: str = "pc.hero", **fields: Any) -> dict[str, Any]:
    return {
        "id": entity_id,
        "type": "character",
        "noun": "person",
        "name": entity_id,
        "controller": "player",
        "attributes": {"str": 10},
        **fields,
    }


def world(
    *entities: dict[str, Any],
    templates: tuple[dict[str, Any], ...] = (),
    **info: Any,
) -> World:
    """A world whose layouts are applied, as the loader does (ADR 0031)."""
    files = [
        (Entity.model_validate(data), Path(f"{data['id']}.yaml"))
        for data in entities
    ]
    loaded_templates = {
        data["id"]: LoadedEntity(
            entity=TemplateFile.model_validate(data),
            path=Path(f"templates/{data['id']}.yaml"),
        )
        for data in templates
    }
    world_info = WorldInfo(
        **{"id": "test", "version": "0", "ruleset": "basic", **info}
    )
    return World(
        info=world_info,
        entities=apply_layouts(files, loaded_templates),
        templates=loaded_templates,
    )
