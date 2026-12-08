# 0040. The game console: server, frames and recordings

- Status: accepted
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
**inspector** is a drawer beside it, toggled with a key, with three tabs in this order: "see as",
numbers (commands, events and resolutions with their working, and the message's runs with their
LangSmith links) and state (snapshot, grid, diff). Every number about other characters and about
rolls lives in the drawer, and so do the LangSmith links: the story column has none. Closing the
drawer gives the player's view; opening it shows the same moment from the inside.

- During play the drawer opens on **numbers**.
- Clicking a character on the grid opens **"see as"** for that character.

The first version builds, in order: live play (the base everything sits on), "see as", numbers,
state and grid, then recordings and scrubbing.

**Look:** two materials. The story column is paper with a literary serif. The player's lines and
the narration are upright; only the GM aside is italic, set as a margin note outside the text.
The drawer is a dark instrument panel in a monospace, with numbers in an accent colour. The
approved wireframes are the design artifact
[Game console wireframes (M4)](https://claude.ai/artifact/D3fV53kUe7QuiGYgafB48V).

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
  and answers with `perception`. It reaches them through the perspective provider (below), never
  by importing the knowledge module.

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

### Perspectives

"See as" and M3's briefings need the same three queries, and both sit outside the knowledge
module, which ADR 0038 says only the loader imports. So the queries are reached **through a
registry**, as modules already add effects and requirements:

- `ruleset/perspective.py` (shared code) defines a `PerspectiveProvider` protocol with
  `perceive(state, actor, translator)`, `known_facts(state, actor)` and
  `self_knowledge(state, actor)`, the models they return (`Perception`, `Perceived`, `Here`,
  `ExitView`, `KnownFact`, `Known`, `Own`, moved here from `modules/knowledge/queries.py`), and
  the `PERSPECTIVES` registry.
- The knowledge module registers its provider when it is loaded. At most one provider may be
  registered; a second is an error at load.
- The server and the briefing layer look the provider up. **With none registered, "see as" is
  disabled**: `connected` says so, the console greys out the tab, and a `see_as` frame gets
  `error` with `not_available`. Briefings without a provider are M3's to define.
- Built in M3, before the briefing blocks, so that both users find it in place.

### The observer and its hooks

**The observer** (ADR 0039) has two methods:

```python
class Observer(Protocol):
    def run(
        self, run_type: RunType, name: str, key: str, data: Mapping[str, Any] | None = None
    ) -> AbstractContextManager[OpenRun]: ...
    def emit(self, frame: Frame) -> int: ...   # returns the frame's seq
```

- `run` writes `run_started` on entry and `run` on exit, so the live timeline shows work in
  progress. On an exception it closes the run with `status: "error"` and re-raises.
  `OpenRun.set(data=..., inputs=..., outputs=...)` adds to the run while it is open: `data` goes
  into the closing `run` frame; `inputs` and `outputs` (an agent call's messages and parsed
  reply) go to LangSmith only, never into a frame.
- **`--log-prompts`**, a session flag (`start_session(..., log_prompts=False)`, and the same flag
  on the terminal player and `gm-console`), also writes each call's prompt (system and user
  messages) into its call log line (ADR 0036). It is off by default; the secrets test covers it.
- **One real observer, `Fanout`**, in `observe/observer.py`, beside `NullObserver` (the
  default). It is the only place frames are numbered, so the trace file and the live stream
  always agree. For each frame it:
  - wraps it in the envelope, numbering `seq` and filling `message_id` from the last
    `message_started` it emitted until that message's `message_done`;
  - for runs, computes the run id (`uuid5(session id, key)`), takes the parent from its stack of
    open runs, and takes times from `clock.now()`;
  - hands the envelope to each output in turn.
- **Outputs** implement `write(envelope)`, `run_opened(envelope, inputs)` and
  `run_closed(envelope, outputs)`. The trace file (`observe/trace_file.py`) and the live stream
  (`server/live.py`, M4) write envelopes and ignore inputs and outputs. LangSmith
  (`observe/langsmith.py`) creates and closes runs and ignores every other frame.
- **Telemetry never breaks play:** an output that raises is logged and switched off for the rest
  of the session, and `Fanout` emits one `error` frame with code `output_failed`, naming the
  output, to the outputs still running, so the console shows it.
- Frame models live in `observe/protocol.py`, which the pipeline, agents and server import.
  `perception` frames feed the inspector only, never the story column or an agent.

**The session.** `pipeline/session.py` holds what lives for a whole session: the session id, the
state, the dice, the observer, the message counter and the last grid sent. The terminal player
and the console's server both start play through it.

**The hooks.** Every frame from a game session comes from one of these call sites. `m` is the
message id; `n` counts engine calls within the message from 1.

| # | Call site (task) | When | Calls |
| --- | --- | --- | --- |
| 1 | `pipeline/session.start_session(world, style, observer)` (M3) | a session starts: load the world, run `Engine.begin` | `emit(hello)`, `emit(location)`, `emit(command_result)` with `call: begin`; no run |
| 2 | `pipeline/message.handle_message(session, text)` (M3 T8) and `handle_command(session, command, args)` (M4) | a player message or developer command arrives; the session assigns `m<n>` | `emit(message_started)`; `run(chain, "message", m)` around all of the below; in `finally`, after the run closes, `emit(message_done)` with the turn, `player_turn` and `stopped` |
| 3 | the route's workflow (M3 T8) | the interpreter or the fast path has chosen a route | `run(chain, "workflow", f"{m}/workflow", {route, steps})` around the steps, reactions and narrator. The fast-path parser itself gets no run (it calls no model), but the commands it chooses still get `tool` runs (hook 5) and the narrator its `llm` run (hook 4) |
| 4 | `agents/call.call_role(...)`: the one function that calls `reply_form` and writes the call log (M3 T5) | every agent call: interpreter, roleplay, narrator | `run(llm, role, call_id)`; `set(data=…, inputs=messages, outputs=form)`; retries stay inside the one run and count as `attempts` |
| 5 | `pipeline/loop.run(..., observer)` (exists; gains the argument, default `NullObserver`) | around every `execute` and `end_turn` | `run(tool, command or "end_turn", f"{m}/call{n}")`; inside it `seq = emit(command_result)`, then `set(data={command_result_seq: seq, refusal_reason})`; after it, `emit(location)` when the player's location or its grid differs from the last sent |
| 6 | the narrator (M3 T10) | narration written | `emit(narration)` with text and style |
| 7 | the interpreter's `clarify` reply (M3 T8); the narrator in aside mode (M3 T10) | the GM speaks outside the fiction | `emit(gm_aside)` with `reason`: `clarify`, `question`, `meta` or `unreadable` |
| 8 | `handle_message`, around everything | `AgentFailed` | `emit(error)` with `agent_failed`; the narrator's in-fiction fallback follows as `narration` |
| 9 | `handle_message`, around everything | any other exception | `emit(error)` with `crash`; open runs close with `status: "error"`; `message_done` still follows; the exception goes to the caller |

**Also required of M3**, so the console can join everything up:

- Message ids are `m1`, `m2`, ... per session, in the call log and on the commands a message runs.
- A session's files share one folder, `sessions/<session id>/`: event log, call log and
  `trace.jsonl`. The session id comes from `clock.new_session_uuid()`.
- The determinism test allows `observe/clock.py` beside `core/dice.py` (ADR 0006 amendment).
- The secrets test covers the trace file, and the call log with `--log-prompts` on.
- The perspective provider and `PERSPECTIVES` (above), registered by the knowledge module.
- A test runs a scripted session through `Fanout` with the trace-file output and checks the
  frame order rules of the protocol spec.

**M3 builds** the frame models, `clock.py`, the observer, the trace-file and LangSmith outputs,
the session, `--log-prompts`, the perspective provider and hooks 1 to 9. **M4 builds**
`handle_command`, the live output, the server and the console.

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
  and agent call to its LangSmith run from the drawer.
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

## Amendment (2026-12-08): from building the observer (M3 T4 to T8)

- Outputs implement `write(envelope)`, `run_opened(envelope)` and
  `run_closed(envelope, inputs, outputs)`: an agent call sets its inputs after its run opens, so
  inputs reach an output with the outputs, at close.
- Agent call runs are keyed `<message>/agent<n>`, so they never collide with command runs
  (`<message>/call<n>`).
- `Fanout` and the trace file learn the session id from the `hello` frame; every event records its
  message id (`Event.message`).
