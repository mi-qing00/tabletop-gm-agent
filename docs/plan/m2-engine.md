# M2: Engine

The engine resolves actions without any model: rolls, checks, attacks, movement, trades, and the
translation between labels and numbers. By the end, the v5 adventure (walk to Odo, buy the sword,
open the gate, fight the goblin) can be played with typed commands and seeded dice.

Branch: `m2-engine`. One commit per task, prefixed with the task id (`T3: ...`). After each task,
all six checks in `CLAUDE.md` pass **and the task's `Run it` commands work as shown**.

Priorities (from the milestone plan): P0 is T0 to T7; P1 is T8; P2 is T9.

## Rule for every task: it ends runnable

Each task adds or extends a `gm` subcommand that shows the new component working on the real
content. The `Run it` block lists the commands and what they print (exact numbers depend on the
seed; the shape must match). `tests/cli/test_demos.py` runs every documented command through
`tabletop_gm.cli.main(argv)` and checks its key lines, so a demo that breaks fails CI.

---

## T0. The `gm` command (P0)

**Build**

- `src/tabletop_gm/cli/` (the top layer: add it above `turn` in the import-linter layers).
  `main(argv)` with argparse subcommands; `pyproject.toml` script `gm = "tabletop_gm.cli:main"`.
  Keep `gm-lint` as an alias of `gm lint`.
- `gm lint [content/]`: the existing linter.
- `gm show [--world thornfield]`: the world's starting state, one line per entity, the compact
  format agents will read later:
  `- npc.odo (Odo) character, gm, 8/8 hp [protected] in loc.square; near pc.traveler`.
- `gm run TREE.yaml [--seed N] [--commit]`: parses a tree with `parse_tree`, runs it in a
  `TurnTransaction`, and prints each effect result, the events, and a state diff (only entities
  that changed, before and after). Without `--commit` it rolls back and says so.
- `gm policy ENTITY POLICY`: the policy value and where it came from, showing the precedence
  from ADR 0012: `npc.odo hostile: forbid (from tag protected)`.
- `gm prompt ROLE [--set BLOCK.on=false ...]`: builds the prompt for a role from its
  `prompt.yaml` and prints it, with a header line listing the blocks that were on, the size and the
  hash. Until real roles exist (M3), use a small `demo` role in `src/tabletop_gm/agents/demo/`
  with two blocks (`scene`, `labels`); no model is called.
- Content: add `npc.goblin` (hp 7, ac 13, str 8, dex 14 ...) in `loc.cave`.
- Examples in `examples/trees/`: `hit_goblin.yaml` (one `damage`), `two_hits.yaml` (a
  `sequence`), `bad_target.yaml` (refused).

**Run it**

```bash
uv run gm show
uv run gm run examples/trees/hit_goblin.yaml
uv run gm run examples/trees/bad_target.yaml
uv run gm policy npc.odo hostile
uv run gm prompt demo
uv run gm prompt demo --set labels.on=false
```

```text
- pc.traveler (the traveler) character, player, 10/10 hp in loc.square; near npc.odo
- npc.odo (Odo) character, gm, 8/8 hp [protected] in loc.square; near pc.traveler
...
effect.damage  npc.goblin hp 7 -> 4
changed: npc.goblin  hp: 7 -> 4
rolled back (use --commit to keep)
REFUSED unknown_target: there is no npc.nobody (node: root)
npc.odo hostile: forbid (from tag protected)
prompt demo  blocks: scene, labels  size: 812  hash: 3f9a...
prompt demo  blocks: scene  size: 455  hash: 81c0...
```

**Acceptance**

- `gm show` lists every entity in the world, in id order.
- A refused tree prints the reason and leaves no change.
- `test_demos.py` exists and runs these commands.
- Turning a block off with `--set` changes the printed blocks, size and hash.

---

## T1. Translation layer (P0, ADR 0001)

**Build**

- `labels.yaml` gains numbers, never shown to models:
  - Inbound sets: `circumstance` (`modifier`: favourable -5, standard 0, desperate +5);
    `attitude` (`modifier` on difficulty: hostile +5, wary +2, neutral 0, friendly -2,
    charmed -5).
  - Outbound sets, by thresholds: `health` (by hp fraction: healthy, hurt, badly_wounded,
    near_death, defeated), `margin` (easily, succeeded, barely_failed, failed, badly_failed),
    `blow` (grazing, solid, heavy, by damage as a fraction of max hp).
- `src/tabletop_gm/ruleset/translate.py`:
  - `to_number(set_name, label) -> int` (inbound).
  - `to_label(set_name, value, *, of=None) -> str` (outbound; `of` is the maximum for fractions).
  - `options(set_name) -> list[tuple[str, str]]`: names and descriptions only, for prompts.
- The loader checks that every outbound set covers its whole range with no gap or overlap.
- `gm labels [SET] [--numbers]` and `gm label SET VALUE [--of MAX]`.

**Run it**

```bash
uv run gm labels circumstance
uv run gm labels circumstance --numbers
uv run gm label health 3 --of 10
```

```text
favourable  the situation helps: good tools, time, leverage or goodwill
...
favourable  -5
badly_wounded
```

**Acceptance**

- Every hp from 0 to max maps to exactly one health label; 0 is `defeated`.
- `options()` output contains no digits.
- A label set with a gap fails at load, naming the set.

---

## T2. Stat sheet helpers and skills (P0, ADR 0008)

**Build**

- `content/rulesets/basic/skills.yaml`: skill -> ability (persuasion: cha, intimidation: cha,
  deception: cha, athletics: str, acrobatics: dex, stealth: dex, perception: wis, insight: wis).
- `ruleset.yaml` gains `proficiency_bonus: 2`.
- `Entity` gains `proficiencies: tuple[str, ...] = ()`; a lint rule checks they are known skills.
- `src/tabletop_gm/ruleset/stats.py`: `modifier(score) = (score - 10) // 2`,
  `ability_mod(entity, ability)`, `skill_bonus(entity, skill, ruleset)`.
- `gm stats ENTITY`.

**Run it**

```bash
uv run gm stats pc.traveler
```

```text
pc.traveler  str 12 (+1)  dex 14 (+2)  con 12 (+1)  int 10 (+0)  wis 11 (+0)  cha 13 (+1)
skills: persuasion +3 (proficient), stealth +4 (proficient), athletics +1 ...
```

**Acceptance**

- `modifier` matches the D&D table for scores 1 to 30.
- An unknown proficiency is a lint error naming the entity file.

---

## T3. Core effects (P0)

**Build** (one module and one test file each; all return copies, ADR 0014)

- `move`: params `mover` and exactly one of `toward` (an entity in the same location: closes one
  band, far -> near -> engaged) or `through` (an exit relation such as `exit_east`: arrives `far`
  from everything there). Refuses: unknown exit, already engaged, an exit blocked by a closed
  feature (a feature in the current location with `relations: {blocks: <loc>}` and
  `attributes: {open: false}`).
- `set_tag` / `remove_tag`: tag must be defined in the ruleset; `until_turn` optional.
- `set_attribute`: bounded: `hp` within 0 and `max_hp`; `attitude` on the attitude scale;
  `open` boolean. Unknown attribute names are refused unless the entity already has them.
- `transfer`: moves an item to a new holder (relation `holder`). Refuses an item the giver does
  not hold.
- Content: `feat.gate` in `loc.gate_road` (`blocks: loc.cave`, `open: false`); `item.sword` held
  by `npc.odo` (`price: item.gold`); `item.gold` held by `pc.traveler`.
- Examples: `walk_to_odo.yaml`, `go_east.yaml`, `open_gate.yaml`, `give_gold.yaml`.

**Run it**

```bash
uv run gm run examples/trees/walk_to_odo.yaml
uv run gm run examples/trees/give_gold.yaml
```

```text
effect.move  pc.traveler toward npc.odo: near -> engaged
effect.transfer  item.gold: pc.traveler -> npc.odo
```

**Acceptance**

- Each effect: one test for success, one per refusal reason.
- `move` through an exit blocked by a closed gate refuses; after `set_attribute open: true` it
  succeeds.
- hp and attitude can never leave their bounds (parametrised tests).

---

## T4. Formulas as structured terms (P0, ADR 0001)

**Build**

- `src/tabletop_gm/ruleset/formula.py`: a formula is a list of terms, validated at load:
  `{const: 10}`, `{ability_mod: {of: actor|target, ability: wis}}`,
  `{skill_bonus: {of: actor, skill: chosen}}`, `{table: attitude, key: target.attitude}`,
  `{table: circumstance, key: chosen}`. `evaluate(formula, bindings) -> Total` where `Total` has
  the sum and a `working` string listing each term.
- `content/rulesets/basic/difficulty.yaml`: the check difficulty:
  `10 + target's opposing ability mod + attitude + circumstance`, or a fixed `base` for
  unopposed checks.
- `gm difficulty --target npc.odo --opposition wis --circumstance desperate`.

**Run it**

```bash
uv run gm difficulty --target npc.odo --opposition wis --circumstance desperate
```

```text
10 (base) + 1 (npc.odo wis) - 2 (friendly) + 5 (desperate) = 14
```

**Acceptance**

- Each term type has a test; an unknown term type fails at load naming the file.
- The working string always sums to the total.

---

## T5. `Resolve` node; `automatic`, `check` and `attack` procedures (P0, ADR 0003, 0008)

**Build**

- `effects/tree.py`: `Resolve(kind="resolve", procedure, params, on_success, on_failure,
  on_critical_success=None, on_critical_failure=None)`. A missing critical branch falls back to
  the normal one. The interpreter runs the procedure, records a `resolution` event (rolls, total,
  difficulty, working, outcome, critical, outcome labels), then runs the chosen branch.
- `procedures/automatic.py`: always success, no roll.
- `procedures/check.py`: `d20 + skill_bonus` vs `difficulty.yaml`. Natural 20: success and
  critical; natural 1: failure and critical.
- `procedures/attack.py`: `d20 + ability mod + proficiency` vs target `ac`; requires `engaged`
  for melee. On a hit it adds a `damage` leaf with the weapon's dice (attribute `damage: "1d6"`
  on the weapon item, or `1d2` unarmed) plus the ability mod; a critical doubles the dice. Dice
  notation parsed in `core/dice.py` (`roll_notation("2d6")`).
- Outcome labels from T1 (`margin`, `blow`, target `health` before and after) go in the
  resolution event.
- `gm check ACTOR SKILL [--against T --opposition ABILITY] [--circumstance C] [--seed N]` and
  `gm attack ACTOR TARGET [--seed N]`; both print the working and the labels.
- Example tree: `persuade_odo.yaml` (a `resolve` with both branches as `set_attribute` on
  attitude).

**Run it**

```bash
uv run gm check pc.traveler persuasion --against npc.odo --opposition wis --seed 3
uv run gm attack pc.traveler npc.goblin --seed 7
uv run gm run examples/trees/persuade_odo.yaml --seed 3
```

```text
check persuasion: d20 14 + 3 = 17 vs 10 + 1 (wis) - 2 (friendly) + 0 (standard) = 9 -> success (easily)
attack: d20 9 + 1 (str) + 2 (prof) = 12 vs ac 13 -> failure (barely_failed)
resolution success -> on_success: npc.odo attitude friendly -> charmed
```

**Acceptance**

- With a fixed seed, outcomes are the same every run; replaying with the recorded rolls gives the
  same state.
- A natural 20 always succeeds and a natural 1 always fails, whatever the totals (tests use
  `Dice(replay=[20])` and `Dice(replay=[1])`).
- A critical attack rolls double dice.
- An attack from `near` is refused with `not_engaged`.

---

## T6. Initiative (P0, ADR 0008)

**Build**

- `procedures/initiative.py`: `roll_initiative(actor_ids, state, dice) -> list[str]`:
  d20 + dex mod; ties broken by dex score, then by id, so the order is deterministic.
- `GameState` gains `combat: Combat | None` (`order`, `round`, `current`) with
  `start_combat` / `end_combat` effects that set it.
- `gm initiative ID ID ... [--seed N]`.

**Run it**

```bash
uv run gm initiative pc.traveler npc.goblin --seed 4
```

```text
1. npc.goblin   d20 15 + 2 = 17
2. pc.traveler  d20 11 + 2 = 13
```

**Acceptance**

- Same seed, same order; ties resolved by dex then id (test with replayed equal rolls).

---

## T7. Authored actions and a playable scene (P0, ADR 0002, 0010)

**Build**

- `content/rulesets/basic/actions/*.yaml`: one file per action, each a tree template with named
  parameters, for example:

  ```yaml
  # actions/buy.yaml
  name: buy
  description: "pay an item's price to its holder and receive it"
  params: [actor, item]
  tree:
    kind: sequence
    steps:
      - {kind: effect, effect: transfer, params: {item: "{item.price}", to: "{item.holder}"}}
      - {kind: effect, effect: transfer, params: {item: "{item}", to: "{actor}"}}
  ```

  Actions: `walk` (move toward), `go` (move through an exit), `open` (set_attribute open),
  `buy`, `attack` (a `resolve` with `attack`).
- `src/tabletop_gm/ruleset/actions.py`: `instantiate(action, args, state) -> Node`: fills
  `{param}` and `{param.attribute}` / `{param.relation}` placeholders, then `parse_tree`. Unknown
  placeholders fail at load (lint rule).
- `gm act ACTION key=value ... [--seed N]`: runs one action and commits it to a session
  (`--session NAME`, default `demo`; `gm act --new` starts from the world). A session is
  `saves/<name>/events.jsonl` (every committed event, with its rolls; the source of truth,
  ADR 0005) plus `saves/<name>/state.json` (a cache of the latest state, rebuilt from the events
  if missing or out of date). T8 replays the same `events.jsonl`.
- `gm scene SCENE.yaml [--seed N]`: runs a list of actions in order, printing each result.
  `examples/scenes/v5_adventure.yaml`: walk to Odo, buy the sword, go east, open the gate, go
  east, walk to the goblin, attack until it is defeated.

**Run it**

```bash
uv run gm act --new walk actor=pc.traveler toward=npc.odo
uv run gm act buy actor=pc.traveler item=item.sword
uv run gm scene examples/scenes/v5_adventure.yaml --seed 7
```

```text
walk: pc.traveler toward npc.odo: near -> engaged
buy: item.gold pc.traveler -> npc.odo; item.sword npc.odo -> pc.traveler
...
attack: d20 18 + 3 = 21 vs ac 13 -> success; damage 1d6+1 = 5 (heavy); npc.goblin near_death -> defeated
scene done: 9 actions, npc.goblin defeated
```

**Acceptance**

- The v5 adventure scene completes with a fixed seed and ends with the goblin defeated (a test).
- Attacking Odo still runs in M2: policy enforcement arrives with the validator in M3. Leave
  `# TODO(qing): M3 - check policies (ADR 0012) before running an action.` where actions run.
- Buying without the price item is refused and changes nothing.
- An action with a placeholder that names no parameter fails lint.

---

## T8. Golden replays (P1, ADR 0005, 0006)

**Build**

- `gm scene ... --record FILE.jsonl`: writes every committed event, with rolls.
- `gm replay FILE.jsonl`: rebuilds the state from the start using the recorded rolls and compares
  it with the recorded final state.
- `tests/replay/golden/v5_adventure.jsonl` and a test that replays it.

**Run it**

```bash
uv run gm scene examples/scenes/v5_adventure.yaml --seed 7 --record /tmp/run.jsonl
uv run gm replay /tmp/run.jsonl
```

```text
replayed 9 actions, 23 events: final state identical
```

**Acceptance**

- Changing any effect's behaviour makes the golden replay test fail, naming the first differing
  event.

---

## T9. `contest` and `save` procedures (P2)

**Build**

- `procedures/contest.py`: both sides roll their skill; higher wins; ties go to the defender.
- `procedures/save.py`: the target rolls an ability against `8 + actor's proficiency + ability
  mod`.
- `gm contest A SKILL B SKILL --seed N`, `gm save TARGET ABILITY --against ACTOR ABILITY`.

**Run it**

```bash
uv run gm contest pc.traveler stealth npc.goblin perception --seed 2
```

**Acceptance**

- Seeded results are stable; ties go to the defender.

---

## Done when

- T0 to T7 are merged, every `Run it` command works, and `test_demos.py` covers them.
- `docs/plan/README.md` marks M2 done and links the pull request.
