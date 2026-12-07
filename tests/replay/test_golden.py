import re

import pytest

from tabletop_gm import engine
from tabletop_gm.core.space import path
from tabletop_gm.effects.base import Applied
from tabletop_gm.effects.damage import Damage
from tabletop_gm.modules.trade.effects import Pay
from tests.replay.golden import GOLDEN, SCENARIOS, first_difference, record

GOLDEN_FILES = sorted(GOLDEN.glob("*.jsonl"))


def test_every_scenario_has_a_golden_file():
    assert {p.stem for p in GOLDEN_FILES} == {
        p.stem for p in SCENARIOS.glob("*.yaml")
    }


@pytest.mark.parametrize("path", GOLDEN_FILES, ids=lambda p: p.stem)
def test_replays_reproduce_every_event(path):
    assert first_difference(path) is None


def test_recording_is_stable(tmp_path):
    [scenario] = SCENARIOS.glob("v5_adventure.yaml")

    written = record(scenario, tmp_path)

    assert written.read_text() == (GOLDEN / written.name).read_text()


def test_changing_damage_fails_naming_the_first_differing_event(monkeypatch):
    original = Damage.apply

    def harder(self, ctx, params):
        return original(
            self, ctx, params.model_copy(update={"amount": params.amount + 1})
        )

    monkeypatch.setattr(Damage, "apply", harder)

    difference = first_difference(GOLDEN / "v5_adventure.jsonl")

    # The goblin's attack is the first to deal damage. Its resolution event
    # holds only the roll, so the damage event is the first to differ.
    assert difference is not None
    first_line = difference.splitlines()[0]
    assert re.search(r"\(e\d+ effect\.damage\) differs", first_line)
    assert '"hp_after": 6' in difference or "'hp_after': 6" in difference


def test_changing_pay_fails_naming_the_first_differing_event(monkeypatch):
    original = Pay.apply

    def with_receipt(self, ctx, params) -> Applied:
        applied = original(self, ctx, params)
        data = {**applied.result.data, "receipt": True}
        return applied.model_copy(
            update={"result": applied.result.model_copy(update={"data": data})}
        )

    monkeypatch.setattr(Pay, "apply", with_receipt)

    difference = first_difference(GOLDEN / "v5_adventure.jsonl")

    assert difference is not None
    first_line = difference.splitlines()[0]
    # The purchase is the first event to differ.
    assert re.search(r"event \d+ \(e\d+ effect\.pay\) differs", first_line)


def test_changing_the_path_rules_fails_naming_the_first_differing_event(
    monkeypatch,
):
    # Without the straight-line tie-break (ADR 0029), equal paths fall back
    # to neighbour order and zig-zag.
    monkeypatch.setattr(path, "_off_line", lambda start, goals: lambda _: 0)

    difference = first_difference(GOLDEN / "v5_adventure.jsonl")

    assert difference is not None
    first_line = difference.splitlines()[0]
    assert "effect.move) differs" in first_line


def test_removing_the_price_requirement_fails_at_the_first_differing_event(
    monkeypatch,
):
    original = engine.unmet_requirement

    def without_price(command, args, state):
        kept = tuple(
            r for r in command.requires if r.refused_as != "price_unknown"
        )
        trimmed = command.model_copy(update={"requires": kept})
        return original(trimmed, args, state)

    monkeypatch.setattr(engine, "unmet_requirement", without_price)

    difference = first_difference(GOLDEN / "v5_adventure.jsonl")

    # The refused buy queued Odo's reaction; now the buy runs at once.
    assert difference is not None
    first_line = difference.splitlines()[0]
    assert re.search(r"\(e\d+ reaction\.queued\) differs", first_line)
    assert "'command': 'buy'" in difference
