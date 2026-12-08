# 0035. Prompts: versioned instructions, briefings and forms

- Status: accepted
- Date: 2026-12-06
- Extends: ADR 0013 (agents and prompt blocks)

## Context

Model APIs are stateless: every call sends everything the model should know. Long prompts are
slow and dilute attention; unstable prompts defeat provider caching and make evaluation
meaningless. Small models are reliable at choosing from described options and filling a
structured form, and unreliable at free-form structure.

## Decision

**A prompt is built from blocks by one builder** (ADR 0013). Two kinds:

| Kind | Contents | Changes | Where |
| --- | --- | --- | --- |
| **instruction blocks** | role, principles, output form, two or three short examples | never during a session | the system message |
| **briefing blocks** | data rendered from the state for this call: scene, entities in view, recent exchanges, menu | every call | the user message |

- Instruction blocks are files with a **version**. The system message for a role is
  byte-identical across calls, so providers with prefix caching can reuse it.
- Instructions are never repeated in the user message, except an optional one-line reminder of
  the output form at its end.
- Each briefing block has a **token budget** and a fixed cut rule (for example: entities nearest
  first; the last three exchanges). Blocks can be switched on and off in the role's YAML.
- Briefings are **least-knowledge**: each role sees only what its job needs, and the player-facing
  roles see only what the player character can perceive (`visible_from`, ADR 0029). Secrets a
  role is not given cannot leak into its output.
- Briefings use compact label lines, never numbers:
  `npc.odo | Odo | character | near | friendly | "wiry trader in a green coat"`.
  (Superseded by the amendment below: handles instead of ids, and known facts only.)

**Menus are pre-checked.** Before a call that chooses commands (interpreter, roleplay), the
engine dry-runs each candidate command and argument with forked dice and offers only those that
would not be refused. Rolls are not part of the check: a command that may fail its roll is still
offered.

**Replies are forms.** Each role's output is a Pydantic model, sent to the provider as a
function-calling schema so the reply arrives as structured arguments. This is an output format
only: no model ever runs tools, calls functions in a loop, or changes state. Read-only lookup
tools are a later option for roles whose briefing cannot fit.

**Validation.** Every reply is validated against its model and its briefing (ids must come from
the briefing). On failure the agent is called once more with the error; a second failure is an
`AgentFailed`, which the pipeline turns into a polite in-fiction failure, never a crash.

**Temperature by job:** near 0 for interpreter and adjudicator; moderate for roleplay and
director; higher for the narrator. Set per role in configuration.

**Narration styles** are presets in data (`simple`: about 60 words, plain; `immersive`: about 200
words, sensory detail, body language). Each preset is a set of instruction blocks plus a length
budget, chosen per session. Adding a style is adding data.

## Consequences

- Prompts stay small and stable, so calls are faster and cheaper, and prompt versions can be
  compared in evaluation.
- Wrong choices are mostly impossible to make: only pre-checked options are offered.
- The builder and blocks become the single place to change what a role sees.

## Amendment (2026-12-07): catalogues, knowledge and two renderings

- **Command catalogue, not pre-filled menus.** A role gets each command it may use with what it
  does and how to fill its parameters ("toward: someone or something here"), never a list of
  valid targets. The agent combines commands with targets from the player's words and the
  context. The engine checks the choice afterwards: an unknown handle gets one retry; a legal
  but refused command is narrated as what happened. Dry runs and pre-checked menus are dropped.
  GM characters' catalogues list only their menu's commands, without targets.
- **Briefings show what the character knows** (ADR 0037): known facts and disclosed attributes,
  through `perceive` and `known_facts`, with **handles** instead of author ids. Mechanics numbers
  never appear; story numbers that have been disclosed (coins, a told price) may.
- **Two renderings of the same sources:** structured sections for mechanical roles (interpreter,
  adjudicator); natural-language prose for creative roles (director, roleplay, narrator).
  Persona cards are authored documents (backstory, voice, goals, relationships, secrets).
- **The interpreter's briefing starts with the player's words and the last narration.**
- **Questions to the GM** ("anyone selling weapons?") are answered as a GM aside, out of
  character, from what the player could know; written by the narrator role in an aside mode.
- **Measure before cutting:** briefings are rendered as snapshots at chosen scenario moments with
  a size report; budgets only warn until cut rules are chosen from real sizes.

## Amendment (2026-12-07): persona cards, transcript, perspective provider

- **Persona cards** are Markdown files per GM character (`personas/<name>.md`) with fixed
  sections: Who, Voice, Wants, Fears, Relationships. A core field `persona` points to the card,
  required for characters run by `gm_agent`. Cards hold no secrets: secrets are facts with
  `reveal: never`, which reach the character through `self_knowledge` (ADR 0037).
- **The transcript** (what was said and narrated, per message) is game memory, kept in the
  session and saved as `sessions/<id>/transcript.jsonl`, independent of telemetry. Briefings read
  it through a view of what the actor witnessed.
- **Briefings reach knowledge through the perspective provider** (`ruleset/perspective.py`), which
  the knowledge module registers; without it they fall back to plain sight.
- **Over-budget blocks only warn** until cut rules are chosen from the size report.

## Amendment (2026-12-08): from the first briefing samples

- **Catalogues list what applies:** commands declare who may use them (`for: player | gm | any`)
  and in which modes; nothing is pre-filled. Cutting commands to fit a budget is never the fix.
- **`in_view` collapses before it cuts:** characters first, same-noun entities share a line,
  far unknown items collapse to a line of handles; characters are never collapsed.
- **Facts carry handles** in briefings, so agents can name what they tell.
- **A reaction names its cause** in story terms, including refused attempts.
