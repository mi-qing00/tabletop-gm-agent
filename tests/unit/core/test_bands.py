import pytest

from tabletop_gm.core.entity import Entity, EntityType
from tabletop_gm.core.state import Band, DifferentLocations, GameState


def place(state: GameState, entity_id: str, location: str | None) -> None:
    relations = {"location": location} if location else {}
    state.add(
        Entity(
            id=entity_id,
            type=EntityType.CHARACTER,
            name=entity_id,
            relations=relations,
        )
    )


@pytest.fixture
def square() -> GameState:
    state = GameState()
    place(state, "pc.hero", "loc.square")
    place(state, "npc.odo", "loc.square")
    place(state, "npc.goblin", "loc.cave")
    place(state, "npc.ghost", None)
    return state


def test_an_unset_band_is_far(square):
    assert square.band_between("pc.hero", "npc.odo") == Band.FAR


def test_bands_are_symmetric(square):
    square.set_band("npc.odo", "pc.hero", Band.ENGAGED)

    assert square.band_between("pc.hero", "npc.odo") == Band.ENGAGED
    assert square.band_between("npc.odo", "pc.hero") == Band.ENGAGED


def test_different_locations_have_no_band(square):
    with pytest.raises(DifferentLocations, match=r"loc\.square.*loc\.cave"):
        square.band_between("pc.hero", "npc.goblin")


def test_an_entity_with_no_location_has_no_band(square):
    with pytest.raises(DifferentLocations, match="no location"):
        square.band_between("npc.ghost", "pc.hero")


def test_a_band_cannot_be_set_across_locations(square):
    with pytest.raises(DifferentLocations):
        square.set_band("pc.hero", "npc.goblin", Band.NEAR)


def test_holder_of_and_where_is():
    state = GameState()
    for data in (
        {"id": "loc.room", "type": "location", "name": "room"},
        {
            "id": "pc.hero",
            "type": "character",
            "name": "hero",
            "inventory": ["item.key"],
        },
        {"id": "item.key", "type": "item", "name": "key"},
        {
            "id": "item.coin",
            "type": "item",
            "name": "coin",
            "relations": {"location": "loc.room"},
        },
        {"id": "item.lost", "type": "item", "name": "lost"},
    ):
        state.add(Entity.model_validate(data))

    assert state.holder_of("item.key") == "pc.hero"
    assert state.holder_of("item.coin") is None
    assert state.where_is("item.key") == "pc.hero"
    assert state.where_is("item.coin") == "loc.room"
    assert state.where_is("item.lost") is None
