"""No name retired by ADR 0030 comes back.

The attitude `hostile` stays; only the category was renamed, so the
patterns below match the category's uses, not the word.
"""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCANNED = ("src", "tests", "content", "schemas", "README.md", "CLAUDE.md")
SUFFIXES = {".py", ".yaml", ".yml", ".json", ".jsonl", ".md", ".toml"}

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
}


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
