"""No name retired by ADR 0030 comes back.

The attitude `hostile` stays; only the category was renamed, so the
patterns below match the category's uses, not the word. Likewise events
keep their `kind`, and `cost: action` is the 5e action.
"""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCANNED = ("src", "tests", "content", "schemas", "README.md", "CLAUDE.md")
SUFFIXES = {".py", ".yaml", ".yml", ".json", ".jsonl", ".md", ".toml"}
# Generated from observe/protocol.py, whose field names are fixed by
# docs/console/protocol.md (ADR 0040): its `turn` is a turn view and its
# `kind` an input's kind, not the retired state field and entity kind.
UNSCANNED = (Path("schemas/console"),)

RETIRED = {
    "GameState.turn": r"\bstate\.turn\b|\"turn\":",
    "until_turn": r"\buntil_turn\b",
    "package turn": r"\btabletop_gm[./]turn\b",
    "Outcome": r"\b(Turn)?Outcome\b",
    "field outcome": r"\boutcomes?\b",
    "outcomes_in": r"\boutcomes_(in|from)\b",
    "category hostile": (
        r"categories: \[hostile\]|\{hostile: forbid\}|"
        r"\"hostile\" in (EFFECTS|PROCEDURES|handler)|"
        r"frozenset\(\{\"hostile\"\}\)|policy_for\([^)]*\"hostile\"|"
        r"\b(was_hostile|hostile_targets|check_hostile_params)\b|"
        r"effects\.base import HOSTILE"
    ),
    "Condition": r"\b(Not)?Condition(Result)?\b|core[./]conditions\b",
    "condition helpers": r"\b(condition_problems|exit_conditions)\b",
    "Context": r"(?<![A-Za-z])Context\b",
    # Second pass.
    "field kind": (
        r"^\s*-?\s*\{?kind: (character|item|feature|location|choice|"
        r"range|category|effect|sequence|resolve)\b|\{kind: |"
        r"\"kind\": \"(character|item|feature|location|choice|range|"
        r"category|effect|sequence|resolve)\"|\bKind\b|\bLabelKind\b|"
        r"\b(entity|item|label_set|node|receiver)\.kind\b|kind=EntityType"
    ),
    "action files": (
        r"\b(ActionFile|LoadedAction|ACTION_FILE|ACTIONS_FOLDER)\b|"
        r"\b(ruleset|effects)[./]actions\b|unknown_action|"
        r"Choice\(action=|\"action\": \"|\baction: (str|walk|buy|go|attack)"
    ),
    "Engine.act": r"\.act\(|\bEngine\.act\b|def act\(",
    "ActionResult": r"\bActionResult\b",
    "TurnTransaction": r"\bTurn(Transaction|Context)\b|turn context",
    "step": r"\bstate\.step\b|\"step\":|\bstep=\d|\bs\d+\.e\d+\b",
    "scene": (
        r"\bScene\b|\bscene_(lint|of|size)\b|\bMAX_SCENE\w*|"
        r"\bscenes_have_area\b|\bsites_have_no_geometry\b"
    ),
    "area and terrain": (
        r"\bTerrain(Type)?\b|\bDIFFICULT_COST\b|\"area\": \[|"
        r"^\s*area: \[|^\s*terrain:|\bentity\.(area|terrain)\b"
    ),
    "kind_prefix": r"\bkind_prefix\b",
    "no_move_left": r"\bno_move_left\b|\bNO_MOVE_LEFT\b",
    "kind as a type": (
        r"\b(event|e|failed|settled|expired|old|self|registry)\.kind\b|"
        r"\bkind_of\b|\b_KINDS\b|\"kind\": \"|Event\([^)]*\bkind=|"
        r"\bkind: str\b"
    ),
    # T7: bands and the combat state give way to positions and turn orders.
    "bands": (
        r"\b(band_between|set_band|pair_key|StartingBand)\b|"
        r"\bstate\.bands\b|\bBand\.(ENGAGED|NEAR|FAR)\b|bands\.(yaml|json)"
    ),
    "combat state": (
        r"\bstate\.combat\b|\bCombatView\b|\bclass Combat\b|"
        r"\b(core|procedures)[./]combat\b|"
        r"\"combat\.turn\"|\bapply_combat_rules\b|\bresult\.combat\b"
    ),
    "next_turn": r"\bnext_turn\b",
    "behaviour Choice": r"\bbehaviours(\.base)? import [^\n]*\bChoice\b",
}

RETIRED_PATHS = (
    "actions",
    "bands.json",
    "bands.yaml",
    "action.json",
    "conditions",
    "outcome",
    "scene",
    "scene_lint",
)


def scanned_files() -> list[Path]:
    """Returns every text file under the scanned paths, this one excluded."""
    found: list[Path] = []
    for name in SCANNED:
        path = ROOT / name
        candidates = [path] if path.is_file() else path.rglob("*")
        found.extend(
            p
            for p in candidates
            if p.suffix in SUFFIXES
            and p.resolve() != Path(__file__).resolve()
            and "__pycache__" not in p.parts
            and not any(
                p.relative_to(ROOT).is_relative_to(skip) for skip in UNSCANNED
            )
        )
    return sorted(found)


@pytest.mark.parametrize("name", sorted(RETIRED))
def test_no_retired_name_remains(name: str):
    pattern = re.compile(RETIRED[name])
    hits = [
        f"{path.relative_to(ROOT)}:{number}"
        for path in scanned_files()
        for number, line in enumerate(path.read_text().splitlines(), 1)
        if pattern.search(line)
    ]

    assert hits == [], f"{name} is retired (ADR 0030): {hits}"


def test_no_file_has_a_retired_name():
    stale = [
        str(path.relative_to(ROOT))
        for path in scanned_files()
        if any(
            part in RETIRED_PATHS or part.removesuffix(".py") in RETIRED_PATHS
            for part in path.parts
        )
    ]

    assert stale == [], f"retired file names (ADR 0030): {stale}"
