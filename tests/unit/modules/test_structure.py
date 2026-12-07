"""T1: modules, their manifests and the ruleset that lists them (ADR 0038)."""

import os
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from tabletop_gm.core.dice import Dice
from tabletop_gm.effects.hooks import AFTER_COMMAND, Hook
from tabletop_gm.engine import Engine
from tabletop_gm.ruleset.content import load_ruleset
from tabletop_gm.ruleset.lint_registry import module_rule
from tabletop_gm.ruleset.manifest import ModuleError, load_modules
from tests.conftest import ROOT
from tests.unit.engine_helpers import RULESET, WORLD, hero_does, placed

GREET = """\
name: greet
description: "wave at someone"
cost: free
params: {actor: character}
tree: {type: sequence, steps: []}
"""


def test_a_module_listed_without_its_dependency_fails_naming_both(
    fake_modules,
):
    fake_modules.add("lore")
    fake_modules.add("barter", "lore")

    with pytest.raises(ModuleError, match=r"'barter' depends on \['lore'\]"):
        load_modules(["barter"])
    assert fake_modules.registered == []


def test_a_module_and_its_dependency_both_register_once(fake_modules):
    fake_modules.add("lore")
    fake_modules.add("barter", "lore")

    load_modules(["lore", "barter"])
    load_modules(["barter", "lore"])

    assert fake_modules.registered == ["lore", "barter"]


def test_an_unknown_module_fails_naming_it():
    with pytest.raises(ModuleError, match="no module 'haggling'"):
        load_modules(["haggling"])


@pytest.fixture
def content(tmp_path: Path) -> Path:
    """A copy of the basic ruleset, and a module `greet` with one command."""
    shutil.copytree(
        ROOT / "content" / "rulesets" / "basic",
        tmp_path / "rulesets" / "basic",
    )
    commands = tmp_path / "modules" / "greet" / "commands"
    commands.mkdir(parents=True)
    (commands / "greet.yaml").write_text(GREET)
    return tmp_path


def test_a_ruleset_loads_only_the_commands_of_the_modules_it_lists(
    content, fake_modules
):
    fake_modules.add("greet")
    folder = content / "rulesets" / "basic"

    without = load_ruleset(folder)
    ruleset_file = folder / "ruleset.yaml"
    text = ruleset_file.read_text().replace("[trade]", "[trade, greet]")
    ruleset_file.write_text(text)
    with_greet = load_ruleset(folder)

    assert "greet" not in without.commands
    assert fake_modules.registered == ["greet"]
    loaded = with_greet.commands["greet"]
    assert loaded.path == content / "modules/greet/commands/greet.yaml"


def test_after_command_hooks_run_in_the_transaction_for_listed_modules(
    monkeypatch, fake_modules
):
    # Arrange: a hook of module `greet` that records an event.
    fake_modules.add("greet")
    monkeypatch.setitem(
        AFTER_COMMAND._items,
        "greet.wave",
        Hook(module="greet", run=lambda ctx: ctx.record("waved", {})),
    )
    state = placed((0, 0), (100, 0))
    listed = RULESET.model_copy(update={"modules": ["greet"]})

    # Act: once with a ruleset that lists the module, once without.
    with_greet = Engine(listed, WORLD).execute(
        state, "pc.hero", "walk", {"toward": "npc.goblin"}, Dice(seed=1)
    )
    without = hero_does(state, "walk", toward="npc.goblin")
    refused = Engine(listed, WORLD).execute(
        state, "pc.hero", "attack", {"target": "npc.goblin"}, Dice(seed=1)
    )

    # Assert: right after the command's tree, in its transaction.
    types = [e.type for e in with_greet.events]
    assert types.index("waved") == types.index("effect.move") + 1
    assert {e.command for e in with_greet.events} == {"c1"}
    assert "waved" not in [e.type for e in without.events]
    assert refused.refusal is not None and refused.events == []


def test_an_undeclared_import_between_modules_fails_import_linter(
    tmp_path: Path,
):
    # Arrange: a copy of the package with two modules, one importing the
    # other without declaring it.
    shutil.copytree(
        ROOT / "src" / "tabletop_gm",
        tmp_path / "src" / "tabletop_gm",
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    shutil.copy(ROOT / "pyproject.toml", tmp_path)
    modules = tmp_path / "src" / "tabletop_gm" / "modules"
    for name, body in (("alpha", ""), ("beta", ALPHA_IMPORT)):
        (modules / name).mkdir()
        (modules / name / "__init__.py").write_text(body)

    # Act
    ran = subprocess.run(
        [LINT_IMPORTS, "--config", "pyproject.toml", "--no-cache"],
        cwd=tmp_path,
        env={**os.environ, "PYTHONPATH": str(tmp_path / "src")},
        capture_output=True,
        text=True,
        check=False,
    )

    # Assert
    assert ran.returncode != 0
    assert "Modules import only the modules they declare BROKEN" in ran.stdout
    assert "tabletop_gm.modules.beta -> tabletop_gm.modules.alpha" in ran.stdout


ALPHA_IMPORT = "import tabletop_gm.modules.alpha as alpha\n"
LINT_IMPORTS = str(Path(sys.executable).parent / "lint-imports")


def test_import_linter_allows_exactly_the_declared_dependencies():
    config = tomllib.loads((ROOT / "pyproject.toml").read_text())
    [contract] = [
        c
        for c in config["tool"]["importlinter"]["contracts"]
        if c["type"] == "independence"
    ]
    folder = ROOT / "src" / "tabletop_gm" / "modules"
    names = sorted(p.name for p in folder.iterdir() if (p / INIT).exists())
    # Four lines per dependency: `.**` matches below a package, not the
    # package itself.
    declared = {
        f"{PACKAGE}.{module.name}{source} -> {PACKAGE}.{dependency}{target}"
        for module in load_modules(names)
        for dependency in module.depends_on
        for source in ("", ".**")
        for target in ("", ".**")
    }

    assert set(contract["ignore_imports"]) == declared


INIT = "__init__.py"
PACKAGE = "tabletop_gm.modules"


def test_a_module_lint_rule_checks_only_rulesets_that_list_the_module():
    def complain(ruleset, world):
        return ["greet.yaml: something is wrong"]

    rule = module_rule("greet", complain)

    assert rule(RULESET, WORLD) == []
    listed = RULESET.model_copy(update={"modules": ["greet"]})
    assert rule(listed, WORLD) == ["greet.yaml: something is wrong"]
