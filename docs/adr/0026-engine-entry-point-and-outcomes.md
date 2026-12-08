# 0026. One engine entry point; outcomes as a contract

- Status: accepted; superseded in part by ADR 0030 (names) and ADR 0032 (`next_turn`)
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

## Amendment (2026-12-05)

- **The policy hook checks policies now.** Before anything runs, the hook calls `policy_for`
  (ADR 0012) for each target of a `hostile` action; a forbidden one is refused with
  `not_allowed`, changes nothing and cannot start combat. The M3 validator replaces the hook
  behind the same call.
- **The event log is append-only** (ADR 0005): no event changes after it is appended. A
  resolution is recorded as two events sharing one `resolution_id`:
  - `resolution`, before its branch runs: procedure, rolls, outcome, critical, margin, working;
  - `resolution_settled`, after: the blow label, health labels before and after, and the ids of
    the effect events.

  The `Outcome` record is built from the two.

## Amendment (2026-12-07): refused attempts that address someone

A refusal changes no entity and no module data. But an attempt that addresses someone (ADR 0037:
`buy` refused with `price_unknown` speaks to the seller) still happened in the world: it records
one `command.refused` event and queues the addressee's reaction. A queued reaction dropped because
combat starts records `reaction.dropped`. Every change to the turn order is therefore explained by
an event.
