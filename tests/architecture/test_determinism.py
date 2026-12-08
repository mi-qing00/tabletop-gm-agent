"""Determinism: only core/dice.py and observe/clock.py may use randomness
or the clock (ADR 0006, ADR 0040)."""

import re

from tests.conftest import ROOT

FORBIDDEN = re.compile(
    r"^\s*(import random|from random import|import time"
    r"|from datetime import|import datetime)",
    re.M,
)


SANCTIONED = {
    "src/tabletop_gm/core/dice.py",
    "src/tabletop_gm/observe/clock.py",
}


def test_no_randomness_or_clock_outside_the_two_sanctioned_files():
    offenders = [
        path.relative_to(ROOT).as_posix()
        for path in (ROOT / "src").rglob("*.py")
        if path.relative_to(ROOT).as_posix() not in SANCTIONED
        and FORBIDDEN.search(path.read_text())
    ]
    assert offenders == []


def test_the_sanctioned_files_exist():
    assert all((ROOT / name).is_file() for name in SANCTIONED)
