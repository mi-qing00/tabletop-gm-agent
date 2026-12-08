"""Terminal play: one session, typed messages in, narration out (M3 T17).

`python -m tabletop_gm.play --world thornfield --style simple` starts a
session with the trace file (and LangSmith when tracing is on), reads a
line at a time, handles it, and prints the narration and the GM's asides,
the asides marked as the GM speaking. `/quit` ends it.

Design: a session saves what a replay needs in `play.json` (world, style,
seed); the player's words are in its transcript and every model reply in
its call log (ADR 0036). `--replay <session>` plays the same words again
with `RecordedModel`, so no model is called and the events and narrations
come out the same.
"""

import argparse
import os
import sys
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import TextIO

from pydantic import BaseModel, ConfigDict

from tabletop_gm.agents.call import CALL_LOG, CallLog
from tabletop_gm.agents.model import FormClient
from tabletop_gm.agents.recorded import RecordedModel
from tabletop_gm.agents.roles import ROLES_FILE, Roles, load_roles
from tabletop_gm.core.dice import fresh_seed
from tabletop_gm.observe.clock import SYSTEM_CLOCK, Clock
from tabletop_gm.observe.langsmith import langsmith_from_env
from tabletop_gm.observe.observer import Fanout, Output
from tabletop_gm.observe.trace_file import TraceFile
from tabletop_gm.pipeline.message import handle_message
from tabletop_gm.pipeline.routes import MessageResult
from tabletop_gm.pipeline.session import SESSIONS, Session, start_session
from tabletop_gm.pipeline.transcript import TRANSCRIPT_FILE, Transcript

WORLDS = Path("content/worlds")
"""Where `--world` names a folder."""
PLAY_FILE = "play.json"
"""What a replay needs that the other session files do not hold."""
ENV_FILE = Path(".env")
"""Keys live here, gitignored; never printed or logged."""
QUIT = "/quit"
PROMPT = "> "
GM_MARK = "[GM] "
"""Marks a GM aside: the GM speaking outside the story."""
WELCOME = "Type what you do. {quit} ends the session."
SAVED = "Session saved in {folder}"


class PlayFile(BaseModel):
    """A session's `play.json`.

    Attributes:
        world: The world's folder.
        style: The narration style the session started with.
        seed: The dice's seed.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    world: str
    style: str | None
    seed: int


def load_env(path: Path = ENV_FILE) -> None:
    """Puts `.env`'s `NAME=value` lines into the environment.

    A variable already set wins. Values are never printed or logged.

    Args:
        path: The file; nothing happens if it does not exist.
    """
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, _, value = line.partition("=")
        os.environ.setdefault(name.strip(), value.strip().strip("\"'"))


def observer_for(sessions: Path, clock: Clock) -> Fanout:
    """The trace file, and LangSmith when tracing is on (ADR 0040).

    Args:
        sessions: The folder session folders go in.
        clock: Where run times come from.

    Returns:
        The fanout.
    """
    outputs: list[Output] = [TraceFile(sessions)]
    prefix = None
    found = langsmith_from_env()
    if found is not None:
        langsmith, prefix = found
        outputs.append(langsmith)
    return Fanout(outputs, clock, langsmith_prefix=prefix)


def show(result: MessageResult, out: TextIO) -> None:
    """Prints what the player sees: the asides, then the narration.

    Args:
        result: The message's result.
        out: Where to print.
    """
    for aside in result.asides:
        print(GM_MARK + aside.text, file=out)
    if result.narration:
        print(result.narration, file=out)


def play_lines(
    session: Session, lines: Iterable[str], out: TextIO, echo: bool = False
) -> None:
    """Handles typed lines until `/quit` or the end of input.

    Args:
        session: The session.
        lines: The player's lines.
        out: Where to print.
        echo: Print each line after the prompt, as when replaying.
    """
    print(WELCOME.format(quit=QUIT), file=out)
    for raw in lines:
        text = raw.strip()
        if echo:
            print(PROMPT + text, file=out)
        if text == QUIT:
            break
        if text:
            show(handle_message(session, text), out)
    print(SAVED.format(folder=session.folder), file=out)


def start(
    world: Path,
    *,
    style: str | None = None,
    seed: int | None = None,
    log_prompts: bool = False,
    sessions: Path = SESSIONS,
    roles: Roles | None = None,
    clients: Mapping[str, FormClient] | None = None,
    clock: Clock = SYSTEM_CLOCK,
) -> Session:
    """Starts a session for play and saves its `play.json`.

    Args:
        world: The world's folder.
        style: The narration style; the default if None.
        seed: The dice's seed; a fresh one if None.
        log_prompts: Whether call log lines include prompts.
        sessions: The folder session folders go in.
        roles: Who answers each role; `roles.yaml` if None.
        clients: A client per provider; real ones from `roles` if None.
        clock: Gives the session id and times.

    Returns:
        The session.
    """
    chosen = fresh_seed() if seed is None else seed
    session = start_session(
        world,
        style,
        observer_for(sessions, clock),
        log_prompts,
        sessions=sessions,
        clock=clock,
        seed=chosen,
        roles=roles or load_roles(ROLES_FILE),
        clients=clients,
    )
    saved = PlayFile(world=str(world), style=style, seed=chosen)
    (session.folder / PLAY_FILE).write_text(
        saved.model_dump_json(indent=2) + "\n", encoding="utf-8"
    )
    return session


def recorded_clients(folder: Path, roles: Roles) -> dict[str, FormClient]:
    """A replaying client per provider, from a session's call log.

    Args:
        folder: The recorded session's folder.
        roles: The roles file, for the provider names.

    Returns:
        Clients that answer from the recording only.
    """
    lines = (
        CallLog.read(folder / CALL_LOG) if (folder / CALL_LOG).exists() else []
    )
    return {
        name: RecordedModel([c for c in lines if c.provider == name])
        for name in roles.providers
    }


def replay(
    folder: Path,
    out: TextIO,
    *,
    sessions: Path = SESSIONS,
    clock: Clock = SYSTEM_CLOCK,
) -> Session:
    """Plays a recorded session again with no model call.

    Args:
        folder: The recorded session's folder.
        out: Where to print.
        sessions: The folder the new session's folder goes in.
        clock: Gives the new session id and times.

    Returns:
        The new session.
    """
    saved = PlayFile.model_validate_json(
        (folder / PLAY_FILE).read_text(encoding="utf-8")
    )
    roles = load_roles(ROLES_FILE)
    session = start(
        Path(saved.world),
        style=saved.style,
        seed=saved.seed,
        sessions=sessions,
        roles=roles,
        clients=recorded_clients(folder, roles),
        clock=clock,
    )
    said = Transcript.load(folder / TRANSCRIPT_FILE).entries
    play_lines(session, [e.text for e in said if e.text], out, echo=True)
    return session


def _arguments(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m tabletop_gm.play",
        description="Play a world in the terminal.",
    )
    parser.add_argument("--world", default="thornfield")
    parser.add_argument("--style", default=None)
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--log-prompts", action="store_true")
    parser.add_argument(
        "--replay", metavar="SESSION", help="a session id or folder to replay"
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Plays in the terminal, or replays a session.

    Args:
        argv: The arguments; `sys.argv[1:]` if None.

    Returns:
        The exit status.
    """
    args = _arguments(argv)
    load_env()
    if args.replay:
        folder = Path(args.replay)
        if not folder.is_dir():
            folder = SESSIONS / args.replay
        replay(folder, sys.stdout)
        return 0
    session = start(
        WORLDS / args.world,
        style=args.style,
        seed=args.seed,
        log_prompts=args.log_prompts,
    )

    def typed() -> Iterable[str]:
        while True:
            try:
                yield input(PROMPT)
            except EOFError:
                return

    play_lines(session, typed(), sys.stdout)
    return 0
