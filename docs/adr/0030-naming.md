# 0030. One meaning per word; a glossary; the M2.5 renames

- Status: accepted
- Date: 2026-12-05

## Context

Several names had come to mean two or three things. `turn` was the counter that grows on every
action, a character's go in combat, and the M4 pipeline package; tags with `until_turn` therefore
expired after a number of actions, not rounds, which nobody had decided. `outcome`, `hostile`,
`condition`, `context` and `move` had similar collisions. M3 prompts will quote these names to
models, so ambiguity would reach them too.

## Decision

- **One meaning per word.** `docs/glossary.md` defines every project term: its meaning, its name
  in code, and what not to confuse it with. A pull request that introduces a term adds its entry.
- **Renames** (done as M2.5 task T4a):

| Before | After | Why |
| --- | --- | --- |
| `GameState.turn` (the counter) | `GameState.step` | "turn" means a combat turn only |
| `until_turn` on tags | `until_round` | durations count combat rounds, as in 5e |
| package `turn/` | `pipeline/` | it is the per-message pipeline (ADR 0019) |
| `Outcome` | `Resolution` | the record of one resolution; matches its events |
| field `outcome` | `verdict` | the `Verdict` type already exists |
| `TurnOutcome` | `ActionResult` | what `Engine.act` returns |
| category `hostile` | `harmful` | `hostile` stays an attitude |
| `Condition`, `core/conditions.py` | `Requirement`, `core/requirements.py` | matches YAML `requires:`; "condition" keeps D&D's meaning (a tag) |
| `core.Context` | `TurnContext` | "context" alone had three meanings |
| "context per agent" (M3) | "briefing" | as above |
| label set "inbound" / "outbound" | `kind: choice` / `kind: range` | named by shape (ADR 0001 amendment) |

- **Durations count combat rounds.** Out of combat there are no rounds; a timed tag outside
  combat waits for a time system (later), so for now only combat sets durations.
- **Accepted ADRs keep their original wording**: they record what was decided when. The
  glossary's "formerly" notes map old names to new ones. Plans and code use the new names from
  T4a on.

## Consequences

- Code, docs and prompts share one vocabulary, and the presentation can use it as is.
- The renames change event kinds and field names, so the golden replay is re-recorded once.
- Reviewers check new names against the glossary.
