# 0029. Movement, pathfinding and sight

- Status: accepted
- Date: 2026-12-05

## Context

With positions on a hidden grid (ADR 0028), the engine must decide how creatures move around
obstacles and what they can see. Models choose intents ("toward the goblin"), never squares
(ADR 0001), so the engine needs a deterministic way to turn an intent into a path. Sight decides
attacks, cover, who joins combat (ADR 0024) and, from M3, what agents are told.

## Decision

### Movement

- Characters have a `speed` attribute in feet; the ruleset gives the default (30).
- **Pathfinding** is A\* over 5-ft squares, in 8 directions:
  - every step costs 5 ft, diagonal or not; a step into `difficult` terrain costs 10 ft;
  - walls and features that block movement cannot be entered, and a diagonal step may not cut
    the corner of one;
  - a mover may pass through a creature that is not hostile to it, but not a hostile one, and
    may not end on an occupied square. A player and a GM creature whose `attitude` is `hostile`
    are hostile to each other; every other pair may pass through each other;
  - among paths of equal cost, the one whose squares stay closest to the straight line from
    start to goal wins (a second sort key in A\*); remaining ties are broken in a fixed
    neighbour order (north, then clockwise), so the same state always gives the same path.
- **Intents** (parameters of the `move` effect):
  - `toward`: to the nearest square within reach of an entity (5 ft by default);
  - `away_from`: to the reachable square farthest from an entity;
  - `through`: to an exit's square and out through it.
- **Budget.** In combat a move is cut off at the movement left (ADR 0024). Out of combat there is
  no limit, but movement stops at the first square where combat would start.
- The move's event (`effect.move`) records the whole path, the feet spent and `stopped_short`
  (true when the budget ran out first). That leaves room for opportunity attacks later and gives
  the narrator something to describe.
- **Routes between scenes** in one site follow the exit graph: breadth-first (fewest exits),
  ties by exit direction in alphabetical order, out of combat only.

### Sight

- `sees(state, a, b) -> Sight` draws a line between the centres of the two squares, with
  whole-number steps.
  - Any square on the line that blocks sight (wall, or a feature that blocks sight) means not
    visible.
  - Otherwise, the highest cover of any feature crossed applies: `half` (+2 AC) or
    `three_quarters` (+5 AC). The two end squares do not count.
  - The line is always drawn in one fixed direction between the pair, so `sees(a, b)` and
    `sees(b, a)` always agree.
- `visible_from(state, viewer) -> frozenset[str]`: every entity in the viewer's scene that the
  viewer sees.
- In M2.5 every scene is lit and sight has no range limit; only walls and features matter.

### Uses in M2.5

- An attack needs the target within reach, or within a ranged weapon's `range`, and visible.
  Ranged weapons use dexterity, as in 5e. Cover adds to the target's AC.
- Who joins combat uses `sees` and distance (ADR 0024).

### The path forward for sight

The interface stays `sees` and `visible_from`; later inputs are added inside them.

1. **Field of view.** When scenes get busy, compute everything a viewer can see in one sweep with
   symmetric shadowcasting and cache it by scene, viewer square and blocker state. Each question
   becomes a set lookup.
2. **Sight range:** a radius around the viewer (darkvision 60 ft, fog).
3. **Light:** a radius around each light source, blocked by walls; computed with the same
   field-of-view sweep.
4. **Hidden:** a stealth check sets a `hidden` tag; this is not geometry.
5. **Agents see only what the player sees** (M3): the context builder lists `visible_from` the
   player.

## Consequences

- "Walk up to the goblin" finds its own way around the pillar; agents never deal with squares.
- Results are deterministic and replayable.
- At our scale (scenes of at most 3,600 squares, tens of entities), pathfinding and line checks
  take well under a millisecond each, so no caching is needed yet.
- Out of scope for M2.5: opportunity attacks, creatures giving cover, light, sight range,
  stealth, and long range for ranged weapons (it needs disadvantage).
