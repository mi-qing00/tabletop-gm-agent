"""Templates copied by layouts (ADR 0031)."""

import pytest
from pydantic import ValidationError

from tabletop_gm.core.entity import LOCATION, Entity
from tabletop_gm.core.space.geometry import footprint
from tabletop_gm.ruleset.layouts import LayoutError, Placed, place_layouts

KNIFE = Entity.model_validate(
    {"id": "tpl.knife", "type": "item", "name": "knife"}
)
GOBLIN = Entity.model_validate(
    {
        "id": "tpl.goblin",
        "type": "character",
        "name": "goblin",
        "controller": "gm",
        "inventory": ["tpl.knife"],
        "relations": {"wielding": "tpl.knife"},
    }
)
TABLE = Entity.model_validate(
    {
        "id": "tpl.table",
        "type": "feature",
        "name": "table",
        "size": [10, 5],
        "blocks": {"movement": True},
    }
)
TEMPLATES = {t.id: t for t in (KNIFE, GOBLIN, TABLE)}


def hall(*layout: dict) -> Entity:
    return Entity.model_validate(
        {
            "id": "loc.hall",
            "type": "location",
            "noun": "place",
            "name": "hall",
            "size": [40, 40],
            "layout": list(layout),
        }
    )


def by_id(placed: list[Placed]) -> dict[str, Placed]:
    return {p.entity.id: p for p in placed}


def test_two_goblins_get_numbered_ids_and_their_own_knives():
    room = hall(
        {"template": "tpl.goblin", "at": [5, 5]},
        {"template": "tpl.goblin", "at": [10, 5]},
    )

    placed = by_id(place_layouts([room], TEMPLATES))

    first, second = placed["npc.goblin_1"], placed["npc.goblin_2"]
    assert first.entity.inventory == ("item.knife_1",)
    assert second.entity.inventory == ("item.knife_2",)
    assert first.entity.relations["wielding"] == "item.knife_1"
    assert second.entity.relations["wielding"] == "item.knife_2"
    assert first.copy_of == "tpl.goblin" and first.placed_by == "loc.hall"
    assert placed["item.knife_2"].copy_of == "tpl.knife"
    assert first.entity.position == (5, 5)
    assert first.entity.relations[LOCATION] == "loc.hall"


def test_the_same_content_always_gives_the_same_ids():
    room = hall(
        {"template": "tpl.goblin", "at": [5, 5]},
        {"template": "tpl.table", "at": [20, 20]},
    )

    first = [p.entity.id for p in place_layouts([room], TEMPLATES)]
    again = [p.entity.id for p in place_layouts([room], TEMPLATES)]

    assert first == again == [
        "loc.hall",
        "npc.goblin_1",
        "item.knife_1",
        "feat.table_1",
    ]


def test_a_placement_id_names_the_copy():
    room = hall({"template": "tpl.goblin", "at": [5, 5], "id": "npc.boss"})

    placed = by_id(place_layouts([room], TEMPLATES))

    assert "npc.boss" in placed and "npc.goblin_1" not in placed


def test_a_table_facing_east_occupies_the_turned_footprint():
    room = hall(
        {"template": "tpl.table", "at": [20, 10]},
        {"template": "tpl.table", "at": [5, 10], "facing": "east"},
    )

    placed = by_id(place_layouts([room], TEMPLATES))

    north, east = placed["feat.table_1"].entity, placed["feat.table_2"].entity
    assert north.footprint == (20, 10, 10, 5)
    assert east.footprint == (5, 10, 5, 10)
    assert footprint((5, 10), (10, 5), "west") == (5, 10, 5, 10)


def test_a_placement_size_resizes_a_feature():
    room = hall({"template": "tpl.table", "at": [0, 0], "size": [20, 5]})

    [_, table] = place_layouts([room], TEMPLATES)

    assert table.entity.footprint == (0, 0, 20, 5)


def test_overrides_replace_fields_and_merge_attributes():
    goblin_with_hp = GOBLIN.with_attributes(hp=7, str=8)
    room = hall(
        {
            "template": "tpl.goblin",
            "at": [5, 5],
            "overrides": {
                "name": "the goblin boss",
                "notes": ["limps"],
                "attributes": {"hp": 12},
            },
        }
    )

    goblin = by_id(
        place_layouts([room], {**TEMPLATES, "tpl.goblin": goblin_with_hp})
    )["npc.goblin_1"].entity

    assert goblin.name == "the goblin boss"
    assert goblin.notes == ("limps",)
    assert dict(goblin.attributes) == {"hp": 12, "str": 8}
    assert goblin.relations["wielding"] == "item.knife_1"
    assert GOBLIN.name == "goblin"  # the template is unchanged


def test_a_flat_override_fails_validation():
    with pytest.raises(ValidationError, match=r"overrides\.hp"):
        hall({"template": "tpl.goblin", "at": [5, 5], "overrides": {"hp": 12}})


def test_an_override_that_makes_an_invalid_entity_raises():
    room = hall(
        {"template": "tpl.goblin", "at": [5, 5], "overrides": {"cover": "half"}}
    )

    with pytest.raises(LayoutError, match="only features have `cover`") as info:
        place_layouts([room], TEMPLATES)
    assert (info.value.location, info.value.index) == ("loc.hall", 0)


def test_a_unique_entity_is_placed_where_the_layout_says():
    odo = Entity.model_validate(
        {"id": "npc.odo", "type": "character", "name": "Odo"}
    )
    room = hall({"entity": "npc.odo", "at": [15, 5], "facing": "south"})

    [_, placed] = place_layouts([room, odo], TEMPLATES)

    assert placed.entity.position == (15, 5)
    assert placed.entity.facing == "south"
    assert placed.placed_by == "loc.hall" and placed.copy_of is None
