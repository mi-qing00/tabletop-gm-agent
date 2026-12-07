"""T3a: module data, declared by modules and written flat (ADR 0038)."""

import shutil
from pathlib import Path

import pytest
from pydantic import BaseModel, ConfigDict

from tabletop_gm.core.entity import Entity, EntityType
from tabletop_gm.core.state import GameState
from tabletop_gm.ruleset.content import ContentError, load_world
from tabletop_gm.ruleset.manifest import ModuleError, load_modules
from tests.conftest import ROOT


class Mood(BaseModel):
    """A test module's entity fields."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    mood: str = "calm"


class Weather(BaseModel):
    """A test module's state."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    sky: str = "clear"


@pytest.fixture
def content(tmp_path: Path) -> Path:
    """A copy of the content folder, with Odo in an angry mood."""
    shutil.copytree(ROOT / "content", tmp_path / "content")
    odo = tmp_path / "content/worlds/thornfield/entities/odo.yaml"
    odo.write_text(odo.read_text() + "mood: angry\n")
    return tmp_path / "content"


def list_modules(content: Path, modules: str) -> None:
    ruleset = content / "rulesets/basic/ruleset.yaml"
    ruleset.write_text(
        ruleset.read_text().replace(
            "modules: [trade, knowledge]", f"modules: {modules}"
        )
    )


def odo(content: Path) -> Entity:
    world = load_world(content / "worlds/thornfield")
    [loaded] = [e for e in world.entities if e.entity.id == "npc.odo"]
    return loaded.entity


def test_a_declared_field_loads_into_its_modules_slot(content, fake_modules):
    fake_modules.add("moods", entity_fields=Mood)
    list_modules(content, "[trade, knowledge, moods]")

    assert odo(content).data_of("moods", Mood) == Mood(mood="angry")


def test_a_field_no_listed_module_declares_fails_naming_the_file(
    content, fake_modules
):
    fake_modules.add("moods", entity_fields=Mood)

    with pytest.raises(ContentError, match=r"(?s)odo\.yaml.*mood.*Extra"):
        odo(content)


def test_a_file_cannot_write_the_slot_itself(content, fake_modules):
    fake_modules.add("moods", entity_fields=Mood)
    list_modules(content, "[trade, knowledge, moods]")
    path = content / "worlds/thornfield/entities/odo.yaml"
    path.write_text(
        path.read_text().replace("mood: angry", "module_data: {}")
    )

    with pytest.raises(ContentError, match=r"odo\.yaml.*flat"):
        odo(content)


def test_two_modules_declaring_one_field_fail_naming_both(fake_modules):
    fake_modules.add("moods", entity_fields=Mood)
    fake_modules.add("tempers", entity_fields=Mood)

    with pytest.raises(ModuleError, match="'moods' and 'tempers'"):
        load_modules(["moods", "tempers"])


def test_a_module_cannot_declare_a_core_field(fake_modules):
    class Named(BaseModel):
        model_config = ConfigDict(frozen=True)
        noun: str = ""

    fake_modules.add("nouns", entity_fields=Named)

    with pytest.raises(ModuleError, match="'noun'"):
        load_modules(["nouns"])


def test_module_data_must_be_frozen(fake_modules):
    class Loose(BaseModel):
        mood: str = "calm"

    fake_modules.add("loose", entity_fields=Loose)

    with pytest.raises(ModuleError, match="Loose must be frozen"):
        load_modules(["loose"])


def entity() -> Entity:
    return Entity(id="npc.odo", type=EntityType.CHARACTER, name="Odo")


def test_changing_module_data_returns_a_new_entity(fake_modules):
    fake_modules.add("moods", entity_fields=Mood)
    load_modules(["moods"])
    before = entity()

    after = before.with_module_data("moods", Mood(mood="angry"))

    assert after.data_of("moods", Mood).mood == "angry"
    assert before.data_of("moods", Mood).mood == "calm"
    assert "moods" not in before.module_data


def test_module_data_round_trips_through_a_snapshot(fake_modules):
    fake_modules.add("moods", entity_fields=Mood, state=Weather)
    load_modules(["moods"])
    state = GameState()
    state.add(entity().with_module_data("moods", Mood(mood="angry")))
    state.replace_module_data("moods", Weather(sky="grey"))

    dumped = state.model_dump(mode="json")
    again = GameState.model_validate(dumped)

    assert dumped["entities"]["npc.odo"]["module_data"] == {
        "moods": {"mood": "angry"}
    }
    assert again.get("npc.odo").data_of("moods", Mood).mood == "angry"
    assert again.data_of("moods", Weather).sky == "grey"


def test_data_of_an_unregistered_module_fails_to_load():
    with pytest.raises(ValueError, match="no module named 'moods'"):
        Entity.model_validate(
            {
                "id": "npc.odo",
                "type": "character",
                "name": "Odo",
                "module_data": {"moods": {"mood": "angry"}},
            }
        )
