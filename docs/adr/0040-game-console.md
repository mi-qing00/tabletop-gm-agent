# 0040. The game console: server, frames and recordings

- Status: proposed
- Date: 2026-12-07
- Amends: ADR 0006 (a second sanctioned file for the clock), ADR 0039 (what a trace file holds)
- Relies on: ADR 0032 amendment (when a player's turn ends)

## Context

ADR 0039 chose LangSmith for generic LLM tracing and our own React console for what needs game
knowledge: "see as", the numbers behind labels, state and grid, scrubbing recorded sessions and
the live view. The console is also the M4 game client. ADR 0039 left open how the console is
built: the screen, the server, what crosses the WebSocket, what a recording holds, how a message
links to LangSmith, and what M3 must emit for any of it to work.

Two facts shape the answer. `Controller.choose` is a synchronous pull (ADR 0032), while a browser
pushes messages whenever the player sends them. And the determinism test forbids the clock and
randomness everywhere under `src/` except `core/dice.py` (ADR 0006), while run timings and a
session id need both.

## Decision

### One screen

The **story column** shows only what a player sees: narration and GM asides as two distinct
voices (ADR 0034), the player's own state card with its numbers (ADR 0001), and the input. The
**inspector** is a drawer beside it, toggled with a key, with three tabs: "see as", numbers
(commands, events and resolutions with their working, and the message's runs with their
LangSmith links) and state (snapshot, grid, diff).
Every number about other characters and about rolls lives in the drawer. Closing it gives the
player's view; opening it shows the same moment from the inside.

The first version builds, in order: live play (the base everything sits on), "see as", numbers,
state and grid, then recordings and scrubbing.

**Look:** two materials. The story column is paper with a literary serif, and the GM aside is set
as a margin note outside the text. The drawer is a dark instrument panel in a monospace, with
numbers in an accent colour.

### The server

- **FastAPI and uvicorn** in `src/tabletop_gm/server/`, a top layer beside `pipeline`; import-linter
  checks that nothing imports it. It serves the built console and one WebSocket.
- It binds to `127.0.0.1` only and runs **one session per process**: either a live game, or a
  recording opened read-only (`--open sessions/<session id>/trace.jsonl`).
- A live session starts with `Engine.begin(state)` on the freshly loaded world (ADR 0037), whose
  result is sent like any other command result.
- **The loop runs once per message.** A player message calls one pipeline function, which runs the
  turn loop with a player controller that answers with that input's commands and then has
  nothing more. What that means is the mode's `player_turn` (ADR 0032 amendment): with
  `per_message` (freeform) the player's turn ends and triggered characters react; with
  `until_spent` (combat) the controller answers **waiting** and the turn stays open. Either way
  the loop **returns when the player must act again**, because the turn ended and came back
  round, or because the controller is waiting. The server runs it with `asyncio.to_thread`,
  because model calls take seconds; frames reach the socket as they happen.
- The server keeps the session's frames in memory and **re-sends them all on connect**, so a
  browser refresh loses nothing.

### Frames

A **frame** is one JSON object on the WebSocket, in the envelope `{type, seq, message_id?,
payload}`; `seq` orders frames within a session. The full list, fields and ordering rules are in
[`docs/console/protocol.md`](../console/protocol.md). The choices that matter:

- From the browser: `player_command` (a command and its arguments as author ids: a developer
  input, and the only input before M3), `player_message` (text for the interpreter or the fast
  path, M3), `see_as` (a character and the `seq` of a command result).
- From the server: `connected` (first on every connection, never recorded), `hello`,
  `location`, `message_started`, `command_result`, `narration`, `gm_aside`, `run_started`, `run`,
  `message_done`, `perception`, `error`.
- **Every `command_result` carries a full state snapshot.** The browser computes diffs. The grid
  travels only in `location`: when the player enters a location, or when its grid changes (a
  door opening).
- **Narration is not streamed** in this version: replies are forms (ADR 0035), and partial
  structured arguments stream badly. A `narration_chunk` frame can be added later without
  changing the others.
- **"See as" is a request.** `perceive`, `known_facts` and `self_knowledge` are pure functions of a
  state, so the server computes them for any character at any command, live or in a recording,
  and answers with `perception`.

### Recordings

**A trace file is the stream of frames**, one per line, in `sessions/<session id>/trace.jsonl`,
beside the event log and the call log. Its first line is the `hello` frame, which records the
protocol version, the session id, the content and prompt versions and the git commit. Runs keep
their OpenTelemetry shape inside `run` frames.

Opening a recording sends its frames exactly as a live session would. A recording shows **what
happened**, even after the code has changed. Re-running a session from its inputs (ADR 0036)
stays a regression-test tool, not a console feature.

### Session ids and LangSmith links

- Each session gets a **random UUID at start**. It is the session id everywhere: the envelope,
  the `sessions/` folder name and the `hello` frame.
- **We choose LangSmith run ids:** `uuid5(session UUID, our id)` for every run the observer opens
  (a message, a workflow, an agent call, a command). At session start the server asks the SDK once
  for the project's URL prefix; each `run` frame then carries `langsmith_url` = prefix + run id.
  With tracing off there are no URLs and no links. Recordings keep the URLs.

### The clock

`observe/clock.py` holds `now()` and `new_session_uuid()`. It is the **second sanctioned file**,
beside `core/dice.py`, allowed to use the clock or randomness, and the determinism test's allowlist
names both. import-linter already stops the game layers from importing `observe`, so the engine
still cannot reach a clock.

### The observer and its hooks

The observer (ADR 0039) has two methods: `run(run_type, name, ids)`, a context manager that opens
a LangSmith run and writes `run_started` on entry and `run` on exit (so the live timeline shows
work in progress), and `emit(frame)` for every other frame. Each output (LangSmith, trace file,
live stream) implements both; the default observer does nothing. Frame models live in
`observe/protocol.py`, which the pipeline, agents and server import. `perception` frames feed
the inspector only, never the story column or an agent.

| Hook, in the pipeline or agents | Emits |
| --- | --- |
| session starts | `hello` (the trace file's header) |
| the scene changes | `location` |
| a message arrives | `message_started`; a `chain` run named `message` |
| route and steps chosen | a `chain` run named `workflow`, with the route and steps |
| each agent call | an `llm` run: role, prompt version, model, tokens, latency, attempts, call id |
| each `execute`, `end_turn` and `begin` | a `tool` run; `command_result` with snapshot, resolutions and reactions |
| the narrator speaks | `narration` or `gm_aside` |
| `AgentFailed` or a crash | `error` |
| the message is fully handled | `message_done` |

**M3 builds** the frame models, the observer, `clock.py`, the LangSmith and trace-file outputs and
every hook above. **M4 builds** the live output, the server and the console. Before M3's agents,
`player_command` input passes through the same hooks with no `llm` runs.

### The front end

- **Vite, React and TypeScript, with npm**, in `console/` at the repository root. The build writes
  `console/dist`, which the server serves, so play is one command.
- **Types are generated:** frame models, then JSON Schema (as `schemas/` is already generated),
  then TypeScript with `json-schema-to-typescript`. A check fails when the generated file is stale.
- **The store is the list of frames plus a cursor**, in Zustand. Every panel is derived from the
  frames up to the cursor. Live play appends and moves the cursor to the end; scrubbing moves the
  cursor; a recording is a list loaded at once. Live and recordings share one code path.
- **The grid is SVG** drawn by React, so each entity can be clicked ("see as") and hovered (sight
  lines). It shares no code with the Python grid renderer for tests (M2.5 T11).

### Testing

- Python: WebSocket protocol tests with FastAPI's test client (frame order, reconnect, `see_as`
  at a past command, trace file equal to the live stream, no secrets, localhost binding, generated
  files current).
- Front end: Vitest for the pure logic (frames and cursor to views, snapshot diffs), and three
  Playwright flows against the real server: play a command; open the drawer and "see as"; open a
  recording and scrub.
- **One shared fixture:** a Python test runs a scripted session and writes
  `tests/fixtures/console/*.jsonl`, validated against the schema; the front-end tests load the same
  files, so the two sides cannot disagree about the protocol unnoticed.
- CI gains a Node job: type check, Vitest and Playwright.

## Consequences

- LangSmith covers generic LLM tracing; the console builds only game views, and links each message
  and agent call to its LangSmith run.
- Live play, a browser refresh and an opened recording are the same thing to the browser: a list
  of frames.
- The console shows nothing until M3's observer exists; M4 depends on M3.
- Recordings are larger than the logs they duplicate (a snapshot per command, a few MB per
  session), which is acceptable at our scale.
- A protocol change bumps the protocol version; the console must refuse a recording whose version
  it does not support rather than show it wrongly.
- The project gains a Node toolchain and a second CI job.
- Out of scope for the first version: several sessions per server, streamed narration, editing
  state from the console, and accounts.
