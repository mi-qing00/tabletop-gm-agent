import pytest

from tabletop_gm.core.registry import Registry
from tabletop_gm.effects import EFFECTS


def test_a_registered_item_can_be_fetched_by_name():
    shouts: Registry[object] = Registry("shout")

    @shouts.register("hello")
    def hello() -> str:
        return "hello"

    assert shouts.get("hello") is hello
    assert "hello" in shouts
    assert shouts.names() == ["hello"]


def test_names_are_sorted():
    shouts: Registry[int] = Registry("shout")
    shouts.add("zebra", 1)
    shouts.add("ant", 2)

    assert shouts.names() == ["ant", "zebra"]


def test_registering_a_name_twice_fails():
    shouts: Registry[int] = Registry("shout")
    shouts.add("hello", 1)

    with pytest.raises(ValueError, match="shout 'hello' is registered twice"):
        shouts.add("hello", 2)


def test_an_unknown_name_names_the_registry_and_the_name():
    shouts: Registry[int] = Registry("shout")

    with pytest.raises(KeyError) as missing:
        shouts.get("whisper")

    message = str(missing.value)
    assert "'whisper'" in message and "'shout'" in message


def test_a_local_registry_does_not_touch_the_shared_ones():
    before = EFFECTS.names()
    local: Registry[int] = Registry("effect")
    local.add("damage", 1)
    local.add("heal", 2)

    assert EFFECTS.names() == before
    assert "heal" not in EFFECTS


def test_restore_puts_back_what_a_snapshot_held():
    registry: Registry[int] = Registry("number")
    registry.add("one", 1)
    before = registry.snapshot()
    registry.add("two", 2)

    registry.restore(before)

    assert registry.names() == ["one"]
    assert registry in Registry.every()
