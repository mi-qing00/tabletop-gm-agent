# 0024. Combat turns: initiative, a move and an action

- Status: accepted
- Date: 2026-12-05

## Context

v4 allowed one action per round. D&D allows a move and an action, which lets a character walk up
and strike in one turn. Out of combat, v5 let one message do several things in sequence.

## Decision

- **Initiative:** d20 + dexterity modifier; ties by dexterity score, then by id, so the order is
  deterministic.
- **One turn in combat:** one move (one range band, or through one exit) and one action. The
  action may be spent on a second move ("dash"). Each authored action declares its cost:
  `move`, `action` or `free`. The turn ends when the actor has used both, or ends it explicitly.
- **Combat starts** when a hostile action happens, or when a creature whose attitude toward the
  player is `hostile` comes `near` or closer. It **ends** when no hostile creature that is not
  `defeated` remains in the location.
- **Out of combat** there is no initiative and no move or action limit: one player message may run
  several actions in order.
- Combat state lives in `GameState.combat`: the order, the round, the current actor, and what the
  current actor has used.

## Consequences

- Walking up and attacking is one turn; dashing is a choice with a cost.
- The turn pipeline (M4) asks the engine whose turn it is and what they may still do.
