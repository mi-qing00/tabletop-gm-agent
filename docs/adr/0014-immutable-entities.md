# 0014. Entities are immutable; effects return copies

- Status: accepted
- Date: 2026-12-05

## Context

In the skeleton, `damage` changed `target.attributes` in place. That was safe only because the
target belonged to a transaction's working copy; nothing stopped code elsewhere from changing
state the same way.

## Decision

`Entity` and `Tag` are frozen Pydantic models with immutable collections (tuples, read-only
mappings). An effect's `apply` returns the changed entity copy (via `model_copy(update=...)`)
together with its result record. The interpreter swaps the copy in with `state.replace(entity)`
on the transaction's working state.

## Consequences

- State can only change through effects run inside a transaction.
- Slightly more code per effect; negligible cost at this game's scale.
