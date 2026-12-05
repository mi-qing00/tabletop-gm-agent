# 0009. Entities as data with a controller; no player singleton

- Status: accepted
- Date: 2026-12-04

## Context

v4 and v5 hard-coded a `PLAYER` constant throughout the engine, which blocks more players and
special-cases the player in every rule.

## Decision

Every game thing is one `Entity` (id, kind, attributes, tags, notes, relations, policies,
provenance) with no rule logic. Characters have a `controller`: player or gm. The turn pipeline
takes an actor id.

## Consequences

- Single player now; more players later means more player-controlled entities, not a rewrite.
- Kinds differ by attributes, not subclasses, so there is no inheritance tree to maintain.
