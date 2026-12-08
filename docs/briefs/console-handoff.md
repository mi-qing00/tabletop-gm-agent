# Handoff: the game console (M4), design done

For the next session working on the console. The design is settled; M4 is built only after M3.

## 1. Where things are

| What | Where |
| --- | --- |
| Branch and worktree | `m4-console-design` in `~/projects/tabletop-gm-console` |
| Architecture decision | `docs/adr/0040-game-console.md` (accepted), with amendments to ADR 0006 and 0039 |
| Every frame | `docs/console/protocol.md` (protocol version 1) |
| Task plan | `docs/plan/m4-console.md` (draft, house format, 15 tasks) |
| Wireframes (approved) | https://claude.ai/artifact/D3fV53kUe7QuiGYgafB48V |
| The original brief | `docs/briefs/console-design-brief.md` |

```bash
cd ~/projects/tabletop-gm-console && git log --oneline main..HEAD
```

Takes under a second; lists this branch's design commits.

## 2. Decisions, each with its reason

**Screen and look**
- One screen: story column plus a drawer, toggled with `I`. Reason: play and inspect the same moment.
- Drawer tabs in this order: "see as", numbers, state. It opens on numbers; a grid click opens "see as". Reason: numbers are what play needs most.
- Numbers about others and rolls, and LangSmith links, live only in the drawer. Reason: the story column is the player's view.
- Two materials: paper with Newsreader for the story, a dark drawer in IBM Plex Mono. Only the GM aside is italic. Reason: the look shows fiction versus machinery.
- Build order: live play, then "see as", numbers, state and grid, then recordings. Reason: the owner's priorities.

**Server**
- FastAPI and uvicorn in `src/tabletop_gm/server/`, top layer, `127.0.0.1` only, one session per process. Reason: smallest thing that works.
- The loop runs once per message in `asyncio.to_thread`, and returns when the player must act: either the turn ended (`per_message`) or the controller is waiting (`until_spent`, ADR 0032 amendment). Reason: browsers push; controllers pull.
- On connect, the server re-sends all frames. Reason: a refresh loses nothing.

**Protocol**
- Units are "frames" in an envelope `{type, seq, message_id?, payload}`. Reason: "message" means what the player typed.
- Each `command_result` carries a full snapshot, and the browser computes diffs. Reason: scrubbing and diffs become trivial.
- `location` is sent on entering a location or when its grid changes. Reason: doors change the grid.
- No streamed narration. Reason: replies are forms (ADR 0035).
- `see_as` is a request, with `at` = a frame's `seq`. Reason: a refused command has no command id.
- `run_started` and `run` are both sent and recorded. Reason: the timeline shows work in progress.
- Reactions carry no snapshot of their own. Reason: the engine merges them into the outer result.
- A `connected` frame comes first and is never recorded. Reason: it says live or recording.
- Input is closed until `message_done`, otherwise `busy`. Reason: one message at a time.
- `perception` includes author ids but feeds only the inspector, never the story column or an agent. Reason: this is a developer view.

**Recordings and ids**
- The trace file is the stream of frames, `sessions/<session id>/trace.jsonl`, with `hello` as its header. Reason: one writer; live and recordings share a path. This amends ADR 0039.
- The session id is a random UUID, used everywhere. LangSmith run ids are `uuid5(session id, key)`. Reason: every run's URL is known without a search.
- `observe/clock.py` is the second sanctioned file for the clock. Reason: timings need a clock that the engine cannot reach. This amends ADR 0006.

**Observer and hooks** (all nine accepted)
1. `Fanout` is the one real observer and numbers every frame. Reason: the trace file and the live stream always agree.
2. Outputs have `write`, `run_opened` and `run_closed`. Reason: LangSmith needs inputs and outputs that frames don't carry.
3. Prompts and replies go to LangSmith only, never into frames; `--log-prompts` (off by default) also writes prompts into the call log. Reason: small trace files, with prompts available on request.
4. `emit` returns `seq`. Reason: a command run links to its result.
5. A failing output is switched off and one `error` frame with `output_failed` is emitted. Reason: telemetry never breaks play, and the console shows the failure.
6. `pipeline/session.py` with `start_session`. Reason: the terminal player and the server start play the same way.
7. `Engine.begin` gets no run. Reason: a trace is one message.
8. The narrator's run sits inside the workflow run. The fast-path parser gets no run, but its commands get `tool` runs and the narrator its `llm` run. Reason: a run means a model call or an engine call.
9. `handle_command` is built in M4. Reason: only the console needs developer input.

**Perspectives:** `ruleset/perspective.py` defines a `PerspectiveProvider` and the `PERSPECTIVES` registry; the knowledge module registers one; the server and briefings look it up. With none registered, "see as" is disabled. Reason: ADR 0038 forbids importing modules.

**Front end and tests:** Vite, React, TypeScript and npm in `console/`. Types are generated from Pydantic via JSON Schema. Zustand holds frames plus a cursor. The grid is React SVG. Tests are Vitest plus three Playwright flows over one shared fixture. Reason: logic tests stay fast, and one fixture keeps both sides honest.

## 3. Still open

- **Priorities:** may recordings (T5, T13) slip to P1? The question is asked in the plan and not yet answered.
- **To confirm:** moving `Perception` and the other query models from `modules/knowledge/queries.py` into `ruleset/perspective.py`.
- **`docs/plan/m3-agents.md`** (the owner reworks it) needs:
  - an observer task: frame models, `clock.py`, `Fanout` with an injectable clock and session id, the trace-file and LangSmith outputs;
  - `pipeline/session.py` and `--log-prompts`;
  - the perspective provider;
  - hooks woven into T5 (agent calls), T8 (message and workflow) and T10 (narration, asides).

**M4 waits on M3:** M3 merged, with the observer (`protocol.py`, `clock.py`, `Fanout`, trace file), `session.py`, hooks 1 to 9, message ids `m<n>`, and the perspective provider registered by knowledge.

## 4. House rules

- Consult before deciding: give 2 or 3 options with one recommendation, then wait.
- No em dashes, anywhere.
- Every code block has a language tag (`text` for diagrams and trees).
- State the expected run time and result for any command you give.
- Commit only inside your own worktree, on its branch; never in `~/projects/tabletop-gm-agent`.
- The six checks in `CLAUDE.md` pass before any commit that touches code.
