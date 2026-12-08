# M4: The game console

Play in the browser, with an inspector beside the story (ADR 0040). A small local server runs
one session and streams its frames over a WebSocket; a React console shows the story column, and
a drawer with "see as", numbers and state. The same console opens a session's trace file as a
read-only recording and scrubs through it. Generic LLM tracing stays in LangSmith (ADR 0039).

**Done when** the Thornfield adventure plays in a browser at `http://127.0.0.1:8765`, from the
gate to the goblin's defeat; for any message the drawer shows "see as" for any character, the
numbers behind every roll, and the state diff; and that session's `trace.jsonl` opens as a
recording that scrubs to any frame and shows the same views.

**Out of scope:** several sessions per server; streamed narration; editing state from the
console; accounts and authentication; sight lines with cover drawn on the grid (v1 draws a line
per visible entity only); a phone layout beyond what the page's flex wrapping gives; LangGraph.

## Ground rules

- Branch: `m4-console` from `main`, after M3 is merged.
- One commit per task, prefixed with its id. All checks pass after every task: the six in
  `CLAUDE.md` and, from T8, `npm run check` in `console/` (type check, then Vitest).
- **No test or CI job calls a model provider or LangSmith.** Sessions in tests use M3's scripted
  replies (`FakeModel`), the `NullObserver` or a fixed clock.
- The frame shapes are `docs/console/protocol.md`; a change to a frame changes that file in the
  same commit, and bumps `protocol` if it is breaking.
- Use the terms in `docs/glossary.md` (frame, snapshot, trace file, recording, scrub, see as,
  inspector). New terms get entries.
- If this plan is unclear or conflicts with an ADR, stop and ask in the PR. Do not choose.

## What M3 must have delivered

M4 starts only when these exist (ADR 0040, "The observer and its hooks"). If one is missing,
stop and say which.

- `observe/protocol.py` (frame models), `observe/clock.py`, `observe/observer.py` (`Observer`,
  `NullObserver`, `Fanout`) and `observe/trace_file.py`.
- `Fanout` accepts the session id and a clock function, so tests get fixed ids and times.
- `pipeline/session.py` (`start_session`) and `pipeline/message.py` (`handle_message`), with
  hooks 1 to 9 emitting frames.
- Message ids `m1`, `m2`, ...; each session's logs in `sessions/<session id>/`.
- `start_session(..., log_prompts=False)`, writing prompts into the call log when on.
- `Fanout` emitting `error` with `output_failed` when it switches an output off.
- `ruleset/perspective.py`: the `PerspectiveProvider` protocol, its models and the `PERSPECTIVES`
  registry, with the knowledge module's provider registered.

## Priorities

| Priority | Tasks |
| --- | --- |
| P0 | T1 to T4, T6 to T12, T14 |
| P1 | T5, T13 (recordings), T15 |

## Task order

| Task | Needs |
| --- | --- |
| T1 server skeleton | nothing |
| T2 live output and reconnect | T1 |
| T3 player input | T2 |
| T4 see as on the server | T2 |
| T5 opening a recording | T2, T4 |
| T6 frame schema and generated types | nothing |
| T7 shared fixture | T6 |
| T8 console scaffold and store | T6, T7 |
| T9 story column | T8 |
| T10 drawer and numbers tab | T9 |
| T11 see as tab | T10, T4 |
| T12 state tab and grid | T10 |
| T13 recording view and scrubbing | T12, T5 |
| T14 end-to-end flows and CI | T3, T11, T12 |
| T15 docs | T14 |

---

## T1. Server skeleton (ADR 0040)

**Build**

- Dependencies: `fastapi`, `uvicorn`.
- `src/tabletop_gm/server/`: `app.py` builds a FastAPI app with one WebSocket at `/ws` and serves
  `console/dist/` as static files when it exists.
- `uv run gm-console --world thornfield --style simple [--port 8765] [--log-prompts]` (a
  `[project.scripts]` entry) starts one live session through `start_session` and serves it;
  `--log-prompts` is passed to `start_session` and is off by default.
- The host is fixed to `127.0.0.1`; there is no option to change it.
- import-linter: `server` is the top layer beside `pipeline`; a contract forbids every other
  package from importing `tabletop_gm.server`, and `server` joins the sources of the contract
  that forbids importing `tabletop_gm.modules` (ADR 0038).
- On every connection the server sends `connected` with `source: "live"` and `see_as`: true
  when a perspective provider is registered.

**Acceptance**

- A test client connecting to `/ws` receives `connected` first.
- The app's bind address is `127.0.0.1`, checked by a test against the launch configuration.
- Importing `tabletop_gm.server` from `pipeline` fails import-linter, and so does importing
  `tabletop_gm.modules.knowledge` from `server`.
- `--log-prompts` reaches `start_session`; without it, call log lines hold no prompt.

---

## T2. Live output and reconnect (ADR 0040)

**Build**

- `server/live.py`: an observer output (`write`, `run_opened`, `run_closed`) that keeps every
  envelope of the session in memory, in `seq` order, and pushes each to the connected sockets.
- Frames are produced in the worker thread that runs a message; the output hands them to the
  event loop with `call_soon_threadsafe`, so sockets are written only from the loop.
- The session's `Fanout` gets three outputs: trace file, live, and LangSmith when
  `LANGSMITH_TRACING=true`.
- On connect: `connected`, then every envelope so far, then new ones as they happen.

**Acceptance**

- After a scripted message, a second connection receives exactly the frames the first did.
- The frames sent over the socket equal the trace file's lines, in order.
- A connection that drops does not stop the session; the next connection gets everything.
- An output that raises (a failing test output standing in for LangSmith) gives the console one
  `error` frame with `output_failed` naming it, and the session plays on.

---

## T3. Player input (ADR 0040, ADR 0032 amendment)

**Build**

- `pipeline/message.handle_command(session, command, args)`: a developer command with author
  ids, run through the same hooks as `handle_message`, with no agent calls.
- The server reads `player_command` and `player_message` frames and runs them with
  `asyncio.to_thread`, one at a time.
- Errors, as `docs/console/protocol.md` lists them: `busy` (input before `message_done`),
  `bad_frame` (a frame that does not validate), `read_only` (input to a recording).

**Acceptance**

- A `player_command` produces `message_started`, then its `run_started`, `command_result` and
  `run` frames, then `message_done`, all with the message's id.
- Input sent before `message_done` gets `busy`, and nothing runs.
- In freeform, `message_done.player_turn` is `new`; in combat with budget left after a move it is
  `continues` (ADR 0032 amendment).
- A refused command keeps the player's turn: `player_turn` is `continues` and the input opens.
- An exception in a message gives `error` with `crash`, then `message_done`; the server keeps
  running and the next message works.

---

## T4. See as on the server (ADR 0040, ADR 0037)

**Build**

- `server/perception.py`: the `perception` frame model, kept in the server layer so no agent or
  briefing can import it.
- A `see_as` frame rebuilds the `GameState` from the snapshot of the `command_result` at `at`
  (the latest when null), looks up the provider in `PERSPECTIVES`, and answers with its
  `perceive`, `known_facts` and `self_knowledge` for the actor, adding the author ids the models
  exclude (`entity`, `ref`, `location`). The server never imports the knowledge module.
- With no provider registered, `see_as` gets `error` with `not_available`.
- `perception` frames go to the asking socket only; they are never written to the trace file.
- Errors: `unknown_actor`, `unknown_seq`.

**Acceptance**

- In the Thornfield session, `see_as` for the traveler before Odo tells his name shows the
  `trader` handle without a name; at a later `seq` it shows the name.
- A `perception` frame never appears in the trace file.
- A `see_as` with an unknown actor gets `unknown_actor`; with a `seq` that is not a
  `command_result`, `unknown_seq`.
- With a ruleset that does not list `knowledge`, `connected` has `see_as: false` and a `see_as`
  frame gets `not_available`.

---

## T5. Opening a recording (ADR 0040) (P1)

**Build**

- `uv run gm-console --open sessions/<session id>/trace.jsonl` serves that file read-only: no
  live session, `connected` with `source: "recording"` and the path, then the file's frames.
- The first line must be a `hello` whose `protocol` the server supports; otherwise it exits
  with a message naming the version found.
- The ruleset is loaded from the `hello` frame's versions, so `see_as` works on recordings.

**Acceptance**

- Opening the shared fixture sends its frames unchanged after `connected`.
- A file whose `hello` has `protocol: 99` is refused, and the message names 99.
- Any input frame gets `read_only`; `see_as` works.

---

## T6. Frame schema and generated types (ADR 0040)

**Build**

- `schemas/console/frames.json`: JSON Schema for every frame (from `observe/protocol.py` and
  `server/perception.py`), generated as the content schemas are, with a test that fails when the
  committed file is stale.
- `console/src/protocol.ts`, generated from that schema with `json-schema-to-typescript` by
  `npm run types`; `npm run check` fails when the committed file is stale.

**Acceptance**

- Changing a frame model without regenerating fails the Python test.
- Changing the schema without regenerating fails `npm run check`.

---

## T7. Shared fixture (ADR 0040)

**Build**

- `tests/fixtures/console/cave_fight.jsonl`: a Python test runs a scripted Thornfield session,
  from the gate to the goblin's first wound, through `Fanout` with the trace-file output, a fixed
  session id and a fixed clock, and writes it.
- Regenerate it with `uv run pytest tests/console --regen-fixtures`; the normal run checks the
  committed file is current.

**Acceptance**

- Every line validates against `schemas/console/frames.json`.
- The file holds at least one refusal, one combat message with `player_turn: continues`, and a
  `location` resent after a grid change.
- Two runs produce byte-identical files.

---

## T8. Console scaffold and store (ADR 0040)

**Build**

- `console/`: Vite, React, TypeScript, npm; `npm run dev` proxies `/ws` to the server;
  `npm run build` writes `console/dist`.
- `src/store.ts` (Zustand): the session's frames, in `seq` order, and a cursor. Live frames
  append and move the cursor to the end unless the user has scrubbed back.
- `src/socket.ts`: connects to `/ws`, replaces the frames on `connected`, appends after.
- Every view is a pure function of `(frames, cursor)` in `src/views/`.
- Fonts and colours as ADR 0040's look and the wireframes: Newsreader, IBM Plex Mono, IBM Plex
  Sans; paper `#EFE8DA`, ink `#221D18`, drawer `#16181C`, numbers `#F0B04A`.

**Acceptance**

- Loading the fixture into the store and moving the cursor to a `seq` gives the frames up to it.
- A second `connected` replaces the frames rather than appending.
- An unknown frame type is ignored without an error.

---

## T9. Story column (ADR 0040, ADR 0034)

**Build**

- Player lines, narration and GM asides from the frames up to the cursor; only the GM aside is
  italic, set as a margin note. No LangSmith links in the story column.
- The state card: the player character's name and its own numbers from the latest snapshot, and
  the turn from `message_done` ("your turn continues: 15 ft left").
- The input: closed from `message_started` to `message_done`, with "The GM is describing what
  happens…" meanwhile. Text starting with `/` is sent as `player_command`
  (`/attack target=npc.goblin`); other text as `player_message`.

**Acceptance**

- From the fixture, the story view lists items in order with their voice (`player`,
  `narration`, `aside`), and no item carries a number from a resolution or a perception.
- The input is closed between `message_started` and `message_done`.
- `/attack target=npc.goblin` becomes a `player_command` with those arguments.

---

## T10. Drawer and numbers tab (ADR 0040)

**Build**

- The drawer, toggled with `I`; tabs in this order: "see as", numbers, state. During play it
  opens on numbers.
- The run timeline for the message at the cursor: runs nested by `parent_run_id`; a run with
  `run_started` and no `run` yet is open, drawn striped up to a "now" line; LangSmith links on
  closed runs that have a URL.
- Each `command_result`: command, actor, arguments, refusal, the resolution's verdict and labels,
  and the working of roll, difficulty and damage with every term.

**Acceptance**

- From the fixture cut just after a `run_started`, the timeline marks that run open; adding its
  `run` frame closes it with its duration.
- The numbers view lists every working term of a resolution with its value, and the totals.
- A run with `langsmith_url` null shows no link.

---

## T11. See as tab (ADR 0040, ADR 0037)

**Build**

- A character picker and the `perception` reply: here, entities by handle with their author ids,
  known facts and self knowledge. A request is sent for the cursor's `seq`.
- Clicking a character on the grid (T12) opens the drawer on "see as" for that character.
- When `connected` has `see_as: false`, the tab is shown disabled and grid clicks do not open it.
- `perception` frames are kept outside the frame list, so they never reach the story column or a
  recording.

**Acceptance**

- A `perception` reply renders every entity's handle beside its author id.
- Moving the cursor re-requests the perception for the new `seq`.
- The story view's output is unchanged by any `perception` frame.
- With `see_as: false`, the tab is disabled and no `see_as` frame is sent.

---

## T12. State tab and grid (ADR 0040)

**Build**

- The snapshot at the cursor as a collapsible tree.
- A diff between two `seq`s (default: the message's start and the cursor), computed in the
  browser: one row per changed path, before and after.
- The grid in SVG from the latest `location` frame and the snapshot's positions: floor, walls,
  features that block movement or sight, cover squares, and a token per entity; for the "see as"
  character, a line to each entity its perception marks visible.

**Acceptance**

- The diff of the fixture across the goblin's wound lists its `hp` change and nothing else in
  that entity.
- A `location` frame resent after a grid change redraws the grid from the new frame.
- Clicking a token selects that character for "see as".

---

## T13. Recording view and scrubbing (ADR 0040) (P1)

**Build**

- On `connected` with `source: "recording"`: a read-only badge with the file's path, protocol and
  commit, and a scrubber in place of the input.
- The scrubber: message markers, the cursor, and keys: left and right step one frame, shift with
  them one message.
- Every drawer tab follows the cursor.

**Acceptance**

- Stepping one message from the start of `m2` lands on the `message_started` of `m3`.
- At a cursor before a message's `narration`, the story column does not show it.
- A recording never shows the input.

---

## T14. End-to-end flows and CI

**Build**

- Playwright, three flows against the real server on a scripted session: play a command; open
  the drawer and "see as" a character; open the fixture as a recording and scrub.
- CI gains a `console` job: `npm ci`, `npm run check`, `npm run build`, Playwright.
- `CLAUDE.md` lists the console checks with the six.

**Acceptance**

- The three flows pass in CI.
- Breaking the story column's voice classes fails flow 1.

---

## T15. Docs (P1)

**Build**

- `README.md`: how to play in the browser and open a recording, with expected run time and
  result for each command.
- `docs/plan/README.md`: mark M4 done and link the pull request.

---

## Open questions

- **Priorities.** This draft makes recordings (T5, T13) P1, after live play and the three drawer
  tabs. ADR 0040 lists them in the first version; confirm they may slip if time runs short.

## Finishing

- `docs/plan/README.md`: add M4 as ready when this plan is approved.
- Open the M4 pull request after T14 (T15 may follow in it).
