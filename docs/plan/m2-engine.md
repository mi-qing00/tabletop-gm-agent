# M2: Engine

Given an actor and an authored action, the engine resolves it completely (rolls, rules, state
changes, outcome labels) with no model involved. Players never talk to the engine: the M4 turn
pipeline does, through one entry point (ADR 0026). There is no CLI in this milestone.

**Done when** a scenario test plays the whole v5 adventure through `Engine.act` with seeded dice
(walk to Odo, buy the sword, wield it, go to the gate, open it, go east, fight the goblin) and
ends with the goblin defeated.

**Out of scope:** CLI, sessions and saves (M4), prompts and agents (M3), policy enforcement (the
M3 validator; M2 calls an allow-all hook).

## Ground rules

- Start from `main` after the M1.5 pull request is merged. Branch: `m2-engine-v2`.
- The old `m2-engine` branch is reference only. A task may port code from it only where that code
  meets this plan exactly; it may not port anything this plan leaves out (CLI, sessions,
  placeholder strings).
- One commit per task, prefixed with its id (`T4: ...`). All six checks in `CLAUDE.md` pass after
  every task.
- Unit tests build small states in code. Only T13's scenario test reads `content/`.
- Every refusal has a reason code and a test.
- If this plan is unclear or conflicts with an ADR, stop and ask in the PR. Do not choose.

## Priorities

| Priority | Tasks |
| --- | --- |
| P0 | T1 to T13 |
| P1 | T14 golden replays |
| P2 | T15 `contest` and `save` |

## Task order

Each task needs the ones listed after it:

| Task | Needs |
| --- | --- |
| T1 to T4 | nothing (any order) |
| T5 formulas | T2, T4 |
| T6 effects | T3, T4 |
| T7 outcome records | T2 |
| T8 resolve and check | T5, T6, T7 |
| T9 attack | T8 |
| T10 combat turns | T6, T9 |
| T11 actions | T6, T8 |
| T12 engine | T10, T11 |
| T13 scenario | T12 |

---

## T1. Strict YAML and exported schemas (ADR 0020)

**Build**

- In `ruleset/yaml_loader.py`, load YAML 1.1 implicit booleans (`yes`, `no`, `on`, `off`, any
  case) as strings; only `true` and `false` are booleans. Duplicate-key rejection stays.
- `uv run python -m tabletop_gm.ruleset.schemas` writes JSON Schema for every content model to
  `schemas/` (ruleset files, entity, world, actions). CI fails if `schemas/` is out of date.
- `README.md`: a short section on editor setup (the YAML language server and the schema files).

**Acceptance**

- `name: no` loads as the string `"no"`; `open: true` loads as `True`.
- Changing a content model without regenerating `schemas/` fails a test.

---

## T2. Translation layer (ADR 0001)

**Build**

- `labels.yaml` gains numbers, which are never shown to models:
  - Inbound sets carry `modifier`: `circumstance` (favourable -5, standard 0, desperate +5) and
    `attitude` (hostile +5, wary +2, neutral 0, friendly -2, charmed -5), both applied to
    difficulty.
  - Outbound sets carry thresholds, highest first: `health` (by fraction of max hp: healthy,
    hurt, badly_wounded, near_death, defeated at 0), `margin` (roll minus difficulty: easily,
    succeeded, barely_failed, failed, badly_failed) and `blow` (damage as a fraction of max hp:
    grazing, solid, heavy).
- `src/tabletop_gm/ruleset/translate.py`:
  - `to_number(set_name, label) -> int`;
  - `to_label(set_name, value, *, of: int | None = None) -> str` (`of` is the maximum for
    fraction-based sets);
  - `options(set_name) -> list[Option]`: names and descriptions only, for prompts.
- The loader rejects an outbound set whose thresholds leave a gap or overlap, naming the set.

**Acceptance**

- Every hp value from 0 to max maps to exactly one health label; 0 is `defeated`, and 1 is never
  `defeated`.
- `options()` output contains no digits.
- A set with a gap fails at load.

---

## T3. Shared conditions (ADR 0023)

**Build**

- `src/tabletop_gm/core/conditions.py`: a Pydantic union of condition types: `attribute`
  (`entity`, `name`, `equals`), `actor_has` (`item`), `has_tag` (`entity`, `tag`), `actor_is`
  (`entity`), `all`, `any`, `not`.
- `evaluate(condition, state, actor) -> ConditionResult` with `holds: bool` and, when it does not
  hold, `failed`: the innermost part that failed, as a short structured record.
- A lint rule: every entity, item and tag a condition names exists.

**Acceptance**

- Each condition type: a test where it holds and one where it fails.
- `all` reports the first failing part; `any` reports that none held; `not` reports its inner part.
- A condition naming an unknown entity is a lint error naming the file.

---

## T4. Entity and content model (ADR 0021, 0022, 0023)

**Build**

- `Entity` gains `inventory: tuple[EntityRef, ...] = ()` and, for locations,
  `exits: Mapping[str, Exit]` (read-only, like other collections). `Exit` has `to`,
  `requires: Condition | None` and `blocked_by: EntityRef | None`.
- Remove `exit_*` relations from the model, the content and the lint rules.
- `ruleset.yaml` gains the proficiency table by level. `skills.yaml` maps skills to abilities.
  Characters gain `level` (attribute, default 1) and `proficiencies: tuple[str, ...]`.
- `src/tabletop_gm/ruleset/stats.py`: `modifier(score)`, `ability_mod(entity, ability)`,
  `proficiency_bonus(entity, ruleset)`, `skill_bonus(entity, skill, ruleset)`.
- `GameState.holder_of(item_id) -> str | None` (the character whose inventory holds it) and
  `GameState.where_is(item_id)` (holder or location).
- Content for the v5 adventure:
  - `pc.traveler`: `coins: 10`, level 1, two skill proficiencies.
  - `npc.odo` in `loc.square`: inventory `[item.sword]`, `coins: 0`.
  - `item.sword`: `price: 10`, `damage: "1d8"`, `finesse: false`.
  - `feat.gate` in `loc.gate_road`: `open: false`.
  - `loc.gate_road` exit east to `loc.cave`, requiring the gate open, `blocked_by: feat.gate`.
  - `npc.goblin` in `loc.cave`: hostile attitude, `behaviour: aggressive`, a stat block, and
    `item.knife` in its inventory and `wielding` relation.
- Lint rules: each item is in exactly one inventory or one location; `wielding` names an item in
  the wielder's inventory; proficiencies are known skills; `level` is 1 to 20.

**Acceptance**

- `proficiency_bonus` follows the table for levels 1 to 20; `modifier` matches the D&D table for
  scores 1 to 30.
- An item both in an inventory and in a location is a lint error, and so is an item in neither.
- The shipped world lints clean.

---

## T5. Formulas as structured terms (ADR 0001)

**Build**

- `src/tabletop_gm/ruleset/formula.py`: a formula is a list of terms, a Pydantic union:
  `const`, `ability_mod` (`of: actor | target`, `ability`), `skill_bonus` (`of`, `skill`),
  `proficiency` (`of`), `table` (`set`, `key`: a label set looked up by a bound value). Evaluating
  gives a `Total`: the sum and a `working` list of `(term, value)`.
- `content/rulesets/basic/difficulty.yaml`: the opposed check difficulty (10 + target's opposing
  ability modifier + target's attitude modifier + circumstance modifier) and the unopposed one
  (a fixed base by circumstance).

**Acceptance**

- Each term type has a test; an unknown term type fails at load, naming the file.
- The working always sums to the total.

---

## T6. Core effects (ADR 0014, 0022, 0023)

One module and one test file each. All return changed copies.

| Effect | Does | Refuses with |
| --- | --- | --- |
| `move` | `toward` an entity in the same location: closes one band (far to near to engaged). Or `through` an exit: changes location; the mover starts `far` from everything there | `unknown_exit`, `exit_blocked` (with the failed condition and `blocked_by`), `already_engaged`, `different_location` |
| `set_tag` / `remove_tag` | Adds or removes a tag defined in the ruleset, with optional `until_turn` | `unknown_tag`, `not_tagged` |
| `set_attribute` | Sets an attribute within bounds: hp within 0 and max_hp, attitude on the scale, `open` boolean | `out_of_bounds`, `unknown_attribute` |
| `transfer` | Moves an item between inventories, or between an inventory and the actor's location | `not_held`, `not_here` |
| `pay` | Moves coins between characters | `not_enough_coins` |
| `wield` | Sets the actor's `wielding` relation to an item in its inventory | `not_held` |
| `damage` (exists) | Adds the `defeated` tag when hp reaches 0 (ADR 0021) | as now, plus `already_defeated` |

**Acceptance**

- One test per success and one per refusal reason.
- Moving east from the gate road is refused while the gate is closed, with `blocked_by` set to
  `feat.gate`, and succeeds after `set_attribute open: true`.
- hp and attitude never leave their bounds (parametrised tests).

---

## T7. Outcome records (ADR 0026)

**Build**

- `src/tabletop_gm/core/outcome.py`: `Outcome` with `procedure`, `actor`, `target`, `outcome`
  (success or failure), `critical`, `rolls`, `working`, `margin` (label), `effects` (the effect
  results), and `health` (for every entity touched: label before and after).
- A function that builds the health part from two states using the translation layer.

**Acceptance**

- An `Outcome` serialises to JSON and back unchanged.
- Health labels come from the translation layer, never computed separately.

---

## T8. `Resolve` node; `automatic` and `check` (ADR 0003, 0008)

**Build**

- `effects/tree.py`: `Resolve` with `procedure`, `params`, `on_success`, `on_failure`, and
  optional `on_critical_success` / `on_critical_failure`, which fall back to the normal branch.
- The interpreter runs the procedure, records a `resolution` event holding the `Outcome`, then
  runs the chosen branch.
- `procedures/automatic.py`: success, no roll.
- `procedures/check.py`: d20 + skill bonus vs a difficulty from `difficulty.yaml`. A natural 20
  is a critical success and a natural 1 a critical failure, whatever the totals.
- Dice notation in `core/dice.py`: `roll_notation("2d6+1")`, with doubled dice on request.

**Acceptance**

- `Dice(replay=[20])` always succeeds and `Dice(replay=[1])` always fails.
- A missing critical branch runs the normal branch.
- The `resolution` event's working matches its total.

---

## T9. `attack` procedure (ADR 0021)

**Build**

- d20 + ability modifier (strength, or dexterity for finesse weapons) + proficiency vs the
  target's `ac`. Requires `engaged`; refuses `not_engaged` and `target_defeated`.
- On a hit, the procedure adds a `damage` leaf: the wielded item's dice (unarmed: 1 + strength
  modifier) plus the ability modifier. A critical hit doubles the dice, not the modifier.
- The `Outcome` gains the `blow` label on a hit.

**Acceptance**

- Seeded attacks give the same results every run.
- A critical hit rolls twice the dice.
- Attacking from `near` is refused.
- Reaching 0 hp adds `defeated`.

---

## T10. Combat turns and behaviours (ADR 0024, 0025)

**Build**

- `GameState.combat: Combat | None`: `order`, `round`, `current`, and `used` (move, action) for
  the current actor.
- `procedures/initiative.py`: d20 + dexterity modifier; ties by dexterity score, then id.
- Start and end rules from ADR 0024, checked by the engine after every action.
- Spending: an action's declared cost is checked against `used`; `dash` converts the action into a
  second move. The turn ends when both are used or on `end_turn`.
- `src/tabletop_gm/behaviours/` (a new package between `procedures` and `turn` in the
  import-linter layers): a `Registry` of behaviour functions; `aggressive` closes on the nearest
  hostile target, then attacks.

**Acceptance**

- Same seed, same initiative order; ties resolved by dexterity, then id.
- Walking from `near` to `engaged` and attacking is one turn; a second attack in the same turn is
  refused with `no_action_left`.
- Dashing from `far` to `engaged` leaves no action.
- Combat starts when the goblin is `near` the traveler and ends when it is `defeated`.
- `aggressive` returns `walk` until engaged, then `attack`.

---

## T11. Authored actions with structured bindings (ADR 0027)

**Build**

- `src/tabletop_gm/ruleset/actions.py` holds the action file model; `instantiate` lives in
  `src/tabletop_gm/effects/actions.py`, because the tree types are in `effects` (the action file model (`name`, `description`, `cost`,
  typed `params`, `tree`), the binding-term union (`param`, `param` + `attribute`, `param` +
  `relation`, `holder_of`), and `instantiate(action, args, state) -> Node`.
- `content/rulesets/basic/actions/`: `walk`, `go`, `open`, `buy`, `wield`, `attack`, `dash`,
  `end_turn`.
- A lint rule: every binding names a declared parameter, and attributes and relations are
  well-formed.

**Acceptance**

- `buy` with too few coins is refused with `not_enough_coins` and changes nothing.
- An argument of the wrong kind (an item where a character is expected) is refused before
  anything runs.
- A binding naming an undeclared parameter fails lint, naming the action file.

---

## T12. Engine entry point (ADR 0026)

**Build**

- `src/tabletop_gm/engine.py` (above `behaviours`, below `turn` in the layers): `Engine` built
  from a ruleset and a world, with:
  - `act(state, actor, action, args, dice) -> TurnOutcome`: instantiate, check the turn's cost,
    call the policy hook (allow-all, with
    `# TODO(qing): M3 - replace with the validator (ADR 0012).`), run in a `TurnTransaction`,
    apply the combat start and end rules, commit or roll back;
  - `next_turn(state, dice) -> list[TurnOutcome]`: advance combat and run scripted creature turns
    until a player-controlled actor is current or combat ends.
- `TurnOutcome`: `state`, `events`, `outcomes`, `refusal`, and `combat` (whose turn it is and what
  they may still do).

**Acceptance**

- A refused action returns the original state object and records no events.
- After the traveler's turn, `next_turn` runs the goblin's turn and returns its outcomes.

---

## T13. The v5 adventure as a scenario test

**Build**

- `tests/scenarios/v5_adventure.yaml`: a seed and a list of player actions; creature turns come
  from `next_turn`.
- `tests/scenarios/test_scenarios.py`: loads the real `content/`, plays the list through `Engine`
  and asserts the expected end state.

**Acceptance**

- The scenario ends with `npc.goblin` defeated, the traveler holding the sword with 0 coins, and
  the gate open.
- Moving east before opening the gate is refused with `exit_blocked` inside the scenario.

---

## T14. Golden replays (P1, ADR 0005, 0006)

**Build**

- Recording a scenario writes the actions, the rolls and the resulting events to
  `tests/replay/golden/<name>.jsonl`.
- Replaying runs the same actions with `Dice(replay=...)` and compares events one by one.

**Acceptance**

- Changing any effect's behaviour fails the replay, naming the first differing event.

---

## T15. `contest` and `save` (P2)

**Build**

- `procedures/contest.py`: both sides roll their skills; the higher total wins; ties go to the
  defender.
- `procedures/save.py`: the target rolls an ability against 8 + the actor's proficiency + ability
  modifier.

**Acceptance**

- Seeded results are stable; ties go to the defender.

---

## T15 decisions (2026-12-05)

- Neither `contest` nor `save` has criticals (as in 5e).
- `contest` takes the defender's skill as its own parameter.
- `success` is from the actor's side, as in every other procedure: the effect lands when the
  target fails its save or loses the contest.
- `save` takes the ability that sets the difficulty as a parameter: 8 + the actor's proficiency
  + that ability's modifier.

---

## Review fixes (before merging M2)

Found in review. Do these on `m2-engine-v2`, one commit each, before the pull request is merged.

### R1. Append-only resolution events (ADR 0026 amendment)

- Record `resolution` before the branch and `resolution_settled` after, sharing a
  `resolution_id`. Never modify an appended event.
- **Acceptance:** a test fails if any event in the log changes after it is appended. The golden
  replay is re-recorded and passes.

### R2. Creature refusals are returned (ADR 0025 amendment)

- **Acceptance:** a behaviour that returns an illegal action produces a `TurnOutcome` from
  `next_turn` carrying the refusal reason and the behaviour's name; the creature's turn still
  ends.

### R3. The policy hook calls `policy_for` (ADR 0026 amendment)

- **Acceptance:**
  - attacking Odo (`protected`) is refused with `not_allowed`, returns the original state and
    starts no combat;
  - attacking a defeated creature is refused the same way.

### R4. Hostile actions make their targets hostile (ADR 0024)

- An allowed hostile action sets each targeted creature's `attitude` to `hostile` before the
  combat rules run. Until M2.5, "takes part" uses bands: `near` or `engaged`.
- **Acceptance:** attacking a neutral, unprotected creature turns it hostile and starts combat,
  which lasts until it is defeated.

### R5. Hostile effects and procedures name their target `target`

- The policy check (R3) and the hostile-turning rule (R4) find the target by the parameter name
  `target`. Registering an effect or procedure in the `hostile` category fails unless its params
  model has a `target` field.
- **Acceptance:** a test registers a hostile effect without `target` and expects an error at
  registration.

---

## Finishing

- `README.md`: layout and milestones match the code.
- `docs/plan/README.md`: mark M2 done and link the pull request.
- The PR description lists each task and how its acceptance criteria were met.
