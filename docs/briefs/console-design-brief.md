# Design brief: the game console (M4)

This brief hands the console's design to a new session. It holds everything decided so far, what
the console can read, the constraints it must respect, the questions still open, and what to
deliver. Read it with the ADRs it points to.

## 1. Your job

**Design** the console, do not build it. Produce, with the project owner (Qing), the design
documents Claude Code will later implement from:

1. An ADR (next free number, `docs/adr/template.md` format) for the console's architecture.
2. A protocol spec: every message between the game server and the browser.
3. Wireframes of the views (inline drawings in the chat are fine; a design artifact for anything
   the owner wants to keep).
4. A list of the hooks the pipeline and observer must provide (what M3 and M4 must emit).
5. A draft task plan, `docs/plan/m4-console.md`, in the house format (section 9).

**How the owner likes to work:**

- Consult before deciding. When a detail could go several ways, give 2 or 3 options with one
  recommendation and wait. Do not assume.
- Direct, efficient explanations; analogies only if explained. Never use the em dash.
- Every code block has a language tag (`text` for diagrams and trees).
- For commands to run, state the expected run time and result.
- Design happens in chat and docs; code is written by Claude Code from task plans, one task per
  commit, with acceptance criteria a test can prove.

## 2. The project in one page

**Persistent Tabletop Game Master Agent** (`mi-qing00/tabletop-gm-agent`, Python 3.12, uv,
Pydantic): a D&D-style text adventure. A deterministic engine owns every rule, number and state
change; language models only read the player's words, choose from menus, voice characters and
narrate (ADR 0001: models choose labels, never numbers). The goal is a world where the player can
try anything within the rules, NPCs respond believably, and a story emerges.

**Layers** (each imports only those below; enforced by import-linter):

```text
pipeline      turn loop, workflows, controllers        top
agents        model roles (M3)
briefing      what each role may see (M3)
engine        whose_turn, execute, end_turn
modules       feature modules: trade, knowledge (ADR 0038)
behaviours    scripted GM characters
procedures    dice, combat rules, policies
effects       state changes, effect trees
ruleset       loading and linting YAML content
core          entities, state, events, grid, dice, sight
```

`observe/` (empty today) is where telemetry goes; the console's server sits beside `pipeline`.

**Milestones:**

| Milestone | Status |
| --- | --- |
| M1.5 foundation, M2 engine, M2.5 space, templates and turn loop | done |
| M2.6 knowledge and feature modules | in progress |
| M3 agents (interpreter, roleplay, narrator; observer and LangSmith) | designed; plan being reworked |
| M3b adjudicator and director | designed |
| **M4 playable: the console** | **this brief** |
| M5 quality and evaluation | planned |

## 3. Decisions already made (do not reopen without the owner)

From **ADR 0039** (observability), the console's founding decision:

- **LangSmith** covers generic LLM tracing: message timelines, agent call inspection (prompt,
  reply, retries, tokens), latency and cost metrics, and comparing prompt versions. The owner
  chose it because the project may move to LangGraph later. **The console does not rebuild
  these**; it links to them (each message's LangSmith trace).
- **The console is ours, in React**, and covers what needs game knowledge:
  1. "See as": the world from any character's perspective (handles, known facts).
  2. Commands and events with the real numbers behind labels (DCs, rolls, modifiers).
  3. State inspector, grid and diff per message.
  4. Replay and scrub of recorded sessions.
  5. Live view during play.
- **The console is also the M4 game client:** play in the browser, inspector panels beside the
  story. The terminal player stays as a developer tool.
- **Live first:** a small local Python server runs the game and pushes to the browser over a
  WebSocket, **bound to localhost only**. Trace files allow opening recorded sessions in the same
  views.
- **Telemetry is a side output:** the engine never calls the observer and nothing in the game reads
  telemetry, so determinism (ADR 0006) and exact replay (ADR 0036) are untouched.
- **Secrets never enter telemetry** (model and LangSmith keys), with a test.

Other decisions that shape the console:

- **Two voices to the player** (ADR 0034): the narrator, in the fiction; the GM aside, out of the
  fiction (clarifying questions, answers to questions about the game). The client must show them
  differently.
- **Steps can stop partway** (ADR 0034): a message's steps run in order and stop at the first
  refusal or interruption; the narrator ends by handing the choice back. The client shows one
  narration per message.
- **Turns exist in every mode** (ADR 0032): `freeform` (player-led) and `combat` (initiative,
  movement in feet plus one action). The engine exposes whose turn it is and the budget left.
- **Knowledge and handles** (ADR 0037): characters know facts through reveal rules; agents see
  handles (`trader`, `goblin_2`), never author ids. Author `notes` are never shown to agents.
- **Narration styles** are presets (`simple`, `immersive`), chosen per session (ADR 0035).

## 4. What the console can read

| Source | What it holds | Where | Status |
| --- | --- | --- | --- |
| Game state | entities (attributes, tags, inventory, relations, position, module data), mode, turn order, round | `core/state.py`, `GameState` | built |
| Event log | one immutable event per change: `id` (`e42`), `command` (`c7`), `round`, `turn_of`, `actor`, `type` (`effect.damage`, `resolution`, `resolution_settled`, `knowledge.revealed`...), `data`, `caused_by`, `rolls`, `versions` | `core/events.py` | built |
| Command results | per `execute`: new state, events, resolutions, refusal, whose turn, decided_by, reactions | `engine.py`, `CommandResult` | built |
| Resolutions | procedure, verdict, critical, rolls, working (the numbers), margin and blow labels, health before and after | `core/resolution.py` | built |
| Grid and sight | a location's grid, positions, paths, `sees`, `visible_from`, cover | `core/space/` | built |
| Labels and numbers | label sets and the numbers behind them | `content/rulesets/basic/labels.yaml`, `ruleset/translate.py` | built |
| Knowledge | facts, disclosed attributes, `known_by`, handles; `perceive` (with a `here` record), `known_facts`, `self_knowledge`, `knows` | `modules/knowledge/queries.py` | built (M2.6 T5; T5a adds `here` and `self_knowledge`) |
| Call log | every model call: role, prompt version, model, briefing hash, reply, validation, retries, latency, tokens | ADR 0036 | designed (M3) |
| Transcript | per message: player text, route, steps, NPC lines, GM asides, narration | ADR 0034 to 0036 | designed (M3) |
| Trace spans | message, workflow, agent call and command runs with timings | ADR 0039 | designed (M3) |

**Engine interface** (`engine.py`): `whose_turn(state) -> TurnView | None`,
`execute(state, actor, command, args, dice) -> CommandResult`,
`end_turn(state, dice) -> CommandResult`. The turn loop is `pipeline/loop.run`, which asks a
`Controller` per character (`player`, a behaviour, or `gm_agent`). In the browser, the player's
message is the player controller's input.

**Starting play:** `Engine.begin(state)` must run once on a freshly loaded world (first sight
reveals and handles, ADR 0037 amendment); the console's server must call it.

**Replay:** `Dice(replay=[...])` and, from M3, `RecordedModel` replaying the call log, reproduce a
session exactly.

## 5. Constraints

- Never import into the engine, effects, procedures or modules from the server or `observe/`;
  the server sits at the top beside `pipeline`.
- Use the vocabulary in `docs/glossary.md` (command, event, round, turn, handle, fact, ...).
  Glossary sections "Knowledge and modules" and "Observability" are the newest.
- Agents never see numbers or author ids; **the console may**, because it is a developer view.
  Whether the player-facing part hides them is open (section 6).
- The console must work with what exists at each step: the engine and knowledge now; agents,
  transcript and traces only after M3.
- Localhost only; no accounts or authentication.
- The project is a course project with a deadline; prefer the smallest design that delivers the
  priority views. The owner dislikes over-engineering (no plugin systems, no speculative
  generality).

## 6. Open questions to settle with the owner

1. **Player view and developer view:** one screen with panels, or two modes? Does the player view
   hide numbers and the inspector?
2. **Server:** which Python framework (FastAPI is a natural fit), one game session or several,
   where it lives in the repo (`server/` beside `pipeline/`?).
3. **Protocol:** message types (for example `player_message`, `narration`, `gm_aside`,
   `command_result`, `state_snapshot`, `span`, `turn`), snapshot versus diff, streaming
   narration text as it is generated.
4. **Front end:** Vite with TypeScript, state management, where it lives (`console/`?).
5. **Layout and priorities:** which panels in the first version (the owner's order: timeline and
   call inspection are LangSmith's; ours start with "see as", numbers behind labels, state and
   grid, then replay and live).
6. **Grid rendering:** SVG or canvas; shared with the grid renderer planned after M3.
7. **Replay files:** the format the console opens (event log, call log, transcript and trace files
   per session).
8. **Linking to LangSmith:** how a message links to its LangSmith trace.
9. **Testing:** protocol tests in Python; front-end tests (Playwright or component tests).
10. **What M3 must emit for the console** (hooks and observer events), so M3's plan can include
    them.

## 7. Where to find things

- ADRs: `docs/adr/` (index in its `README.md`). Most relevant: 0001, 0005, 0006, 0019, 0026,
  0029, 0032 to 0039.
- Glossary: `docs/glossary.md`. Task plans: `docs/plan/` (`m2.6-knowledge.md` is current;
  `m3-agents.md` is a draft being reworked).
- Design doc (living overview, decision log):
  https://claude.ai/artifact/YWHVhN8XAQBzfHBEkcZzVL
- Partner brief (summary of design since v5):
  https://claude.ai/artifact/2LaNearRjtSj6C8qs7XGfS
- Code: `src/tabletop_gm/` (`engine.py`, `pipeline/loop.py`, `core/`, `modules/`). Content:
  `content/` (rulesets, worlds, templates, modules).

## 8. What is in flight

- Claude Code is implementing M2.6 (knowledge): T3b, then T4 (reveal and sight) and T5 (handles,
  `perceive`, `known_facts`). Their exact return shapes are the console's "see as" input.
- M3's plan is being reworked after M2.6. The console's hook list (section 1, item 4) should
  feed into it.

## 9. House format for a task plan

A plan opens with the goal, a **Done when** sentence, **Out of scope**, **Ground rules**, a
priorities table and a task-order table (task, needs). Each task has **Build** (what and where,
in bullets) and **Acceptance** (behaviours a test proves). One commit per task; all checks pass
after each; if the plan is unclear, Claude Code stops and asks. See `docs/plan/m2.6-knowledge.md`
for a current example.
