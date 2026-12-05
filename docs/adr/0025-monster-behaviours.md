# 0025. Monster turns come from scripted behaviours

- Status: accepted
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
