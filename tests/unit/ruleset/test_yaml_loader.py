import pytest

from tabletop_gm.ruleset.yaml_loader import (
    DuplicateKeyError,
    load_yaml,
    load_yaml_text,
)


def test_a_repeated_key_names_the_file_line_and_key(tmp_path):
    path = tmp_path / "odo.yaml"
    path.write_text("id: npc.odo\nname: Odo\nname: Bob\n")

    with pytest.raises(DuplicateKeyError) as duplicate:
        load_yaml(path)

    message = str(duplicate.value)
    assert "odo.yaml" in message and ":3:" in message and "'name'" in message
    assert duplicate.value.line == 3


def test_a_repeated_key_in_a_nested_mapping_is_found(tmp_path):
    path = tmp_path / "odo.yaml"
    path.write_text("attributes:\n  hp: 8\n  hp: 9\n")

    with pytest.raises(DuplicateKeyError, match="'hp'"):
        load_yaml(path)


def test_ordinary_yaml_loads(tmp_path):
    path = tmp_path / "tags.yaml"
    path.write_text("a: {b: [1, 2]}\nc: x\n")

    assert load_yaml(path) == {"a": {"b": [1, 2]}, "c": "x"}


@pytest.mark.parametrize(
    "word", ["yes", "no", "on", "off", "Yes", "NO", "On", "OFF", "y", "n"]
)
def test_yaml_11_booleans_load_as_strings(word):
    assert load_yaml_text(f"name: {word}") == {"name": word}


@pytest.mark.parametrize(
    ("word", "value"),
    [("true", True), ("false", False), ("True", True), ("FALSE", False)],
)
def test_only_true_and_false_are_booleans(word, value):
    assert load_yaml_text(f"open: {word}") == {"open": value}


def test_a_yaml_11_boolean_key_is_a_string():
    assert load_yaml_text("on: 1\noff: 2") == {"on": 1, "off": 2}


def test_name_no_and_open_true_load_from_a_file(tmp_path):
    path = tmp_path / "gate.yaml"
    path.write_text("name: no\nopen: true\n")

    assert load_yaml(path) == {"name": "no", "open": True}
