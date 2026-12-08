"""The protocol's frame order rules, checked on a list of envelopes.

`docs/console/protocol.md`, "Connection and order" and "Trace files".
"""

import json
from pathlib import Path
from typing import Any

Frame = dict[str, Any]
NOT_IN_TRACE = {"connected", "perception"}
ONCE_PER_MESSAGE = ("narration", "gm_aside")
RUN_FIELDS = ("run_id", "parent_run_id", "run_type", "name", "start")


def read_trace(path: Path) -> list[Frame]:
    return [json.loads(line) for line in path.read_text().splitlines()]


def order_problems(frames: list[Frame]) -> list[str]:
    """Returns every broken order rule; empty when all hold."""
    problems: list[str] = []
    seqs = [f["seq"] for f in frames]
    if seqs != list(range(1, len(frames) + 1)):
        problems.append(f"seq is not 1, 2, 3, ... without gaps: {seqs}")
    if not frames or frames[0]["type"] != "hello":
        problems.append("the first frame is not hello")
    problems += [
        f"seq {f['seq']}: {f['type']} does not belong in a trace"
        for f in frames
        if f["type"] in NOT_IN_TRACE
    ]
    problems += _message_problems(frames)
    problems += _run_problems(frames)
    return problems


def _message_problems(frames: list[Frame]) -> list[str]:
    problems: list[str] = []
    current: str | None = None
    seen: dict[str, list[str]] = {}
    for f in frames:
        kind, mid = f["type"], f["message_id"]
        if kind == "message_started":
            if current is not None:
                problems.append(f"seq {f['seq']}: {mid} inside {current}")
            if mid is None or mid in seen:
                problems.append(f"seq {f['seq']}: bad or repeated id {mid}")
            current = mid
            seen[mid] = []
        elif current is None and mid is not None:
            problems.append(f"seq {f['seq']}: {kind} names {mid} outside it")
        elif current is not None and mid != current:
            problems.append(f"seq {f['seq']}: {kind} in {current} has {mid}")
        if current is not None:
            seen[current].append(kind)
        if kind == "message_done":
            current = None
    if current is not None:
        problems.append(f"{current} has no message_done")
    for mid, kinds in seen.items():
        if kinds.count("message_done") > 1:
            problems.append(f"{mid} has more than one message_done")
        for once in ONCE_PER_MESSAGE:
            if kinds.count(once) > 1:
                problems.append(f"{mid} has more than one {once}")
    return problems


def _run_problems(frames: list[Frame]) -> list[str]:
    problems: list[str] = []
    open_runs: list[Frame] = []
    by_seq = {f["seq"]: f for f in frames}
    for f in frames:
        kind, p = f["type"], f["payload"]
        if kind == "run_started":
            parent = open_runs[-1]["payload"]["run_id"] if open_runs else None
            if p["parent_run_id"] != parent:
                problems.append(f"seq {f['seq']}: parent is not the open run")
            open_runs.append(f)
        elif kind == "run":
            if not open_runs:
                problems.append(f"seq {f['seq']}: run closes nothing")
                continue
            started = open_runs.pop()
            if any(p[k] != started["payload"][k] for k in RUN_FIELDS):
                problems.append(
                    f"seq {f['seq']}: run does not close its run_started"
                )
            if f["message_id"] != started["message_id"]:
                problems.append(f"seq {f['seq']}: run crosses messages")
            seq = p["data"].get("command_result_seq")
            if p["run_type"] == "tool" and (
                seq not in by_seq or by_seq[seq]["type"] != "command_result"
            ):
                problems.append(f"seq {f['seq']}: names no command_result")
        elif kind == "message_done" and open_runs:
            problems.append(f"seq {f['seq']}: message_done with runs open")
    if open_runs:
        problems.append(f"{len(open_runs)} runs never closed")
    return problems
