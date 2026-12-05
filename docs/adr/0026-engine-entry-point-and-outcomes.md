# 0026. One engine entry point; outcomes as a contract

- Status: accepted
- Date: 2026-12-05

## Context

Players never talk to the engine directly: the turn pipeline (M4) and agents do. They need one
way in, and the narrator and checker need one stable description of what happened.

## Decision

- `Engine.act(state, actor, action, args, dice) -> TurnOutcome` is the only way an action runs.
  It instantiates the authored action, checks its cost against the combat turn, calls the policy
  hook (allow-all until the M3 validator), runs the tree in a `TurnTransaction`, then commits or
  rolls back.
- `TurnOutcome` holds the new state, the events, any refusal, and a list of `Outcome` records.
- One `Outcome` per resolution: procedure, outcome, critical, rolls, the working, the margin
  label, effect results, and health labels before and after for every entity touched. Labels
  come from the translation layer (ADR 0001).
- `Engine.next_turn(state)` advances combat and runs scripted creature turns (ADR 0025) until it
  is a player-controlled actor's turn or combat ends.

## Consequences

- The M4 pipeline, tests and replays all drive the engine the same way.
- The narrator never sees raw numbers; it reads `Outcome` records.
