# 0025. Monster turns come from scripted behaviours

- Status: accepted; superseded in part by ADR 0032 (behaviours are controllers) and ADR 0033
- Date: 2026-12-05

## Context

In combat, GM-controlled creatures must act on their turns before any GM agent exists, and the
engine must stay testable without a model.

## Decision

- A behaviour is a registered Python function (code: a mechanism) that, given the state and the
  creature, returns the authored action and arguments for its turn, or nothing.
- Content chooses a behaviour by name on the creature: `behaviour: aggressive` (close in on the
  nearest hostile target, then attack). Behaviours are deterministic apart from dice.
- When it is a GM-controlled creature's turn, the engine asks its behaviour, runs the action
  through the same entry point as the player's, and records which behaviour decided it.

## Consequences

- Combat is fully playable and testable without models.
- A GM agent can later replace a behaviour behind the same hook; recorded decisions keep replays
  exact (ADR 0006).

## Amendment (2026-12-05)

If the action a behaviour chooses is refused, the creature's turn still ends, but the refusal is
not dropped: `next_turn` returns it in that turn's `TurnOutcome`, with the behaviour that chose
it. A silent refusal would hide a behaviour that keeps choosing illegal actions, and the narrator
can describe it ("the goblin hesitates").
