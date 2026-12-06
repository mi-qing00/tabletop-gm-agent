"""Golden replays: record a scenario's commands, rolls and events, then
check a fresh run reproduces every event (ADR 0005, 0006).

    uv run python -m tests.replay.golden      # re-record every scenario

Re-record only when a behaviour change is intended, and review the diff.
"""

import json
import sys
from pathlib import Path
from typing import Any

from tabletop_gm.core.dice import Dice, DiceExhausted
from tests.scenarios.runner import Scenario, load_scenario, play

GOLDEN = Path(__file__).parent / "golden"
SCENARIOS = Path(__file__).parent.parent / "scenarios"


def _events(scenario: Scenario, dice: Dice) -> list[dict[str, Any]]:
    played = play(scenario, dice)
    return [
        event.model_dump(mode="json")
        for result in played.results
        for event in result.events
    ]


def record(scenario_path: Path, golden: Path = GOLDEN) -> Path:
    """Plays a scenario with its seed and writes its golden file.

    The first line holds the scenario and every roll; each following line
    is one event, in order.

    Args:
        scenario_path: The scenario's YAML file.
        golden: The folder to write to.

    Returns:
        The written file, `<golden>/<scenario name>.jsonl`.
    """
    scenario = load_scenario(scenario_path)
    dice = Dice(seed=scenario.seed)
    events = _events(scenario, dice)
    header = {
        "scenario": scenario.model_dump(mode="json"),
        "rolls": dice.rolled,
    }
    path = golden / f"{scenario_path.stem}.jsonl"
    lines = [json.dumps(header, sort_keys=True)]
    lines += [json.dumps(event, sort_keys=True) for event in events]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def first_difference(path: Path) -> str | None:
    """Replays a golden file with its recorded rolls and compares events.

    Args:
        path: A golden .jsonl file.

    Returns:
        None if every event matches; otherwise a sentence naming the first
        event that differs (or the point where the run ran out of rolls).
    """
    header, *recorded = [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
    ]
    scenario = Scenario.model_validate(header["scenario"])
    try:
        replayed = _events(scenario, Dice(replay=header["rolls"]))
    except DiceExhausted as error:
        return (
            f"{path.name}: the replay needed more rolls than recorded ({error})"
        )
    for index, (old, new) in enumerate(zip(recorded, replayed, strict=False)):
        if old != new:
            return (
                f"{path.name}: event {index} ({old['id']} {old['type']}) "
                f"differs:\n  recorded {old}\n  replayed {new}"
            )
    if len(recorded) != len(replayed):
        return (
            f"{path.name}: recorded {len(recorded)} events, replayed "
            f"{len(replayed)}; the first {min(len(recorded), len(replayed))} "
            "match"
        )
    return None


def main() -> int:
    for scenario_path in sorted(SCENARIOS.glob("*.yaml")):
        print(record(scenario_path))
    return 0


if __name__ == "__main__":
    sys.exit(main())
