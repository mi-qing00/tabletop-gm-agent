"""T2: trade is a module; a ruleset can do without it (ADR 0038)."""

import shutil
from pathlib import Path

from tabletop_gm.core.dice import Dice
from tabletop_gm.engine import Engine
from tabletop_gm.ruleset.content import load_ruleset
from tests.conftest import ROOT
from tests.unit.engine_helpers import WORLD, placed


def basic(tmp_path: Path, modules: str) -> Path:
    """A copy of content/ whose basic ruleset lists `modules`."""
    shutil.copytree(ROOT / "content", tmp_path / "content")
    folder = tmp_path / "content" / "rulesets" / "basic"
    ruleset_file = folder / "ruleset.yaml"
    text = ruleset_file.read_text()
    assert "modules: [trade, knowledge]" in text
    ruleset_file.write_text(text.replace("[trade, knowledge]", modules))
    return folder


def test_the_basic_ruleset_loads_buy_from_the_trade_module():
    rules = load_ruleset(ROOT / "content" / "rulesets" / "basic")

    assert "trade" in rules.modules
    path = rules.commands["buy"].path
    assert path == ROOT / "content/modules/trade/commands/buy.yaml"


def test_a_ruleset_without_trade_refuses_buy_as_an_unknown_command(tmp_path):
    rules = load_ruleset(basic(tmp_path, "[]"))
    state = placed((0, 0), (100, 0))

    result = Engine(rules, WORLD).execute(
        state, "pc.hero", "buy", {"item": "item.bow"}, Dice(seed=1)
    )

    assert "buy" not in rules.commands
    assert result.refusal is not None
    assert result.refusal.reason == "unknown_command"
    assert result.state is state
