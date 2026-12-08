"""Terminal play and replay (M3 plan, T17)."""

import io
import json
import os

from tabletop_gm.agents.interpreter import ACTION, Interpreted, ResolvedStep
from tabletop_gm.agents.roles import load_roles
from tabletop_gm.pipeline.play import (
    GM_MARK,
    PLAY_FILE,
    QUIT,
    load_env,
    play_lines,
    replay,
    start,
)
from tabletop_gm.pipeline.routes import ROUTES, MessageContext
from tabletop_gm.pipeline.session import EVENT_LOG
from tests.agent_helpers import CLOCK, SEED, THORNFIELD, ByForm, form
from tests.secrets_check import files_with_keys, plant_keys

ASKED = form(route="question", question="Anyone selling weapons here?")
SWING = form(
    route="action", steps=[{"command": "attack", "args": {"target": "goblin"}}]
)
ANSWER = form(text="There is a trader in the square.")
PRESS_ON = form(text="You press on.")
TELL_PRICE = form(
    command="tell", args={"to": "traveler", "fact": "sword.price"}
)

TO_THE_CAVE = [
    "Anyone selling weapons around here?",
    "walk to the trader",
    "buy the sword",
    "talk to the trader",
    "buy the sword",
    "wield the sword",
    "go east",
    "go east",
    "open the gate",
    "go east",
    "walk to the pillar",
]
TO_THE_DEFEAT = [
    "walk to the goblin",
    "I take a swing at the goblin",
    "end turn",
    "attack the goblin",
]


def scripted_roles() -> ByForm:
    return ByForm(
        Interpretation=[ASKED, SWING],
        NarratorReply=[ANSWER, PRESS_ON],
        RoleplayReply=[TELL_PRICE, form()],
    )


def begin(tmp_path, model, folder="sessions"):
    return start(
        THORNFIELD,
        seed=SEED,
        sessions=tmp_path / folder,
        roles=load_roles(),
        clients={"zhipu": model},
        clock=CLOCK,
    )


def test_a_typed_session_runs_to_the_goblins_defeat(tmp_path):
    session = begin(tmp_path, scripted_roles())
    out = io.StringIO()

    play_lines(session, TO_THE_CAVE, out)
    # The goblin waits unseen behind the pillar, so no typed words can
    # name it yet: this one step is given as the interpreter would give
    # it, once it could (see the M3 pull request).
    creep = Interpreted(
        ACTION, (ResolvedStep(command="walk", args={"toward": "npc.goblin"}),)
    )
    ctx = MessageContext(session, session.caller, "m99", "creep on", creep)
    ROUTES.get(ACTION)(ctx)
    play_lines(session, [*TO_THE_DEFEAT, QUIT, "never read"], out)

    goblin = session.state.get("npc.goblin")
    assert any(tag.name == "defeated" for tag in goblin.tags)
    assert "item.sword" in session.state.get(session.player).inventory
    printed = out.getvalue()
    assert GM_MARK + "There is a trader in the square." in printed
    assert "You press on." in printed
    assert "Session saved in" in printed
    saved = json.loads((session.folder / PLAY_FILE).read_text())
    assert saved["seed"] == SEED


def test_replay_gives_the_same_events_and_narrations_without_a_model(
    tmp_path,
):
    model = scripted_roles()
    first = begin(tmp_path, model)
    play_lines(first, TO_THE_CAVE, io.StringIO())
    calls = len(model.sent)

    again = replay(first.folder, io.StringIO(), sessions=tmp_path / "again")

    assert len(model.sent) == calls  # no model was asked
    events = (first.folder / EVENT_LOG).read_text()
    assert (again.folder / EVENT_LOG).read_text() == events
    told = [e.narration for e in first.transcript.entries]
    assert [e.narration for e in again.transcript.entries] == told
    asides = [a.text for e in first.transcript.entries for a in e.asides]
    replayed = [a.text for e in again.transcript.entries for a in e.asides]
    assert replayed == asides
    assert again.state == first.state


def test_keys_reach_no_file_a_played_session_writes(tmp_path, monkeypatch):
    plant_keys(monkeypatch)
    session = begin(tmp_path, scripted_roles())

    play_lines(session, TO_THE_CAVE[:4], io.StringIO())

    assert files_with_keys(tmp_path) == []


def test_env_file_sets_unset_variables_only(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text('# keys\nGM_TEST_A="from file"\nGM_TEST_B=file\n')
    monkeypatch.delenv("GM_TEST_A", raising=False)
    monkeypatch.setenv("GM_TEST_B", "already")

    load_env(env)

    assert os.environ["GM_TEST_A"] == "from file"
    assert os.environ["GM_TEST_B"] == "already"
    monkeypatch.delenv("GM_TEST_A")
