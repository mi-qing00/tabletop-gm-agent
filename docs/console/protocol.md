# The console protocol

Every frame between the console's server and the browser, and what a trace file holds. The
decisions behind it are in ADR 0040; terms are as `docs/glossary.md` defines them.

**Protocol version: 1.**

## Conventions

- **Frame:** one JSON object on the WebSocket, or one line of a trace file. Every frame has the
  envelope below; the frame models live in `src/tabletop_gm/observe/protocol.py`, and the
  TypeScript types are generated from them.
- **Names:** frame types and fields are `snake_case`.
- **Ids:**

  | Id | Form | Assigned by |
  | --- | --- | --- |
  | session id | a random UUID, as a string | `observe/clock.new_session_uuid()` at session start |
  | message id | `m1`, `m2`, ... per session | the pipeline, when a player message arrives |
  | command id | `c7` | the engine's transaction; a refused command has none |
  | event id | `e42` | the engine |
  | call id | as the call log (ADR 0036) | the agents layer |
  | run id | `uuid5(session id, run key)`; keys under `run` | the observer |
  | entity id | author ids (`npc.odo`) | content; the console may show them, agents never see them |

- **Times:** ISO 8601 in UTC with milliseconds (`2026-12-07T20:15:03.120Z`), from
  `observe/clock.now()`. Only `run` frames carry times.
- **Squares:** `[x, y]` in feet from the location's corner, multiples of 5 (ADR 0028).
- **State:** `GameState` serialised with Pydantic's JSON mode (`model_dump(mode="json")`):
  tuples and sets become lists, points become `[x, y]`.

## The envelope

```json
{"type": "command_result", "seq": 14, "message_id": "m3", "payload": {}}
```

| Field | Type | Meaning |
| --- | --- | --- |
| `type` | string | one of the frame types below |
| `seq` | integer | server frames only: 1, 2, 3, ... per session, no gaps; the browser's cursor is a `seq` |
| `message_id` | string or null | the player message this frame belongs to; null outside a message |
| `payload` | object | the type's fields, below |

Browser frames have `type` and `payload` only.

## Connection and order

**On every connection** the server sends `connected`, then every frame of the session so far in
`seq` order, then new frames as they happen. A browser refresh therefore rebuilds the same view.

**A live session** begins:

```text
hello                     seq 1, also the trace file's first line
location                  the player's location
command_result            Engine.begin; message_id null, command_id null
```

**A message** is a run of frames sharing one `message_id`:

```text
message_started           always first
  location                when the player's location or its grid changes
  command_result          one per engine call: execute, end_turn
  run_started             when a run opens
  run                     when that run closes, with its results
  narration | gm_aside    M3; at most one of each
  error                   if something failed
message_done              always last, exactly once, even after an error
```

- Frames inside a message come in the order they happen. A run sends `run_started` when it
  opens and `run` when it closes, so a parent's `run_started` precedes its children's and its
  `run` follows theirs. The browser nests runs by `parent_run_id`, and shows a run with
  `run_started` but no `run` yet as **in progress**.
- Every `run_started` gets its `run` before `message_done`: the observer closes runs in a
  context manager, so a run closes with `status: "error"` even when an exception ends it.
- The server accepts the next `player_command` or `player_message` only after `message_done`;
  one sent earlier gets `error` with code `busy`.
- `perception` and errors about a browser frame have `message_id` null and are **not** written to
  the trace file; nor is `connected`.

## Browser to server

### `player_command`

Runs one command for the player character, as the input before M3 has an interpreter. It is a
developer input: arguments are author ids.

| Field | Type | Meaning |
| --- | --- | --- |
| `command` | string | the command's name, e.g. `attack` |
| `args` | object of strings | its arguments besides the actor, e.g. `{"target": "npc.goblin_2"}` |

### `player_message`

The player's words, for the interpreter or the fast path (M3). Before M3 the server answers
`error` with code `not_available`.

| Field | Type | Meaning |
| --- | --- | --- |
| `text` | string | what the player typed |

### `see_as`

Asks for one character's perspective at one point of the session.

| Field | Type | Meaning |
| --- | --- | --- |
| `actor` | string | the character's entity id |
| `at` | integer or null | the `seq` of a `command_result` frame, whose snapshot is used; null for the latest |

Works the same in a recording. The server answers through the perspective provider (ADR 0040);
when none is registered, `connected` has `see_as: false` and the request gets `not_available`.

## Server to browser

### `connected`

First frame on every connection; never in a trace file.

| Field | Type | Meaning |
| --- | --- | --- |
| `source` | `"live"` or `"recording"` | in a recording, input is closed |
| `path` | string or null | the trace file, for a recording |
| `see_as` | boolean | false when no perspective provider is registered (ADR 0040); the console disables the tab |

### `hello`

The session's identity; `seq` 1 and the trace file's header.

| Field | Type | Meaning |
| --- | --- | --- |
| `protocol` | integer | the protocol version, here 1 |
| `session` | string | the session id |
| `versions` | object | `ruleset`, `world`, `prompts`, as events carry them (`core/events.py`) |
| `git_commit` | string or null | the commit the server ran from; null if unknown |
| `player` | string | the player character's entity id |
| `style` | string or null | the narration style (ADR 0035); null before M3 |
| `started_at` | string | the session's start time |

### `location`

A location's grid (`core/space/grid.py`). Sent when the player enters a location and whenever
that location's grid changes (a door opening changes what blocks movement).

| Field | Type | Meaning |
| --- | --- | --- |
| `location` | string | the location's entity id |
| `bounds` | `[x, y, width, depth]` | in feet |
| `floor` | list of squares | every square inside the location; the rest is wall |
| `movement_blocked` | list of squares | floor squares a feature blocks movement on |
| `sight_blocked` | list of squares | floor squares a feature blocks sight on |
| `cover` | list of `{square, cover}` | the cover label (`half`, `three_quarters`) on each covered square |

Entities' positions are in the snapshots, not here.

### `message_started`

| Field | Type | Meaning |
| --- | --- | --- |
| `input` | `{kind, text?, command?, args?}` | what arrived: `kind` is `message` (with `text`) or `command` (with `command`, `args`) |

### `command_result`

One call into the engine (`CommandResult`, `engine.py`), with its full snapshot.

| Field | Type | Meaning |
| --- | --- | --- |
| `call` | `"begin"`, `"execute"` or `"end_turn"` | which engine entry point ran |
| `command_id` | string or null | the events' command id; null on a refusal and for `begin` |
| `actor` | string or null | who acted; null for `begin` and `end_turn` |
| `command` | string or null | the command's name, for `execute` |
| `args` | object of strings | its arguments, for `execute` |
| `decided_by` | string or null | the behaviour that chose it, if one did (`CommandResult.decided_by`) |
| `refusal` | object or null | `reason`, `message`, `constraint`, `details` (`effects/base.py`) |
| `events` | list | every event, as `core/events.py` serialises it |
| `resolutions` | list | every resolution with its `working`: roll and difficulty totals with their terms, damage (`core/resolution.py`) |
| `reactions` | list | the scripted reactions played after it, each with the fields above except `state` and `reactions` |
| `turn` | object or null | `actor`, `mode`, `round`, `feet_left`, `actions_left` (`TurnView`) |
| `state` | object | the snapshot after this call, reactions included |

- The snapshot is the state **after** the call and its reactions; the browser diffs two
  snapshots for the state tab. Reactions carry no snapshot of their own in version 1.
- `working` is where the numbers behind labels live: each `Total` has a `value` and its
  `working` lines (`term`, `value`), for the roll and for the difficulty.

### `run_started`

A run of the trace (ADR 0039) has opened. It lets the live timeline show work in progress, such
as an agent call still waiting for its model.

| Field | Type | Meaning |
| --- | --- | --- |
| `run_id` | string | `uuid5(session id, run key)` |
| `parent_run_id` | string or null | null for a message's root run |
| `run_type` | `"chain"`, `"llm"` or `"tool"` | as in LangSmith |
| `name` | string | `message`, `workflow`, the agent's role, or the command's name |
| `start` | string | the time it opened |

### `run`

The same run, closed, with everything known at the end. It repeats the `run_started` fields, so
a `run` frame can be read on its own.

| Field | Type | Meaning |
| --- | --- | --- |
| `run_id`, `parent_run_id`, `run_type`, `name`, `start` | | as in `run_started` |
| `end` | string | the time it closed |
| `status` | `"ok"` or `"error"` | `error` when an exception closed it |
| `langsmith_url` | string or null | null when LangSmith tracing is off |
| `data` | object | by run type, below |

| Run | Run key | `data` |
| --- | --- | --- |
| message (`chain`) | the message id | `input` |
| workflow (`chain`) | `<message id>/workflow` | `route`, `steps` |
| agent call (`llm`) | the call id | `role`, `prompt_version`, `provider`, `model`, `tokens_in`, `tokens_out`, `latency_ms`, `attempts`, `valid`, `call_id` |
| command (`tool`) | `<message id>/call<n>`, `n` counting engine calls in the message from 1 | `command_result_seq`, `refusal_reason` |

A run's id must be known when it opens, before its `command_result` frame exists, so the command
run's key counts engine calls within the message instead of using a `seq`. A refused command,
which has no command id, still gets a stable run id; the closing `run` links to its result
through `command_result_seq`.

### `narration` (M3)

| Field | Type | Meaning |
| --- | --- | --- |
| `text` | string | the narrator's text, in the fiction |
| `style` | string | the style it was written in |

### `gm_aside` (M3)

| Field | Type | Meaning |
| --- | --- | --- |
| `text` | string | the GM speaking outside the fiction (ADR 0034) |
| `reason` | `"clarify"`, `"question"`, `"meta"` or `"unreadable"` | why the GM spoke |

### `message_done`

| Field | Type | Meaning |
| --- | --- | --- |
| `turn` | object or null | whose turn it is now (`TurnView`) |
| `player_turn` | `"new"` or `"continues"` | `new`: the player's turn ended and came round again; `continues`: the controller is waiting with budget left (ADR 0032 amendment) |
| `stopped` | object or null | M3: `reason` (`refused`, `stopped_short`, `mode_changed`, `unmatched`) and `steps_left`, when steps stopped early |

### `perception`

The answer to `see_as`: what `perceive`, `known_facts` and `self_knowledge`
(`modules/knowledge/queries.py`) return for the actor at that snapshot.

| Field | Type | Meaning |
| --- | --- | --- |
| `actor` | string | the character |
| `at` | integer | the `seq` used |
| `here` | object or null | `name`, `facts`, `exits`, and the `location` id |
| `entities` | list | each `Perceived`: `handle`, `noun`, `name`, `facts`, `disclosed`, `visible`, `distance`, `health`, `attitude`, and the `entity` id |
| `known_facts` | list | each `Known`: `about`, `text`, `attribute`, `value`, and the `ref` |
| `self_knowledge` | list | each `Own`: `text`, `attribute`, `value`, `reveal`, and the `ref` |

The query models exclude author ids (`entity`, `ref`, `location`) so that agents never see them.
The frame **includes** them, because the console is a developer view and needs them to link a
handle to its entity in the snapshot.

**`perception` frames feed the inspector only.** The story column never renders them, and no
agent or briefing ever reads them: briefings call the knowledge queries directly (ADR 0035), whose
models keep the author ids out.

### `error`

| Field | Type | Meaning |
| --- | --- | --- |
| `code` | string | below |
| `text` | string | a sentence for the developer |

| Code | When | In a message? |
| --- | --- | --- |
| `busy` | input arrived before `message_done` | no |
| `bad_frame` | a browser frame did not validate | no |
| `not_available` | `player_message` before M3, or `see_as` with no perspective provider | no |
| `read_only` | input while a recording is open | no |
| `unknown_actor`, `unknown_seq` | a `see_as` names no character, or no `command_result` | no |
| `agent_failed` | `AgentFailed` after its retry (ADR 0035); the narrator's in-fiction failure follows | yes |
| `crash` | an unexpected exception; the message ends | yes |
| `output_failed` | an observer output raised and was switched off for the session; `text` names it | either |

## Trace files

- `sessions/<session id>/trace.jsonl`, beside the event log and the call log; one frame per line,
  exactly as sent, in `seq` order, `run_started` and `run` both included.
- The first line is `hello`. `connected`, `perception` and errors about browser frames are not
  written.
- The trace-file output writes each frame when it is emitted, so a crashed session still leaves
  a readable file up to the crash.

## Versioning

- `protocol` is an integer, bumped when a change would make an existing console misread a frame:
  a type or field removed, renamed or given a new meaning.
- Adding an optional field or a new frame type does not bump it; the console ignores types it
  does not know.
- The console refuses a recording whose `protocol` it does not support, saying which version it
  found, rather than showing it wrongly.
