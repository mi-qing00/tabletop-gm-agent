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
