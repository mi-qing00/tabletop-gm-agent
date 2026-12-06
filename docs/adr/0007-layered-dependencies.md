# 0007. Layered dependencies, enforced in CI

- Status: accepted
- Date: 2026-12-04

## Context

Without a rule, engine code slowly starts importing agents and I/O, and stops being testable alone.

## Decision

`turn` → `procedures | consequences | validate` → `effects` → `ruleset` → `core`. Lower layers never
import higher ones, and no engine package imports `agents`. `import-linter` checks both in CI.

## Consequences

- The engine can be tested and replayed with no model at all.
- A new dependency that breaks the direction fails the build, not a review.

## Amendment (2026-12-05): a lower layer may ask, a higher layer answers

When a lower layer needs a rule that lives higher up, it declares the question as a plain
function type and receives the answer through `CommandContext`; it never imports the rule. First
case: `effects/move.py` asks `ctx.stop_moving(state, mover, square)` at each step; the engine
supplies it from `procedures` (would combat start here?). The default never stops. Combat rules
(participation, initiative) live in `procedures`; `ruleset` only reads and checks data.
