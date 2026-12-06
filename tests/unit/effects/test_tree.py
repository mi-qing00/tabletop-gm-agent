import pytest

from tabletop_gm.effects.tree import BadTree, Leaf, Sequence, parse_tree


def test_a_nested_tree_parses_into_typed_nodes():
    tree = parse_tree(
        {
            "type": "sequence",
            "steps": [
                {"type": "effect", "effect": "damage", "params": {"amount": 1}},
                {"type": "sequence", "steps": []},
            ],
        }
    )

    assert isinstance(tree, Sequence)
    assert isinstance(tree.steps[0], Leaf)
    assert isinstance(tree.steps[1], Sequence)


def test_an_unknown_kind_names_the_bad_node():
    data = {
        "type": "sequence",
        "steps": [
            {"type": "effect", "effect": "damage"},
            {"type": "sequnce", "steps": []},
        ],
    }

    with pytest.raises(BadTree) as bad:
        parse_tree(data)

    assert "steps.1" in str(bad.value)
    assert "sequnce" in str(bad.value)


def test_a_node_without_a_kind_is_rejected():
    with pytest.raises(BadTree, match="root"):
        parse_tree({"effect": "damage"})


def test_an_unexpected_field_is_rejected():
    with pytest.raises(BadTree, match="target"):
        parse_tree({"type": "effect", "effect": "damage", "target": "npc.a"})
