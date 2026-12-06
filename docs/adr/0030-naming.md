# 0030. Naming: one meaning per word; a glossary

- Status: accepted (revised 2026-12-05: second pass, after the turn-loop and template designs)
- Date: 2026-12-05

## Context

Several names had come to mean two or three things. `turn` was a counter that grew on every
action, a character's go in combat, and the M4 pipeline package; tags with `until_turn`
therefore expired after a number of actions, not rounds, which nobody had decided. `outcome`,
`hostile`, `condition`, `context`, `action` and `kind` had similar collisions. M3 prompts will
quote these names to models, so ambiguity would reach them too. A first rename pass (M2.5 T4a)
fixed some collisions one at a time; this revision designs the vocabulary as a whole.

## Decision

### Principles

1. **Game rules use D&D's words; engine internals use software words; never the same word for
   both.** Round, turn, action, speed and cover mean what a 5e player expects. Command, event
   and transaction never appear in game rules.
2. **Name a thing for what it is, not its role in a hierarchy.** "Does this location have a
   size?" instead of "is it a scene or a site?".
3. **Fewer concepts beat better names.** A word that exists only for bookkeeping is removed
   before it is renamed.
4. **`docs/glossary.md` is the reference.** A pull request that introduces a term adds its entry.
   Accepted ADRs keep their original wording, since they record what was decided when; the
   glossary's "formerly" notes map old names to new.

### The time vocabulary

| Unit | Contains | Meaning |
| --- | --- | --- |
| message | commands | what the player typed; handled by the pipeline (M4) |
| command | events | one execution, all or nothing |
| event | | one logged change |
| round | turns | everyone in the turn order goes once (ADR 0032) |
| turn | | one character's go; what it may do is set by the mode |

Turns and rounds exist in every mode, not only combat (ADR 0032). There is no "step".

### Renames

First pass (done in M2.5 T4a), kept:

| Before | After |
| --- | --- |
| `until_turn` | `until_round` (a round of the current combat; ADR 0024) |
| package `turn/` | `pipeline/` |
| `Outcome`, field `outcome` | `Resolution`, field `verdict` |
| category `hostile` | `harmful` (attitude keeps `hostile`) |
| `Condition`, `core/conditions.py` | `Requirement`, `core/requirements.py` |
| label set "inbound" / "outbound" | `choice` / `range`; plus `category` (ADR 0001 amendment) |

Second pass (M2.5 T4b), replacing parts of the first:

| Before | After | Why |
| --- | --- | --- |
| field `kind` (entities, tree nodes, label sets) | `type` | one word for "what type of object is this" |
| authored action files, `content/.../actions/` | **commands**, `content/.../commands/` | "action" now means only the 5e per-turn action |
| `Engine.act` | `Engine.execute(state, actor, command, args, dice)` | it executes a command |
| `ActionResult` (formerly `TurnOutcome`) | `CommandResult` | what one execution returns |
| `TurnTransaction`, `TurnContext` | `CommandTransaction`, `CommandContext` | they exist per command, not per turn |
| `GameState.step`, event ids `t<step>.e<n>` | removed; event ids `e<n>` in one sequence, with fields `command`, `round`, `turn_of` and `actor` | ids stay stable when turn structure changes; tracking reads the fields |
| `Engine.next_turn` | `Engine.whose_turn`, `Engine.end_turn` (ADR 0032) | the engine runs commands; the pipeline asks controllers |
| `area`, `terrain`, `position` in entity files | `size` and `layout` on locations (ADR 0031) | placements of reusable templates |
| "site", "scene", "region" | removed; a location may have a `parent` and may have a `size` | fewer concepts |
| "context per agent" (M3) | briefing | "context" alone had three meanings |
| `Event.kind`, `Failed.kind`, formula and requirement discriminators | `type` | the same "what type of object" rule |
| `Registry.kind` ("effect", "procedure") | `Registry.name` | it is the registry's name, not a type |
| `Scene` (the computed grid) | `Grid` | done in T4c; "scene" is retired |

## Consequences

- Code, docs and prompts share one vocabulary, and the presentation can use it as is.
- Each rename pass changes event kinds or fields, so the golden replay is re-recorded with it.
- Reviewers check new names against the glossary.
