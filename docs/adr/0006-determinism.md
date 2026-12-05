# 0006. Determinism: all randomness through one recorded dice object

- Status: accepted
- Date: 2026-12-04

## Context

Tests need fixed outcomes, and a saved game must replay exactly to catch engine changes.

## Decision

Only `core/dice.py` may use `random` (an architecture test checks this). `Dice` takes a seed,
records every roll, and can replay a recorded list. Effects receive dice through the `Context`
argument, never as a global.

## Consequences

- "With seed 7 this attack hits for 5" is a test that always passes.
- Golden replays reuse recorded rolls; a replay that asks for more rolls fails loudly.
