import re
import shutil

import pytest
from pydantic import ValidationError

from tabletop_gm.ruleset.content import load_ruleset
from tabletop_gm.ruleset.translate import (
    BLOW,
    HEALTH,
    MARGIN,
    Translator,
    UnknownLabel,
    percent_of,
)
from tests.conftest import ROOT
from tests.unit.ruleset.helpers import ruleset

BASIC = ROOT / "content/rulesets/basic"


@pytest.fixture(scope="module")
def translator() -> Translator:
    return Translator(load_ruleset(BASIC))


@pytest.mark.parametrize("max_hp", [1, 2, 3, 7, 10, 99, 100, 1000])
def test_every_hp_maps_to_one_health_label(translator, max_hp):
    labels = [
        translator.to_label(HEALTH, hp, of=max_hp) for hp in range(max_hp + 1)
    ]

    assert labels[0] == "defeated"
    assert "defeated" not in labels[1:]
    assert labels[-1] == "healthy"


def test_health_labels_follow_the_thresholds(translator):
    assert [
        translator.to_label(HEALTH, hp, of=100)
        for hp in (100, 75, 74, 50, 49, 25, 24, 1, 0)
    ] == [
        "healthy",
        "healthy",
        "hurt",
        "hurt",
        "badly_wounded",
        "badly_wounded",
        "near_death",
        "near_death",
        "defeated",
    ]


@pytest.mark.parametrize(
    ("margin", "label"),
    [
        (12, "easily"),
        (5, "easily"),
        (4, "succeeded"),
        (0, "succeeded"),
        (-1, "barely_failed"),
        (-2, "barely_failed"),
        (-3, "failed"),
        (-9, "failed"),
        (-10, "badly_failed"),
        (-30, "badly_failed"),
    ],
)
def test_margin_labels(translator, margin, label):
    assert translator.to_label(MARGIN, margin) == label


@pytest.mark.parametrize(
    ("damage", "label"),
    [(0, "grazing"), (1, "grazing"), (2, "solid"), (4, "heavy"), (20, "heavy")],
)
def test_blow_labels_against_max_hp_7(translator, damage, label):
    assert translator.to_label(BLOW, damage, of=7) == label


def test_choice_labels_become_modifiers(translator):
    assert translator.modifier("circumstance", "desperate") == 5
    assert translator.modifier("circumstance", "favourable") == -5
    assert [
        translator.modifier("attitude", a)
        for a in ("hostile", "wary", "neutral", "friendly", "charmed")
    ] == [5, 2, 0, -2, -5]


def test_no_label_shown_to_a_model_contains_digits():
    for set_name, label_set in load_ruleset(BASIC).labels.items():
        shown = " ".join(
            name + " " + label.description
            for name, label in label_set.labels.items()
        )
        assert not re.search(r"\d", shown), set_name


def test_options_are_for_choice_sets_only(translator):
    assert translator.options("attitude")
    for set_name in (HEALTH, "cover"):
        with pytest.raises(UnknownLabel, match="not choice"):
            translator.options(set_name)


def test_cover_modifiers_come_from_the_category_set(translator):
    assert translator.modifier("cover", "none") == 0
    assert translator.modifier("cover", "half") == 2
    assert translator.modifier("cover", "three_quarters") == 5
    assert translator.modifier("visibility", "out_of_sight") == 0
    with pytest.raises(UnknownLabel):
        translator.modifier("cover", "total")


@pytest.mark.parametrize(
    ("label_set", "problem"),
    [
        (
            {
                "kind": "category",
                "labels": {"a": {"description": "a", "min": 1}},
            },
            "category set has no `min` or `max`",
        ),
        (
            {
                "kind": "category",
                "measure": "value",
                "labels": {"a": {"description": "a"}},
            },
            "category set has no `measure`",
        ),
        (
            {"kind": "range", "labels": {"a": {"description": "a", "min": 0}}},
            "range set needs a `measure`",
        ),
        (
            {"kind": "choice", "labels": {"a": {"description": "a", "max": 3}}},
            "choice set has no `min` or `max`",
        ),
        ({"labels": {"a": {"description": "a"}}}, "kind"),
    ],
)
def test_each_kind_of_set_is_checked(label_set, problem):
    with pytest.raises(ValidationError, match=problem):
        ruleset(labels={"odd": label_set})


def test_options_keep_the_set_order(translator):
    assert [o.name for o in translator.options("circumstance")] == [
        "favourable",
        "standard",
        "desperate",
    ]


def test_unknown_sets_and_labels_are_errors(translator):
    with pytest.raises(UnknownLabel):
        translator.modifier("mood", "happy")
    with pytest.raises(UnknownLabel):
        translator.modifier("circumstance", "dire")
    with pytest.raises(UnknownLabel):
        translator.modifier(HEALTH, "hurt")
    with pytest.raises(UnknownLabel):
        translator.to_label("circumstance", 3)


def test_a_percent_set_needs_a_maximum(translator):
    with pytest.raises(ValueError, match="pass `of`"):
        translator.to_label(HEALTH, 3)


def test_percent_rounds_up():
    assert percent_of(1, 1000) == 1
    assert percent_of(0, 7) == 0
    assert percent_of(7, 7) == 100


def range_set(**labels):
    tier = {"kind": "range", "measure": "value", "labels": labels}
    return {"labels": {"tier": tier}}


@pytest.mark.parametrize(
    ("labels", "problem"),
    [
        (
            {
                "high": {"description": "h", "min": 5},
                "low": {"description": "l", "max": 3},
            },
            "gap",
        ),
        (
            {
                "high": {"description": "h", "min": 5},
                "low": {"description": "l", "max": 5},
            },
            "overlap",
        ),
        (
            {
                "high": {"description": "h", "min": 5},
                "low": {"description": "l", "modifier": 1},
            },
            "modifier",
        ),
        (
            {
                "high": {"description": "h", "min": 5},
                "mid": {"description": "m", "max": 4},
                "low": {"description": "l", "max": 0},
            },
            "needs a min",
        ),
    ],
)
def test_bad_range_sets_fail_naming_the_set(labels, problem):
    with pytest.raises(ValidationError, match=rf"label set 'tier'.*{problem}"):
        ruleset(**range_set(**labels))


def test_a_choice_label_without_a_modifier_fails():
    mood = {"kind": "choice", "labels": {"glad": {"description": "g"}}}

    with pytest.raises(ValidationError, match="label set 'mood'"):
        ruleset(labels={"mood": mood})


def test_a_set_with_a_gap_fails_at_load(tmp_path):
    folder = tmp_path / "basic"
    shutil.copytree(BASIC, folder)
    labels = folder / "labels.yaml"
    labels.write_text(labels.read_text().replace("max: 74", "max: 70"))

    with pytest.raises(ValidationError, match=r"label set 'health'.*gap"):
        load_ruleset(folder)
