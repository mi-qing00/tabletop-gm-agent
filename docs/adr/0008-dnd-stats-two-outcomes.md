# 0008. D&D-style stat sheet; two outcomes with critical hooks

- Status: accepted
- Date: 2026-12-04

## Context

Checks need modifiers, so the character model has to be chosen first.

## Decision

Characters carry the six D&D abilities (str, dex, con, int, wis, cha), with modifier
(score - 10) // 2, plus hp, max_hp and ac. Procedures start with two outcomes, success and failure.
A natural 20 or 1 marks the outcome critical; rulings may fill optional critical slots, and
otherwise the ruleset's default amplification applies. Initiative stays round-based, computed from
each party's stat sheet.

## Consequences

- Monsters and NPCs use the same stat block as the player.
- A third outcome level later is a YAML change plus one optional slot.
