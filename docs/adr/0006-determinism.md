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

## Amendment (2026-12-07): the observer's clock (ADR 0040)

`observe/clock.py` is a second sanctioned file, holding `now()` and `new_session_uuid()` for run
timings, call latency and session ids. Telemetry is a side output that nothing in the game reads
(ADR 0039), and import-linter keeps the game layers from importing `observe`, so replay stays
exact. The determinism test allows exactly these two files.
