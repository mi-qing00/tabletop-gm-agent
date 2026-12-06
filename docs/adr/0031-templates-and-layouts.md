# 0031. Templates and layouts

- Status: accepted
- Date: 2026-12-05
- Supersedes: `area`, `terrain` and per-file `position` from ADR 0028

## Context

ADR 0028 described a location's floor as a union of rectangles (`area`), with terrain
rectangles and a `position` in each entity's own file. World building needs the same objects
many times (tables, pillars, wall sections, goblins), and authors think of a room as "this size,
with these things in these places". Game engines solve this with prefabs: an object defined once
and placed as many times as needed.

## Decision

**Templates.** A template is a reusable entity definition in `content/templates/` (or a world's
own `templates/` folder): a table, a wall section, a goblin. Its id starts with `tpl.`. It has
every field an entity has, plus a `size` for features (the footprint in feet when facing north).

**Locations.** A location may have a `parent` (the location containing it). A location that
can hold things on a grid has a `size: [width, depth]` in feet; outside that box is wall. A
location without a `size` only groups others (Thornfield). There is no separate word for
either case.

**Layouts.** A location with a `size` has a `layout`: its starting placements.

```yaml
layout:
  - {template: tpl.wall, at: [40, 0], size: [20, 15]}         # irregular rooms: place walls
  - {template: tpl.table, at: [10, 10], facing: east}          # facing rotates the footprint
  - {template: tpl.goblin, at: [50, 30], id: npc.goblin_boss,
     overrides: {name: the goblin boss, attributes: {hp: 12}}}
  - {entity: npc.odo, at: [25, 40]}                            # a unique entity from its own file
```

- A placement names either a `template` (a new copy is made) or an `entity` (a unique entity
  defined in its own file is placed).
- `at` is the north-west corner of the placed footprint, after rotation. `facing` is `north`
  (default), `east`, `south` or `west`; east and west swap width and depth.
- `size` may override a feature template's footprint (walls). `overrides` has the same shape
  as an entity file (`name`, `notes`, `attributes`, `tags`, ...); each key given replaces the
  template's value, and mappings such as `attributes` are merged key by key.
- Copies get the placement's `id`, or an id minted by the `IdFactory` (ADR 0016) with the
  template's name as the slug (`npc.goblin_1`), in file and layout order, so ids are
  deterministic. A placement `id` that is already taken makes loading fail, naming the
  location file; lint reports it too.
- A template's inventory may list templates; each copy gets its own instances of them.

**The layout is the starting setup; the game state holds live positions.** Loading a world
turns layouts into entities with positions. Nothing writes back to the layout.

**Terrain types are dropped for now.** A later template may make its squares cost double
(rubble).

## Consequences

- Authors reuse objects and place them like map editor stamps; three goblins are one template
  placed three times.
- Walls are ordinary features, so irregular rooms need no special shape format.
- The world loader gains an instantiation step that tests can call directly.
- Lint checks placements: inside the location's size, not overlapping a blocking footprint, no
  two characters on one square, templates and entities exist, each unique entity placed once.
