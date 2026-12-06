# 0028. Space at three scales; scenes have geometry

- Status: accepted; superseded in part by ADR 0031 (`area`, `terrain`, positions) and ADR 0030 (site and scene)
- Date: 2026-12-05
- Supersedes: the range-band part of ADR 0011

## Context

ADR 0011 placed entities in locations and measured distance inside a location with three range
bands: `engaged`, `near` and `far`. Building M2 showed two limits:

- **No scale.** `far` means the same across a closet and across a field.
- **No numbers for D&D rules.** Speed (30 ft), dash (60 ft), reach (5 ft), weapon ranges and area
  sizes are all in feet, and none of them fit three steps.

Two more needs are coming: large places (a city made of streets and buildings), and obstacles and
line of sight (a pillar, a door, cover).

## Decision

**Three scales.**

| Scale | Example | Representation |
| --- | --- | --- |
| Region | the road from Thornfield to the hills | a graph of sites with travel times (later) |
| Site | Thornfield, a dungeon | a location with child locations, joined by exits |
| Scene | the square, the tavern, the cave | a location with no children; it has geometry |

- A location names its site with a `parent` relation. A location that is a parent is a site: it
  has no `area`, and nothing stands in it directly.
- Only scenes have geometry, positions and combat. Every scene has an `area`; a scene is at most
  300 ft on each side.

**Geometry is a hidden 5-ft grid.** Authors write feet; every coordinate and size is a multiple
of 5, and the engine works with whole numbers only. Axes: `x` grows east and `y` grows south;
`[0, 0]` is the scene's north-west corner.

- `area`: a list of rectangles `[x, y, width, depth]`. The scene is their union; everything
  outside is wall.
- `terrain`: rectangles with a `type`. The only type for now is `difficult` (ADR 0029).
- **Features** are entities with a `footprint` rectangle and `blocks: {movement, sight}` (booleans)
  or `cover: half | three_quarters`. An optional `blocks_while` condition (ADR 0023) limits when
  the feature blocks, so a door blocks only while it is closed.
- **Positions.** Characters, creatures and items lying in a scene have `position: [x, y]`, the
  north-west corner of the square they occupy. Items in an inventory have no position. Creatures
  are one square each for now.
- **Exits** gain `at: [x, y]`, a square on the edge of the area. Exits come in pairs: arriving
  through an exit puts the mover on the destination's exit that leads back, or the nearest free
  square to it.

**Distance** between two squares is the larger of the east-west and north-south gaps, in feet:
every diagonal step costs 5 ft, the D&D 5e default.

**Models never see coordinates.** The translation layer (ADR 0001) gives an outbound `distance`
label set: `engaged` (5 ft or less), `near` (up to 30 ft), `far` (up to 120 ft) and `distant`
(beyond). Cover and visibility have labels too (ADR 0029).

**Range bands are no longer stored.** `GameState.bands` and `bands.yaml` are removed; a band is
now a label computed from two positions.

## Consequences

- Speed, reach, range and area rules work in D&D numbers, and agents still choose and read
  labels.
- Big places are sites made of scenes, so no calculation ever covers a whole city.
- Every entity in a scene needs a position, checked by lint.
- Out of scope for now: walls that are not rectangles, elevation and flying, creatures larger
  than one square, area-of-effect shapes. Positions and the grid leave room for all of them.
