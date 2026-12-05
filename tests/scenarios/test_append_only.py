"""The event log is append-only: no event changes after it is appended.

Design: ADR 0005 and the ADR 0026 amendment. The whole v5 adventure is
played with every event snapshotted the moment it is recorded; at the end
each event must still equal its snapshot.
"""

import copy

import pydantic
import pytest

from tabletop_gm.core.context import TurnContext
from tabletop_gm.core.events import Event
from tabletop_gm.effects.interpreter import RESOLUTION, RESOLUTION_SETTLED
from tests.scenarios.runner import load_scenario, play
from tests.scenarios.test_scenarios import V5


def test_no_event_changes_after_it_is_appended(monkeypatch):
    recorded: list[tuple[Event, dict[str, object]]] = []
    original = TurnContext.record

    def snapshotting(self, *args, **kwargs):
        event = original(self, *args, **kwargs)
        recorded.append((event, copy.deepcopy(event.model_dump())))
        return event

    monkeypatch.setattr(TurnContext, "record", snapshotting)

    play(load_scenario(V5))

    assert recorded, "the scenario recorded no events"
    changed = [
        event.id for event, snapshot in recorded
        if event.model_dump() != snapshot
    ]
    assert changed == []


def test_an_event_cannot_be_reassigned():
    event = Event(id="s1.e0", step=1, kind="resolution")

    with pytest.raises(pydantic.ValidationError):
        event.data = {"resolution": "success"}


def test_each_resolution_is_settled_by_a_later_event():
    played = play(load_scenario(V5))
    events = [e for r in played.results for e in r.events]

    resolutions = [e for e in events if e.kind == RESOLUTION]
    settled = [e for e in events if e.kind == RESOLUTION_SETTLED]
    assert resolutions
    assert [s.data["resolution_id"] for s in settled] == [
        r.id for r in resolutions
    ]
    for resolution in resolutions:
        assert {"blow", "effects", "health"}.isdisjoint(resolution.data)
