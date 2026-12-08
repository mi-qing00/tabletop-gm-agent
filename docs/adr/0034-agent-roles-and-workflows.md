# 0034. Agent roles and workflows

- Status: accepted
- Date: 2026-12-06

## Context

A human GM does several different kinds of thinking for one player message: understanding what
the player means, ruling on what is possible, playing the world's characters, and telling the
result well. v5 asked one prompt to do all of it, which made it slow, inconsistent and hard to
test. The engine now decides every number and outcome (ADR 0001), the turn loop asks controllers
(ADR 0032), and GM characters act from menus (ADR 0033). Agents must fit that system, not
replace it.

## Decision

**A fixed pipeline of specialist roles**, run by the pipeline layer. Agents never call the
engine; they read briefings and return choices, which the engine checks and executes like any
other command. Roles split into two kinds:

| Kind | Role | Job | Runs |
| --- | --- | --- | --- |
| mechanical | **interpreter (router)** | What the player means; which workflow handles it; ask when unclear | every message, unless the fast path matched |
| mechanical | **adjudicator** | For an action no command covers: is it allowed, can it be tried, and how (procedure, skill, circumstance label)? | only for unauthored actions (M3b) |
| creative | **director** | Before the roll, choose the stakes on success and failure from the consequence menu, with the story arc in mind | only when stakes are open (M3b) |
| creative | **roleplay** | One GM character's response: a command from its menu, with targets it chooses, and an optional spoken line (catalogue, ADR 0035 amendment) | once per triggered character |
| creative | **narrator** | Portray what happened, faithfully, in the chosen style | every message |

- Mechanical roles are strict and low-temperature; creative roles are where invention happens,
  bounded by menus so they cannot break rules.
- **Roleplay is one role run per character**, each with its own briefing (persona, knowledge,
  menu). The number of NPCs never changes the code.
- **The director decides before the roll**, because the engine needs both branches of the effect
  tree before rolling.
- Whether the adjudicator and director work better as one call is an **experiment** (M3b or M5):
  separate first, combined measured against it.

**Routes.** The interpreter's reply names a route; each route is a registered workflow:

| Route | Workflow |
| --- | --- |
| `action` | run the steps through the engine; then reactions; then the narrator |
| `question` | a question to the GM: answered as a GM aside, out of character, from what the player could know (the narrator in aside mode); no engine |
| `meta` | settings or help (for example the narration style); no story |
| `clarify` | one question back to the player; nothing runs |

Talking to a character is an `action`: the `talk` command carries the player's words, and the
`addressed` trigger gives that character its reaction (ADR 0033).

**Steps.** One message may hold several steps ("move over and sneak attack the goblin"). The
interpreter returns them in order (the word "plan" is kept for task plans in `docs/plan/`).
Steps run one by one and **stop at the first refusal or interruption** (a move that stopped
short, a mode change, a failed step that changes the situation); the remaining steps go back to
the player, as a GM pauses when things change. A step no command covers is unauthored: in M3 it
is refused with `not_supported_yet`; from M3b it goes to the adjudicator.

**Two voices.** Only two things ever speak to the player:

| Voice | Speaks about | Comes from |
| --- | --- | --- |
| the **narrator**, in the fiction | the world: results, refusals the world explains, interruptions, NPC lines (quoted verbatim) | the narrator call |
| the **GM aside**, outside the fiction | the player's input: ambiguity ("Odo or the guard?"), meta requests, input it cannot read | the interpreter's reply, shown as is, with no extra call |

"Attack the dragon" with no dragon present is about the world, so the narrator answers it in the
fiction; "attack him" with two candidates is about the input, so the aside asks.

**Interrupted steps.** When steps stop early, the narrator's briefing lists the steps that did not
run and why (refused, stopped short, combat started). The narrator portrays everything up to the
stop, including GM characters' turns that came first in the new order, and ends by handing the
choice back to the player. The steps run in code, one by one; no model is asked again within a
message, so there is no agent loop. The loop is the turn loop: the player's next message starts
a fresh pass.

**Fast path.** A deterministic parser matches obvious commands ("go east", "attack the goblin",
`/buy sword`) against the briefing and skips the interpreter. Anything ambiguous falls through.

**Models are configuration.** Provider, model and temperature are set per role, behind one client
interface, so Zhipu, Anthropic or an OpenAI-compatible API can be used per role.

**Story outline.** A world may author a secret story outline (objective, threats, arc stages, NPC
motivations and secrets). Roles read only the parts their briefing allows. Generating the outline
with a director at session start is a later experiment.

**Input conventions.** Quotes for speech and brackets for out-of-character are optional hints; the
interpreter must handle input without them.

## Consequences

- An authored command costs two model calls (interpreter, narrator), or one with the fast path;
  each triggered character adds one; an unauthored action adds the adjudicator and director.
- Each role is tested alone with recorded replies.
- Two-step reasoning ("if the gate is locked, I climb it") is handled by pausing, not by an
  agent loop; an orchestrator remains an experiment (ADR 0019).
- Suggested options for the player, clocks and generated story outlines are recorded as later work.
