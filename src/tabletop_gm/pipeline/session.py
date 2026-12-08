"""A play session: what lives from the first message to the last (ADR 0040).

The terminal player and the console's server both start play here. A
session owns its id, state, dice and observer, numbers its messages and
keeps its files together in `sessions/<session id>/`.
"""

import subprocess
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from tabletop_gm.agents.call import CALL_LOG, Caller, CallLog
from tabletop_gm.agents.model import FormClient
from tabletop_gm.agents.roles import Roles
from tabletop_gm.core.dice import Dice
from tabletop_gm.core.state import GameState
from tabletop_gm.engine import CommandResult, Engine
from tabletop_gm.observe.clock import SYSTEM_CLOCK, Clock
from tabletop_gm.observe.observer import NullObserver, Observer
from tabletop_gm.observe.protocol import Hello
from tabletop_gm.pipeline.frames import (
    GridWatch,
    command_result_frame,
    location_frame,
    player_of,
)
from tabletop_gm.pipeline.transcript import TRANSCRIPT_FILE, Transcript
from tabletop_gm.ruleset.content import initial_state, load_ruleset, load_world

SESSIONS = Path("sessions")
"""Where session folders go, relative to where play runs; gitignored."""
EVENT_LOG = "events.jsonl"
"""The event log's file name in a session's folder."""
MESSAGE_PREFIX = "m"
"""Message ids are this plus a number, from 1 per session."""
RULESETS = Path("rulesets")
"""Rulesets sit here, beside the `worlds` folder of a world."""


@dataclass
class Session:
    """One game in play.

    Attributes:
        id: The session id, a UUID.
        engine: The engine for the world's ruleset.
        state: The state now.
        dice: The session's dice.
        observer: Where frames and runs go.
        folder: `sessions/<id>/`, holding the session's files.
        player: The player character's id.
        style: The narration style; None before one is chosen.
        log_prompts: Whether call log lines include prompts (ADR 0040).
        clock: Where times come from.
        messages: How many messages have been numbered.
        grids: The player's location grid as last sent.
        transcript: What was said and narrated, per message.
        call_log: Every agent call, with prompts if `log_prompts`.
        roles: Who answers each agent role; None when no agent plays.
        clients: A model client per provider name in `roles`.
        caller: Calls roles for this session, writing its call log;
            None without `roles`.
    """

    id: str
    engine: Engine
    state: GameState
    dice: Dice
    observer: Observer
    folder: Path
    player: str
    style: str | None = None
    log_prompts: bool = False
    clock: Clock = SYSTEM_CLOCK
    messages: int = 0
    grids: GridWatch = field(init=False)
    transcript: Transcript = field(init=False)
    call_log: CallLog = field(init=False)
    roles: Roles | None = None
    clients: Mapping[str, FormClient] = field(
        default_factory=dict[str, FormClient]
    )
    caller: Caller | None = field(init=False)

    def __post_init__(self) -> None:
        """Starts the grid watch and the transcript; both empty."""
        self.grids = GridWatch(self.player)
        self.transcript = Transcript(self.folder / TRANSCRIPT_FILE)
        self.call_log = CallLog(self.folder / CALL_LOG, self.log_prompts)
        self.caller = None
        if self.roles is not None:
            self.caller = Caller(
                roles=self.roles,
                clients=self.clients,
                log=self.call_log,
                observer=self.observer,
                clock=self.clock,
            )

    @property
    def event_log(self) -> Path:
        """The session's event log."""
        return self.folder / EVENT_LOG

    def next_message_id(self) -> str:
        """Numbers the next player message.

        Returns:
            `m1`, `m2`, ... in order.
        """
        self.messages += 1
        return f"{MESSAGE_PREFIX}{self.messages}"

    def record(self, results: Iterable[CommandResult]) -> None:
        """Appends results' events to the event log and moves the state on.

        Args:
            results: Engine results in the order they happened; each one's
                events include its reactions'.
        """
        lines: list[str] = []
        for result in results:
            lines += [e.model_dump_json() + "\n" for e in result.events]
            self.state = result.state
        with self.event_log.open("a", encoding="utf-8") as log:
            log.writelines(lines)


def start_session(
    world: Path,
    style: str | None = None,
    observer: Observer | None = None,
    log_prompts: bool = False,
    *,
    sessions: Path = SESSIONS,
    clock: Clock = SYSTEM_CLOCK,
    seed: int | None = None,
    git_commit: str | None = None,
    roles: Roles | None = None,
    clients: Mapping[str, FormClient] | None = None,
) -> Session:
    """Starts a session: loads the world and runs `Engine.begin`.

    Hook 1 (ADR 0040): emits `hello`, `location` and the `begin` command
    result; opens no run. Creates `sessions/<id>/` and writes the begin
    events to its event log.

    Args:
        world: The world's folder, under `content/worlds/`.
        style: The narration style.
        observer: Where frames go; `NullObserver` if None.
        log_prompts: Whether call log lines include prompts.
        sessions: The folder session folders go in.
        clock: Gives the session id and times; injectable for tests.
        seed: The dice's seed; None for a random one.
        git_commit: The commit to report; found with git if None.
        roles: Who answers each agent role; None for no agents.
        clients: A client per provider; built from `roles` if None.

    Returns:
        The session, at the start of play.
    """
    loaded = load_world(world)
    ruleset = load_ruleset(world.parent.parent / RULESETS / loaded.info.ruleset)
    engine = Engine(ruleset, loaded)
    dice = Dice(seed=seed)
    began = engine.begin(initial_state(loaded), dice)
    session_id = clock.new_session_uuid()
    folder = sessions / session_id
    folder.mkdir(parents=True, exist_ok=False)
    session = Session(
        id=session_id,
        engine=engine,
        state=began.state,
        dice=dice,
        observer=observer or NullObserver(),
        folder=folder,
        player=player_of(began.state),
        style=style,
        log_prompts=log_prompts,
        clock=clock,
        roles=roles,
        clients=_clients(roles, clients),
    )
    session.event_log.touch()
    session.record([began])
    session.observer.emit(
        Hello(
            session=session_id,
            versions=engine.versions.model_dump(),
            git_commit=git_commit or current_commit(),
            player=session.player,
            style=style,
            started_at=clock.now(),
        )
    )
    grid = session.grids.changed(session.state)
    if grid is not None:
        session.observer.emit(location_frame(grid))
    session.observer.emit(command_result_frame("begin", began))
    return session


def current_commit() -> str | None:
    """Returns the git commit play runs from, or None if unknown.

    Returns:
        The full hash of `HEAD`, or None outside a git checkout.
    """
    try:
        done = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    return done.stdout.strip() or None


def _clients(
    roles: Roles | None, clients: Mapping[str, FormClient] | None
) -> Mapping[str, FormClient]:
    """The given clients, or one real client per provider in `roles`."""
    if clients is not None:
        return clients
    if roles is None:
        return {}
    return {name: p.client() for name, p in roles.providers.items()}
