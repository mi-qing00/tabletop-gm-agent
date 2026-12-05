# 0011. Map: a location graph with range bands

- Status: superseded by ADR 0023 (exits) and ADR 0028 (scenes and positions)
- Date: 2026-12-05

## Context

v4 used a grid of coordinates. Models cannot reason reliably about coordinates, and giving every
cell an id would be unmaintainable. Tabletop play mostly describes space as places and rough
distances ("theatre of the mind").

## Decision

Locations are meaningful places (the square, the gate road, the cave), each a `location` entity.
Exits are relations between locations (`exit_east: loc.gate_road`). Inside a location, the
distance between two entities is a range band: `engaged` (within reach), `near` (a few steps) or
`far` (across the place). Rules read bands through ruleset formulas: melee needs `engaged`; one
move closes one band.

## Consequences

- Models read and choose labels, never coordinates (ADR 0001).
- A world needs a handful of location files, not a grid.
- Flanking, cover, line of sight and area shapes are out of scope. A tactical grid can be added
  later as an optional layer inside one location.
