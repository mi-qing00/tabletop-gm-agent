# M3: Agents (the authored-command workflow)

> **Draft, needs rework before use.** Written before ADR 0035's 2026-12-07 amendment and
> ADR 0037. T3 (pre-checked menus) is dropped; T4's blocks must render from `perceive` and
> `known_facts` with handles, in two renderings; the interpreter's briefing starts with the
> player's words and the last narration; questions go to a GM aside. Add the observer with
> LangSmith and trace-file outputs (ADR 0039). Do not implement until rewritten after M2.6.

Turn free text into engine commands, let triggered GM characters respond in character, and
portray the result, through the role pipeline in ADR 0034, with prompts and briefings as in
ADR 0035 and every call logged for replay (ADR 0036). M3 covers authored commands only; the
adjudicator and director (unauthored actions) are M3b.

**Done when** the v5 adventure can be played in the terminal from typed English, with a real
model; and the same session, replayed from its call log, gives the identical result with no
model calls.

**Out of scope:** the adjudicator and director (M3b); the combined adjudicator-and-director
experiment; suggested options; clocks; generated story outlines; read-only lookup tools; saves,
`/state` and `/why` (M4); T9 and T11 from M2.5.

## Ground rules

- Branch: `m3-agents` from `main`.
- One commit per task, prefixed with its id. All checks in `CLAUDE.md` pass after every task.
- **No test or CI job calls a real provider.** Tests use `FakeModel` (scripted replies) or
  `RecordedModel` (a call log). Real-model runs are manual (T11, T12).
- The API key lives only in `.env` (gitignored). Never commit, print or log it.
- Use the terms in `docs/glossary.md`; new terms get entries.
- Every refusal and every agent failure has a reason code and a test.
- If this plan is unclear or conflicts with an ADR, stop and ask in the PR. Do not choose.

## Layers

Add two packages and update import-linter and rule 1 in `CLAUDE.md`. From top to bottom:

```text
pipeline              runs workflows and the turn loop
agents                roles, prompt builder, model clients
briefing              renders state into briefing blocks; pre-checked menus
engine | behaviours
... (unchanged)
```

- `briefing` replaces the empty `context/` package (ADR 0030: "briefing").
- The engine still never imports `agents` or `briefing`.

## Priorities

| Priority | Tasks |
| --- | --- |
| P0 | T1 to T10 |
| P1 | T11 evaluation set |
| P2 | T12 latency and cost report |

## Task order

| Task | Needs |
| --- | --- |
| T1 model clients and role configuration | nothing |
| T2 prompt builder, versioned instruction blocks | T1 |
| T3 dry runs and pre-checked menus | nothing |
| T4 briefing blocks | T2, T3 |
| T5 call log and replay | T1 |
| T6 interpreter and routes | T4, T5 |
| T7 fast path | T4 |
| T8 step runner and workflows | T6, T7 |
| T9 roleplay agent | T4, T8 |
| T10 narrator, styles and terminal play | T8, T9 |
| T11 evaluation set | T10 |
| T12 latency and cost report | T10 |

---

## T1. Model clients and role configuration (ADR 0034, 0035)

**Build**

- `agents/model.py`:
  - keep the `ModelClient` protocol and `FakeModel`;
  - add `reply_form(messages, form: type[BaseModel], ...)`, which asks for structured output via
    the provider's function-calling schema and returns the parsed form;
  - add one real client for an OpenAI-compatible chat API (Zhipu's GLM endpoint works through it),
    with timeout, one retry on a transport error, and token counts in the reply.
- `content/agents/roles.yaml`: per role, `provider`, `model`, `temperature`, `max_tokens` and
  `prompt` (the instruction blocks' version).
- Provider credentials come from environment variables only.

**Acceptance**

- `FakeModel` returns scripted forms; a malformed scripted reply raises a validation error.
- The real client is covered by a test against a local stub HTTP server, not the provider.
- An unknown provider or role in `roles.yaml` fails at load, naming the file.

---

## T2. Prompt builder and versioned instruction blocks (ADR 0035)

**Build**

- Extend `agents/prompt.py` and `agents/blocks.py`:
  - **instruction blocks**: Markdown files under
    `content/agents/prompts/<role>/<version>/`;
  - the system message is their concatenation, and it is byte-identical for every call of that
    role and version;
  - **briefing blocks**: renderers registered by name, each with a token budget and a cut rule;
  - a role's YAML lists its blocks in order with on/off toggles;
  - the user message holds briefing blocks plus the input, and an optional one-line form
    reminder.
- `Prompt` records `role`, `version`, the system-message hash and the briefing hash.
- A token estimate (characters divided by 4 is enough) enforces budgets.

**Acceptance**

- Two calls of one role and version produce identical system messages.
- A briefing block over budget is cut by its rule, never by truncating text mid-line.
- Switching a block off in YAML removes it from the prompt.

---

## T3. Dry runs and pre-checked menus (ADR 0035)

**Build**

- `Dice.fork()` gives an independent copy, so a dry run never changes the real dice.
- `Engine.check(state, actor, command, args) -> Refusal | None`: runs `execute` with forked dice
  and discards the result.
- `briefing/menus.py`:
  - `available_commands(engine, state, actor) -> list[MenuOption]`: every command the actor
    could use now, each with the argument candidates that pass `check` (targets from what the
    actor sees, items it holds or sees, exits);
  - for GM characters, only commands on their menu.
  - A `MenuOption` holds the command name, its description and its valid argument choices, as
    ids with display names.

**Acceptance**

- With nobody in view, `attack` is not offered.
- With the gate closed, `go` offers `west` but not `east`.
- `buy` is offered for the sword while the traveler has 10 coins, and not with 0.
- Building a menu leaves the real dice and state unchanged.

---

## T4. Briefing blocks (ADR 0035)

**Build** renderers in `briefing/`, each with a budget:

| Block | Contents | Cut rule |
| --- | --- | --- |
| `scene` | the location's name and notes; mode; whose turn | none |
| `in_view` | `visible_from` the actor, one compact line each: id, name, type, distance label, attitude, a short note | nearest first |
| `self` | the actor's health label, conditions (tags), wielded item, inventory | none |
| `menu` | pre-checked commands (T3) | none |
| `recent` | the last exchanges: player messages, narrations, spoken lines | oldest first |
| `persona` | for roleplay: personality notes, what the character knows | none |
| `results` | for the narrator: what this message changed, as labels; refusals with reasons; NPC lines verbatim; steps that did not run and why | none |

- Add `persona` and `knows` fields to character entities and templates (content and schema).
  Give Odo a persona and two things he knows (about the goblin raids and the cave).
- Briefings contain no numbers apart from ids. A test scans every rendered block.

**Acceptance**

- A goblin hidden behind the pillar is not in the traveler's `in_view`.
- No rendered briefing for the v5 world contains a digit outside ids.
- Each block respects its budget on a crowded test location.

---

## T5. Call log and replay (ADR 0036)

**Build**

- `agents/call_log.py`: one JSON line per call, with call id, message id, role, prompt version,
  provider and model, system and briefing hashes, the reply, the validation result, attempts,
  latency and tokens. It never contains the API key.
- `RecordedModel`: replays a call log in order. It reports a changed briefing hash as a warning
  in replay results.
- Commands executed for a message record that message's id, so the call log and event log join.

**Acceptance**

- Recording a session with `FakeModel` and replaying it with `RecordedModel` gives identical
  events.
- A replay after changing a briefing block reports the changed hash.
- A test checks that a call log never contains the value of the API key variable.

---

## T6. Interpreter and routes (ADR 0034)

**Build**

- The interpreter role: instruction blocks (principles from ADR 0034 and 0035, the input
  conventions as optional hints, three examples), and briefing blocks `scene`, `in_view`,
  `self`, `menu`, `recent`.
- Its form:

```python
class Interpretation(BaseModel):
    route: Literal["action", "question", "meta", "clarify"]
    steps: list[Step] = []         # for "action": in order
    question: str | None = None    # for "clarify": one question to the player
    meta: MetaRequest | None = None

class Step(BaseModel):
    command: str | None            # a menu command, or None when no command covers it
    args: dict[str, str] = {}      # ids and choices from the menu only
    labels: dict[str, str] = {}    # e.g. circumstance, from choice sets
    unmatched: str | None = None   # the player's words for a step no command covers
```

- Validation: commands and arguments come from the pre-checked menu; labels from their sets. On
  failure, one retry with the error.
- Routes are registered workflows (`pipeline/routes.py`), so a route is added without changing
  the interpreter.

**Acceptance** (with scripted replies):

- An invalid id in a reply triggers one retry, and a second failure becomes `AgentFailed`.
- A `clarify` reply runs nothing and returns the question.
- An unmatched step is refused with `not_supported_yet`.

---

## T7. Fast path (ADR 0034)

**Build**

- `pipeline/fast_path.py`: a small deterministic parser:
  - verb synonyms per command, in the command files: `go: [go, head, walk to]`;
  - targets matched against `in_view` names, items held, and exit directions;
  - an optional leading `/`.
- It matches only when exactly one pre-checked menu option fits. Otherwise the message goes to
  the interpreter.

**Acceptance**

- "go east", "/attack goblin" and "buy the sword" match with nothing ambiguous in view.
- With two goblins in view, "attack goblin" falls through to the interpreter.
- Speech in quotes never matches the fast path.

---

## T8. Step runner and workflows (ADR 0034, 0032)

**Build**

- `pipeline/message.py`: `handle_message(text) -> MessageResult`:
  1. the fast path or the interpreter picks the route;
  2. the route's workflow runs;
  3. the player's turn ends when the workflow is done;
  4. the turn loop gives reactions and GM turns;
  5. everything is collected for the narrator.
- The `action` workflow executes the steps in order through `Engine.execute`. It stops at the
  first refusal or interruption (a move that stopped short, a mode change, an unmatched step).
  The `MessageResult` keeps the steps that did not run and the reason they stopped
  (`refused`, `stopped_short`, `mode_changed`, `unmatched`).
- A `clarify` route returns its question as a **GM aside**: printed as is, outside the fiction,
  with no narrator call (ADR 0034, two voices).
- `question` and `meta` run no commands; `meta` can change the narration style.
- `talk` gains a `words` parameter holding the player's words for that character.

**Acceptance**

- Two steps whose first move stops short does not run the second step, and returns it with
  the reason `stopped_short`.
- A `clarify` reply produces an aside and makes no narrator call.
- A refused first step stops the rest, and the player's turn stays open (ADR 0032).
- Talking to Odo gives Odo his reaction turn after the player's message.

---

## T9. Roleplay agent (ADR 0033, 0034)

**Build**

- `agents/roleplay.py`: an `AgentController` registered as the controller `gm_agent`, replacing
  the stub. Briefing blocks: `persona`, `scene`, `in_view` (as the character sees it), `self`,
  `menu` (its pre-checked menu), `recent`.
- Its form: `command` and `args` from the menu, or none; and an optional `line`, what it says.
- The line is recorded with the command (or as a `talk` by the character) so the narrator quotes
  it verbatim.

**Acceptance** (with scripted replies):

- Odo's reply choosing a command off his menu is invalid and retried.
- Odo's line appears unchanged in the narrator's `results` block.
- Each GM character gets its own briefing: Odo's never includes the goblin's persona.

---

## T10. Narrator, styles and terminal play (ADR 0034, 0035)

**Build**

- The narrator role: briefing blocks `scene`, `in_view` (the player's), `results`, `recent`.
  Its form is `text`, plus optionally `addressed_to_player` for questions.
- Styles in `content/agents/styles.yaml`: `simple` (about 60 words) and `immersive` (about 200
  words), each a set of instruction blocks and a length budget. Chosen per session; `meta` can
  switch it.
- Instruction rule: when steps did not run, the narration ends by handing the choice back to
  the player.
- Cheap faithfulness checks on the reply, each retried once:
  - no digits;
  - every NPC line quoted verbatim;
  - no named entity the player cannot see.
- `python -m tabletop_gm.play --world thornfield --style simple`:
  - read a line, handle it, print the narration;
  - write the call log and the event log under `sessions/`, which is gitignored;
  - `--replay <session>` replays it with `RecordedModel`;
  - `/quit` ends the session.

**Acceptance**

- With scripted replies, a full v5 session runs from typed text to the goblin's defeat.
- For a message whose second step did not run, the narrator's `results` block names that step
  and the reason.
- Replaying it gives identical events and narrations without a model call.
- A narration containing a digit is retried; a second failure prints a short fallback line
  instead of crashing.

---

## T11. Evaluation set (P1)

**Build**

- `evals/interpreter.yaml`: about 30 player messages in v5 situations, each with the expected
  route and steps. Include sloppy input, pronouns, messages with two steps and things no command covers.
- `python -m tabletop_gm.evals interpreter` runs them against the configured real model and
  reports accuracy by route and by command, plus failures. It is manual only, never in CI.

**Acceptance**

- The runner works with `FakeModel` in a test, and its report lists every mismatch.

---

## T12. Latency and cost report (P2)

**Build**

- `python -m tabletop_gm.report <session>` reads a call log and prints calls per message,
  latency per role (median and slowest) and tokens per role.

**Acceptance**

- On a recorded session, the counts match the call log.

---

## Finishing

- `README.md`: how to set the provider key and run `tabletop_gm.play`.
- `docs/plan/README.md`: mark M3 done and link the pull request.
- Run T11 once with the real model and put the accuracy table in the PR description.
