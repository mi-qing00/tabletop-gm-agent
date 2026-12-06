# 0024. Combat turns: initiative, movement and an action

- Status: accepted (amended 2026-12-05: movement in feet, who joins, hostile actions, turn end;
  targets of hostile actions always take part); superseded in part by ADR 0032 (turn structure
  in every mode)
- Date: 2026-12-05

## Context

v4 allowed one action per round. D&D allows movement and an action, which lets a character walk
up and strike in one turn. Out of combat, v5 let one message do several things in sequence.

The first version of this ADR left four things open, found while building M2: how `dash` and
`end_turn` are marked, what happens when you attack someone who is not hostile, which creatures
take part when several are nearby, and how distance works once positions replace range bands
(ADR 0028).

## Decision

**Initiative.** d20 + dexterity modifier; ties by dexterity score, then by id, so the order is
deterministic.

**One turn in combat.**

- Movement up to the actor's `speed` in feet (ADR 0029). It may be split, before and after the
  action.
- One action. Each authored action declares its cost: `move`, `action` or `free`.
- An action file may set `grants_move: true` (dash: the action adds the actor's speed again) or
  `ends_turn: true` (end_turn).
- The turn ends when the actor uses an action with `ends_turn`, or has no action and no movement
  left. Any other action in a finished turn is refused with `not_your_turn`. Within the turn, a
  second action is refused with `no_action_left` and a move with no feet left with
  `no_movement_left`.

**Hostile actions.** An action in the `hostile` category is checked against the target's policy
first (ADR 0012, ADR 0026); a forbidden one is refused and changes nothing, so it cannot start
combat. An allowed one makes each creature it targets `hostile` (its `attitude`), if it was not
already. Attacking a neutral guard turns the guard against you.

**Who takes part.** Players in the scene take part, and so does every creature an allowed
hostile action targeted, whatever the distance: a goblin shot from 60 ft is in the fight. Any
other hostile creature takes part when it is in the player's location, not `defeated`, within
`join_distance` (30 ft) of a **player character** taking part and can see them (ADR 0029).
(Amended 2026-12-05: the rule anchors on player characters, so a goblin that sees only an
attacked rat does not join; reacting to fights elsewhere is the `harmful_in_view` trigger,
ADR 0033.) Groups join through triggers: a goblin that sees its friend attack the player
joins through `harmful_in_view: join_combat`, so no repeated joining step is needed.

**Durations belong to one combat** (amended 2026-12-05). A timed tag stores `until_round`, a
round of the current fight; the round counter restarts at 1 for each new combat. When combat
ends, every timed tag ends. Freeform cannot set durations until a time system exists.

**Combat starts** after an allowed hostile action, or when any hostile creature qualifies to take
part. Out of combat, movement stops at the first square where combat would start (ADR 0029).

**Joining later.** At the end of each round, every hostile creature that now qualifies joins: it
rolls initiative and is placed in the order by its roll, with the usual tie rules.

**Combat ends** when no participant that is hostile and not `defeated` is in the player's scene.

**Out of combat** there is no initiative and no movement or action limit: one player message may
run several actions in order.

Combat state lives in `GameState.combat`: the order, the round, the current actor, and what the
current actor has used (feet moved, feet allowed, whether the action is used).

## Consequences

- Walking up and attacking is one turn; dashing is a choice with a cost.
- Combat follows sight and distance, so a goblin behind a pillar may not notice you yet.
- Allies of an attacked creature do not turn hostile on their own. That needs an `allies` relation
  and a behaviour; it is an open question for after M3.
- The turn pipeline (M4) asks the engine whose turn it is and what they may still do.
