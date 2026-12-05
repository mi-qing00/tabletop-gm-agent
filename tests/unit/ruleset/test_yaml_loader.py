import pytest

from tabletop_gm.ruleset.yaml_loader import DuplicateKeyError, load_yaml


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
