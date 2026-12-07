# 0039. Observability: LangSmith traces and a live game console

- Status: accepted
- Date: 2026-12-07

## Context

Once agents are in the loop, most bugs are "the model saw the wrong thing" or "it chose oddly",
which are invisible without seeing what each agent was given and returned. The event log, the call
log (ADR 0036) and the transcript hold the raw data, but nothing records how a message's agent
calls, commands and events nest in time. We also want to move to LangGraph later (ADR 0019), and a
live view makes development and the presentation much clearer.

## Decision

**Traces.** Each player message is one trace: the route and workflow are child runs, each agent
call is an `llm` run (role, prompt version, model, tokens, latency, retries), and each engine
command is a `tool` run with its events summarised. Session, message and command ids ride in the
metadata, so any trace links to the same moment everywhere else.

**One `Observer` interface, three outputs**, each switched on or off:

| Output | For |
| --- | --- |
| **LangSmith** (`langsmith` SDK, traced without LangChain) | message timelines, agent call inspection, token, latency and cost metrics, comparing prompt versions with datasets and experiments (M5) |
| **trace files** (JSON lines per session, beside the call log and event log) | offline debugging; our own console's replay |
| **live stream** (WebSocket from a local server) | the React console during play |

- The observer lives in `observe/` and is called only from the pipeline and agents layers. The
  engine never knows about it; telemetry is a side output that nothing in the game reads, so
  determinism (ADR 0006) and exact replay (ADR 0036) are untouched.
- The default observer does nothing. Tests and CI never send traces: LangSmith tracing is on only
  when `LANGSMITH_TRACING=true`, with the key in `.env`.
- LangSmith is the native tracer for LangGraph, so a later move to LangGraph keeps tracing.
- Prompts and replies sent to LangSmith leave the machine; briefings must stay free of anything
  that should not.
- Secrets never enter telemetry: the model and LangSmith keys and provider credentials are
  excluded by construction, with a test.
- The live stream's server binds to localhost only.

**The React console** covers what LangSmith cannot, because it knows the game. Views, in
priority order:

- "see as": the world from any character's perspective (handles, known facts; ADR 0037);
- commands and events with the real numbers behind labels (DCs, rolls, modifiers);
- state inspector, grid and diff per message;
- replay and scrub through a recorded session;
- live view during play.

It is also the **M4 game client**: play in the browser with inspector panels beside the story. A
small local server runs the game and pushes to it over a WebSocket. The terminal player stays as
a developer tool.

**When.** M3: the observer with the LangSmith and trace-file outputs. M4: the local server, the
live stream and the React console.

## Consequences

- Generic LLM tracing is not rebuilt; the console only builds game-specific views.
- The free LangSmith plan's monthly trace allowance covers development (one trace per message).
- One front end serves both play and inspection.
- The trace shape follows OpenTelemetry conventions, so another backend stays possible.

## Amendment (2026-12-07): trace files hold the console's frames (ADR 0040)

- A **trace file is the stream of frames** the live console receives, one per line, in
  `sessions/<session id>/trace.jsonl`; its first line is the `hello` frame, with the protocol
  version.
  Runs keep their OpenTelemetry shape inside `run` frames. One writer, one file.
- The observer has two methods, `run` and `emit`; its frame models live in `observe/protocol.py`.
- LangSmith run ids are `uuid5(session UUID, our id)`, so every run's URL is known without a
  search.
