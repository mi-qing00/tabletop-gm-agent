import pytest
from pydantic import ValidationError

from tabletop_gm.core.entity import Entity, EntityType, Tag
from tabletop_gm.core.state import GameState, UnknownEntity


def goblin() -> Entity:
    return Entity(
        id="npc.goblin",
        type=EntityType.CHARACTER,
        name="goblin",
        attributes={"hp": 7},
        tags=[Tag(name="enraged")],
        notes=["smells of smoke"],
        relations={"location": "loc.cave"},
    )


def test_assigning_a_field_raises():
    entity = goblin()

    with pytest.raises(ValidationError):
        entity.name = "hobgoblin"  # type: ignore[misc]


@pytest.mark.parametrize("field", ["attributes", "relations", "policies"])
def test_mappings_cannot_be_mutated(field):
    entity = goblin()

    with pytest.raises(TypeError):
        getattr(entity, field)["hp"] = 1


def test_tags_and_notes_are_tuples():
    entity = goblin()

    assert isinstance(entity.tags, tuple)
    assert isinstance(entity.notes, tuple)


def test_the_input_dict_cannot_change_the_entity():
    attributes = {"hp": 7}
    entity = Entity(
        id="npc.a", type=EntityType.CHARACTER, name="a", attributes=attributes
    )

    attributes["hp"] = 0

    assert entity.number("hp") == 7


def test_with_attributes_returns_a_changed_copy():
    entity = goblin()

    hurt = entity.with_attributes(hp=2)

    assert hurt.number("hp") == 2
    assert entity.number("hp") == 7
    with pytest.raises(TypeError):
        hurt.attributes["hp"] = 0  # type: ignore[index]


def test_with_tags_replaces_the_tags():
    entity = goblin()

    calm = entity.with_tags(Tag(name="charmed"))

    assert [t.name for t in calm.tags] == ["charmed"]
    assert entity.has_tag("enraged")


def test_an_entity_round_trips_through_json():
    entity = goblin()

    assert Entity.model_validate_json(entity.model_dump_json()) == entity


def test_replace_swaps_in_an_existing_entity():
    state = GameState()
    state.add(goblin())

    state.replace(goblin().with_attributes(hp=1))

    assert state.get("npc.goblin").number("hp") == 1


def test_replace_refuses_an_unknown_id():
    state = GameState()

    with pytest.raises(UnknownEntity):
        state.replace(goblin())
