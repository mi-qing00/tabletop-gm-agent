# M3: Agents (the authored-command workflow)

Play the game from typed English. The interpreter turns the player's words into commands, the
engine runs them, triggered GM characters answer in character, and the narrator portrays the
result, through the role pipeline (ADR 0034), with prompts built from versioned instructions and
perspective briefings (ADR 0035, ADR 0037), every model call logged for replay (ADR 0036), and
every message traced (ADR 0039, ADR 0040). Unauthored actions (adjudicator, director) are M3b.

**Done when** the v5 adventure can be played in the terminal from typed English with a real
model; the same session replays from its call log with identical events and no model call; its
trace file passes the protocol's order rules; and with LangSmith on, each message is one trace.

**Out of scope:** the adjudicator and director (M3b) and their one-call experiment; the console,
its server, live output and `handle_command` (M4); suggested options; clocks; generated story
outlines; read-only lookup tools; saves and resuming (M4); M2.5 T9 and T11.

## Ground rules

- Branch: `m3-agents` from `main`, after the console's docs (ADR 0040 accepted,
  `docs/console/protocol.md`) are merged to `main`. ADR 0040's hook list is binding.
- One commit per task, prefixed with its id. All checks in `CLAUDE.md` pass after every task.
- **No test or CI job calls a real provider or LangSmith.** Tests use `FakeModel` (scripted
  replies) or `RecordedModel` (a call log). Real-model runs are manual (T17, T18).
- Keys live only in `.env` (gitignored): `ZHIPU_API_KEY`, `LANGSMITH_API_KEY`. Never commit,
  print or log them; the secrets tests cover every file a session writes.
- Use the terms in `docs/glossary.md`; new terms get entries.
- Every refusal and every agent failure has a reason code and a test.
- **Review stop after T10.** Report with the briefing snapshots and size report before any prompt
  is written (T11 onward).
- If this plan is unclear or conflicts with an ADR, stop and ask. Do not choose.

## Layers

From top to bottom, updating import-linter and rule 1 in `CLAUDE.md`:

```text
pipeline      turn loop, session, workflows, controllers
agents        roles, prompt builder, model clients, call log
briefing      renders perspectives into briefing blocks (replaces the empty context/)
engine | behaviours
modules       ...
```

- `observe/` is imported by `pipeline` and `agents` only; the engine never imports it.
- `ruleset/perspective.py` holds the perspective-provider interface and its registry, so `briefing`
  and (in M4) the server use knowledge without importing a module.

## Priorities

| Priority | Tasks |
| --- | --- |
| P0 | T1 to T17, including T10a |
| P1 | T18 evaluation set |
| P2 | T19 latency and cost report |

## Task order

| Task | Needs |
| --- | --- |
| T1 delegation lint | nothing |
| T2 player turns by mode | nothing |
| T3 clock and session | T2 |
| T4 frames, observer, trace file | T3 |
| T5 transcript | T3 |
| T6 perspective provider | nothing |
| T7 model clients, roles, call log | T4 |
| T8 LangSmith output and recorded replay | T7 |
| T9 prompt builder | T7 |
| T10 briefing renderers and snapshots | T5, T6, T9 |
| **review stop** | |
| T10a briefing review fixes | T10 |
| T11 persona cards | T10a |
| T12 interpreter and routes | T10 |
| T13 fast path | T6 |
| T14 message handling and workflows | T12, T13 |
| T15 roleplay agent | T11, T14 |
| T16 narrator, styles and asides | T14, T15 |
| T17 terminal play | T16 |
| T18 evaluation set | T17 |
| T19 latency and cost report | T17 |

---

## T1. Delegation lint (ADR 0026 amendment)

**Build**

- Procedures declare whether they delegate (hand back resolutions instead of one of their own,
  as `inspect` does). Lint reports a `resolve` node with `on_success` or `on_failure` branches on
  a delegating procedure, naming the command file.

**Acceptance**

- An `inspect` command file with an `on_success` branch fails lint, naming the file.

---

## T2. Player turns by mode (ADR 0032 amendment)

**Build**

- `modes.yaml` gains `player_turn: per_message | until_spent` (`freeform`: `per_message`;
  `combat`: `until_spent`); the loader checks the value.
- A controller may answer **waiting** as well as a command or nothing more.
- `pipeline/loop.run` returns when the player's controller is waiting. With `per_message`, a
  player controller with no more input ends the turn; with `until_spent`, it waits, and the turn
  ends only on `end_turn` or when the budget is spent.
- The loop's result says whether the player's turn is `new` or `continues`.

**Acceptance**

- In freeform, a message of one command ends the player's turn and triggered reactions follow.
- In combat, a message that only moves leaves the turn current with the action unspent; the next
  message's attack spends it.
- A refused command never ends a player's turn in either mode.

---

## T3. Clock and session (ADR 0006 amendment, ADR 0040)

**Build**

- `observe/clock.py`: `now()` and `new_session_uuid()`. The determinism test's allowlist names
  `core/dice.py` and `observe/clock.py` only.
- `pipeline/session.py`: a `Session` (id, state, dice, observer, message counter, last grid
  sent, narration style, `log_prompts`) and `start_session(world, style, observer, log_prompts)`,
  which loads the world, runs `Engine.begin`, creates `sessions/<session id>/` (gitignored) and
  writes the event log there. Hook 1 (ADR 0040): `hello`, `location`, the `begin` command result;
  no run.
- Message ids `m1`, `m2`, ... come from the session.

**Acceptance**

- Two sessions get different ids; a session with an injected clock and id is byte-identical
  across runs.
- Every command a message runs records that message's id.

---

## T4. Frames, observer and the trace file (ADR 0039, ADR 0040)

**Build**

- `observe/protocol.py`: the frame models of `docs/console/protocol.md` (version 1), and their
  JSON Schema exported with the others.
- `observe/observer.py`: the `Observer` protocol (`run`, `emit`), `NullObserver` (the default)
  and `Fanout` exactly as ADR 0040 specifies: it numbers `seq`, fills `message_id`, computes run
  ids (`uuid5(session id, key)`), tracks open runs, takes an injectable clock, and switches off a
  failing output with one `error` frame (`output_failed`).
- `observe/trace_file.py`: writes envelopes to `sessions/<id>/trace.jsonl`.
- `pipeline/loop.run` takes the observer (default `NullObserver`): hook 5.

**Acceptance**

- A scripted session through `Fanout` and the trace-file output passes every frame order rule in
  the protocol spec.
- An output that raises is switched off and one `output_failed` frame follows; play continues.
- The trace file never contains a key (secrets test).

---

## T5. Transcript (ADR 0034)

**Build**

- `pipeline/transcript.py`: one entry per message: message id, player text, route, steps,
  why steps stopped, NPC lines (speaker, words), GM asides, narration. Saved as
  `sessions/<id>/transcript.jsonl`; independent of the observer.
- `TranscriptView(actor)`: only the entries the actor witnessed (it was in the location, or the
  words were addressed to it).

**Acceptance**

- After the v5 scenario, the transcript has one entry per message in order.
- The goblin's view holds nothing said in the square.

---

## T6. Perspective provider (ADR 0040)

**Build**

- `ruleset/perspective.py` (ADR 0040; in `ruleset` because `perceive` takes a `Translator`,
  and every caller sits above `ruleset`): the `PerspectiveProvider` interface (`perceive`, `known_facts`,
  `self_knowledge`) and the `PERSPECTIVES` registry.
- The knowledge module registers its queries as the provider.
- With no provider registered, a fallback gives plain sight (`visible_from`): nouns, distance
  and health labels, no facts.

**Acceptance**

- `briefing` code gets knowledge through the registry; import-linter shows no import of
  `modules` from `briefing`.
- A ruleset without `knowledge` still produces perspectives, from sight alone.

---

## T7. Model clients, roles and the call log (ADR 0034 to 0036)

**Build**

- `agents/model.py`: keep `ModelClient` and `FakeModel`; add `reply_form(messages, form)`, asking
  for structured output through the provider's function-calling schema and returning the parsed
  form; one OpenAI-compatible client (Zhipu GLM) with timeout, one retry on a transport error and
  token counts.
- `content/agents/roles.yaml`: per role `provider`, `model`, `temperature`, `max_tokens` and the
  instruction blocks' `version`. An unknown provider or role fails at load, naming the file.
- `agents/call.py`: `call_role(...)`, the one function that calls `reply_form`, validates (one
  retry with the error), and writes the call log line (ADR 0036 fields; the prompt too with
  `log_prompts`). Hook 4: `run(llm, role, call_id)` with `set(data, inputs, outputs)`.
- `AgentFailed` after the retry.

**Acceptance**

- A malformed scripted reply is retried once; a second failure raises `AgentFailed`.
- The real client is tested against a local stub HTTP server.
- The call log never contains a key, with or without `log_prompts`.

---

## T8. LangSmith output and recorded replay (ADR 0036, ADR 0039)

**Build**

- `observe/langsmith.py`: an output creating and closing runs with our run ids, inputs and
  outputs; active only with `LANGSMITH_TRACING=true`; links (`langsmith_url`) on `run` frames.
- `RecordedModel`: replays a call log in order; reports a changed briefing hash as a warning.

**Acceptance**

- With a fake LangSmith client, a message produces one trace with nested runs whose ids match
  the frames.
- Recording a scripted session and replaying it with `RecordedModel` gives identical events and
  narrations.

---

## T9. Prompt builder (ADR 0013, ADR 0035)

**Build**

- **Instruction blocks:** Markdown under `content/agents/prompts/<role>/<version>/`; the system
  message is their concatenation, byte-identical for every call of a role and version.
- **Briefing blocks:** renderers registered by name in `briefing/`, each with a token budget
  (characters divided by 4) and two renderings, `structured` and `prose`; a role's YAML lists
  its blocks in order with toggles and its rendering. **Over budget only warns**: it is recorded
  with the call and in the size report; nothing is cut yet.
- The user message holds the briefing blocks, then the input, then an optional one-line form
  reminder.

**Acceptance**

- Two calls of a role and version have identical system messages.
- Switching a block off in YAML removes it.
- A block over budget is reported, not cut.

---

## T10. Briefing renderers and snapshots (ADR 0035 amendment, ADR 0037)

**Build** renderers in `briefing/`, all from the perspective provider, using handles, never
author ids or mechanics numbers:

| Block | For | Contents |
| --- | --- | --- |
| `player_words` | interpreter | the player's message |
| `last_narration` | interpreter, roleplay | the most recent narration the actor witnessed |
| `here` | all | the `here` record: place, its known facts, exits by what is known of them |
| `in_view` | all | `perceive`: handle, noun or name, known facts, live labels |
| `known_elsewhere` | interpreter, roleplay | `known_facts` |
| `self` | interpreter, roleplay | the actor's state card; disclosed story numbers only |
| `self_knowledge` | roleplay | the character's own facts, secrets included |
| `catalogue` | interpreter, roleplay | commands it may use: name, what it does, how to fill each parameter; never targets |
| `choice_labels` | interpreter | label sets it may choose from |
| `persona` | roleplay | the persona card (T11) |
| `reacting_to` | roleplay | the trigger and what caused it, in prose |
| `recent` | all | `TranscriptView` entries |
| `results` | narrator | what this message changed, as labels; refusals with reasons; NPC lines verbatim; steps not run and why |

- `python -m tabletop_gm.briefings --scenario v5 --at <moments>` renders every role's briefing
  at chosen moments (in the square, at Odo, at the gate, entering the cave, mid-combat) to
  `test-results/briefings/<moment>/<role>.md`, with `size_report.md` (tokens per block, per role,
  per moment). A stress location (10 characters, 15 items) is included.

**Acceptance**

- No rendered briefing contains an author id or a mechanics number (HP, AC, DC, modifier, roll);
  disclosed story numbers (coins, a told price) may appear.
- The goblin hidden behind the pillar is not in the traveler's `in_view`.
- Before Odo tells the price, no briefing for the traveler contains it.

**Review stop:** commit, then report with the snapshots and the size report.

---

## T10a. Briefing review fixes

From the review of the T10 snapshots.

**Build**

- **Catalogues by relevance, not by cutting.** Commands gain `for: player | gm | any` (default
  `any`; `refuse` and `flee` are `gm`) and an optional `modes:` list (`dash`, `end_turn`:
  `[combat]`). A catalogue lists only the commands the actor may use in the current mode. No
  targets are pre-filled (ADR 0035 amendment).
- **Choice labels per role:** a role's YAML names the label sets it may choose; the interpreter
  gets `circumstance` only (attitude and difficulty belong to M3b's roles).
- **`in_view` cut rule:** characters first, then items and features, nearest first; entities
  with the same noun and no distinguishing known facts share one line (`basket, basket_2,
  basket_3: a basket, near`); if still over budget, far items with nothing known collapse to one
  line that keeps their handles (`also far: lantern_3, rope_3, bucket_3, sack_3`). Characters are
  never collapsed.
- **The actor's own carried items** appear only in `self`, not in its `in_view`.
- **One way to name things:** a single function gives how an actor refers to an entity or place
  (known name, else noun or handle), used by `here`, exits, `in_view` and `known_elsewhere`, so a
  place known by name is named the same everywhere.
- **What a character reacts to names its cause:** a trigger records the event that caused it;
  `reacting_to` describes that event in story terms, including a refused attempt and its reason
  ("The traveler asked to buy your sword without knowing its price").
- **Fact handles:** every fact or disclosed attribute shown in a briefing carries a short handle
  (`sword.price`, `lair`) that an agent can pass as `tell`'s `fact`; `resolve_fact_handle` maps it
  back, refusing one the teller does not know.
- **Self-knowledge grouped:** "How others see you" (sight facts), "What you know" and "Your
  secrets" (`never` facts), instead of one mixed list.
- Rename the glossary's "briefing snapshot" to **briefing sample**, to keep "snapshot" for a
  full state.
- Add the LangSmith SDK as an optional dependency (`tracing` extra).
- Regenerate the samples and the size report.

**Acceptance**

- The traveler's catalogue in freeform lists neither `refuse`, `flee`, `dash` nor `end_turn`, and is
  under budget at every moment.
- The stress room's `in_view` is under budget for every role, and every entity's handle still
  appears.
- At the odo moment, Odo's `reacting_to` names the refused buy and the unknown price, and his
  briefing offers `sword.price` as a fact handle.
- A place whose name the traveler knows is named the same in `here`, exits and `known_elsewhere`.

---

## T11. Persona cards

**Build**

- A core field `persona` (a path such as `personas/odo.md`), required by lint for characters
  run by `gm_agent`.
- Persona cards: Markdown with fixed sections (Who, Voice, Wants, Fears, Relationships). No
  secrets: those are facts with `reveal: never`, reaching the character through
  `self_knowledge`. Lint checks the sections.
- Odo's card.

**Acceptance**

- A `gm_agent` character without a persona fails lint; a card missing a section fails lint.

---

## T12. Interpreter and routes (ADR 0034, ADR 0035 amendment)

**Build**

- The interpreter role: instruction blocks (principles, the input conventions as optional hints,
  three examples) and its blocks in structured rendering.
- Its form: `route` (`action`, `question`, `meta`, `clarify`); for `action`, ordered `steps`, each a
  catalogue command with arguments as **handles** and label choices, or `unmatched` with the
  player's words; for `clarify`, one question.
- Validation: commands from its catalogue, handles that `resolve_handle` accepts, labels from
  their sets; one retry with the error.
- Routes are registered workflows (`pipeline/routes.py`). A `clarify` reply is emitted as a GM
  aside (`reason: clarify`, hook 7) with no narrator call.

**Acceptance** (scripted replies):

- An unknown handle triggers one retry; a second failure is `AgentFailed`.
- A `clarify` reply runs nothing and produces one `gm_aside`.
- An unmatched step is refused with `not_supported_yet`.

---

## T13. Fast path (ADR 0034)

**Build**

- `pipeline/fast_path.py`: verb synonyms in command files, targets matched against the
  player's handles, nouns, known names and exits; an optional leading `/`. It matches only when
  exactly one reading fits; otherwise the interpreter runs. No run is opened for the parser.

**Acceptance**

- "go east", "/attack goblin" and "buy the sword" match when unambiguous.
- With two goblins in view, "attack goblin" goes to the interpreter.
- Speech in quotes never matches.

---

## T14. Message handling and workflows (ADR 0034, ADR 0040)

**Build**

- `pipeline/message.handle_message(session, text)`: hooks 2, 3, 8 and 9. The fast path or the
  interpreter picks the route; the route's workflow runs; the loop runs until the player must
  act again (T2); the transcript entry is written.
- The `action` workflow executes steps in order and stops at the first refusal or interruption
  (`refused`, `stopped_short`, `mode_changed`, `unmatched`), keeping the steps not run.
- `question` goes to the narrator in aside mode (T16); `meta` handles settings such as the
  narration style.
- `talk` carries the player's words.

**Acceptance**

- Two steps whose first move stops short: the second does not run and is returned with
  `stopped_short`.
- `message_done` carries the turn, `player_turn` and `stopped`.
- An exception still produces `error`, closes open runs with `status: "error"` and ends with
  `message_done`.

---

## T15. Roleplay agent (ADR 0033, ADR 0035 amendment)

**Build**

- `agents/roleplay.py`: an `AgentController` registered as `gm_agent`, replacing the stub. Its
  briefing is prose: `persona`, `self_knowledge`, `here`, `in_view`, `known_elsewhere`,
  `reacting_to`, `catalogue` (its menu), `recent`.
- Its form: a command from its catalogue with handles, or none; and an optional spoken `line`,
  recorded in the transcript for the narrator to quote verbatim.

**Acceptance** (scripted replies):

- A command off Odo's menu is invalid and retried.
- Odo's briefing never contains the goblin's persona or facts Odo does not know.
- When the traveler asks to buy without knowing the price, Odo's scripted reply `tell` (price)
  plays and the next `buy` succeeds.

---

## T16. Narrator, styles and asides (ADR 0034, ADR 0035)

**Build**

- The narrator role in prose: `here`, `in_view` (the player's), `results`, `recent`.
- Styles in `content/agents/styles.yaml`: `simple` (about 60 words) and `immersive` (about 200
  words), each instruction blocks plus a length budget; chosen per session, switched by `meta`.
- **Aside mode** for `question` routes: an out-of-fiction answer from what the player could know
  (`gm_aside`, `reason: question`).
- When steps did not run, the narration ends by handing the choice back.
- Faithfulness checks, each retried once: no mechanics numbers; every NPC line quoted verbatim;
  no name or handle the player does not know. A second failure prints a short in-fiction fallback
  (hook 8).
- Hook 6 (`narration`), hook 7 (`gm_aside`).

**Acceptance**

- A narration containing a mechanics number is retried; a second failure uses the fallback.
- "Anyone selling weapons around here?" produces a GM aside, not an NPC line.

---

## T17. Terminal play

**Build**

- `python -m tabletop_gm.play --world thornfield --style simple [--log-prompts] [--replay <session>]`:
  starts a session (T3) with `Fanout` (trace file, and LangSmith when enabled); reads a line,
  handles it, prints narration and asides (asides marked as the GM speaking); `/quit` ends it.

**Acceptance**

- With scripted replies, a full v5 session runs from typed text to the goblin's defeat.
- `--replay` reproduces it with identical events and narrations and no model call.

**Manual:** play once with the real model and LangSmith on; attach the transcript and a LangSmith
link to the PR.

---

## T18. Evaluation set (P1)

**Build**

- `evals/interpreter.yaml`: about 30 player messages in v5 situations with the expected route and
  steps (sloppy input, pronouns, two steps, unmatched actions, questions to the GM).
- `python -m tabletop_gm.evals interpreter` runs them against the configured model and reports
  accuracy by route and command, with every mismatch. Manual only.

**Acceptance**

- The runner works with `FakeModel` in a test.

---

## T19. Latency and cost report (P2)

**Build**

- `python -m tabletop_gm.report <session>` reads a call log: calls per message, latency per role
  (median, slowest), tokens per role.

**Acceptance**

- On a recorded session, the counts match the call log.

---

## Finishing

- `README.md`: keys in `.env`, how to play, `--log-prompts`, LangSmith.
- `docs/plan/README.md`: mark M3 done and link the pull request.
