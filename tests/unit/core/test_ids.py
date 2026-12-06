import pytest
from pydantic import TypeAdapter

from tabletop_gm.core.entity import Entity, EntityType
from tabletop_gm.core.ids import EntityRef, IdFactory, slugify
from tabletop_gm.core.state import GameState


def test_minting_twice_for_the_same_name_counts_up():
    state = GameState()
    ids = IdFactory()

    first = ids.mint("npc", "Bandit", state)
    state.add(Entity(id=first, type=EntityType.CHARACTER, name="Bandit"))
    second = ids.mint("npc", "Bandit", state)

    assert (first, second) == ("npc.bandit_1", "npc.bandit_2")


def test_minting_fills_the_smallest_free_number():
    state = GameState()
    state.add(Entity(id="npc.bandit_2", type=EntityType.CHARACTER, name="b"))

    assert IdFactory().mint("npc", "bandit", state) == "npc.bandit_1"


@pytest.mark.parametrize("name", ["Old Mag", "Sir Ödo-the-Bold!", "x 9"])
def test_minted_ids_match_the_entity_ref_pattern(name):
    minted = IdFactory().mint("npc", name, GameState())

    assert TypeAdapter(EntityRef).validate_python(minted) == minted


def test_slugs_keep_letters_digits_and_underscores():
    assert slugify("  Old  Mag-2 ") == "old_mag_2"
    assert slugify("Ödo!") == "do"


@pytest.mark.parametrize(("prefix", "name"), [("NPC", "a"), ("npc", "!!!")])
def test_bad_prefixes_and_empty_slugs_are_refused(prefix, name):
    with pytest.raises(ValueError):
        IdFactory().mint(prefix, name, GameState())
