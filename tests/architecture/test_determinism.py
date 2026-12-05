"""Determinism: only core/dice.py may use randomness or the clock."""

import re

from tests.conftest import ROOT

FORBIDDEN = re.compile(
    r"^\s*(import random|from random import|import time"
    r"|from datetime import|import datetime)",
    re.M,
)


def test_no_randomness_or_clock_outside_dice():
    offenders = [
        str(path.relative_to(ROOT))
        for path in (ROOT / "src").rglob("*.py")
        if path.name != "dice.py" and FORBIDDEN.search(path.read_text())
    ]
    assert offenders == []
