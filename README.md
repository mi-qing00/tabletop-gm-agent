# tabletop-gm-agent

An LLM game master for tabletop role-playing games. Players can try anything; the game master
decides whether it is possible, which roll applies and what follows. The model only **classifies
and narrates**. A deterministic engine **owns the rules and the state**.

> Status: agents play on the engine (milestone 3). A player's typed message goes to a fast
> path or the interpreter, which picks a route; an action's steps run through the engine one by
> one, GM characters played by the roleplay agent answer on their turns, and the narrator tells
> what happened in the session's style. Questions to the GM get an out-of-character aside. The
> engine still owns every rule and number (`Engine.execute`, `whose_turn`, `end_turn`); a
> scenario test plays the whole v5 adventure and a golden replay checks every event. The
> adjudicator for unauthored actions comes next (see the milestones below).

## Design in one picture

```text
player input -> interpreter -> command fits? ---------- yes --> authored effect tree --+
                                         | no                                         |
                                         v                                            v
                                    adjudicator (chooses labels) ----------------> validator
                                                                                      |
            ruleset YAML -- labels to numbers --> engine (dice + effects) <-----------+
                       \                               |
                        +-- numbers to labels <--------+--> event log
                                     |
                                     v
                            narrator, NPC voice
```

- **Models choose labels, never numbers.** "desperate" becomes +5 difficulty through the ruleset;
  "near_death" is what the narrator reads instead of "1/7 hp".
- **Stakes before dice.** A ruling commits to its success and failure consequences before the roll.
- **One transaction per command.** Effects change a working copy; the command commits or rolls
  back whole.
- **Deterministic.** Only `core/dice.py` makes random numbers, every roll is recorded, and a saved
  game replays exactly.

Decisions and their reasons are in [`docs/adr/`](docs/adr/).

## Layout

```text
src/tabletop_gm/
  core/           frozen entities (exits, inventories), state, the turn order and budget,
                  space (geometry, layouts, the grid, paths, sight, distance),
                  requirements, ids and IdFactory, dice and dice notation, events, command
                  context, resolution records, command transaction, the Registry class
  ruleset/        content schemas and loader, strict YAML loader, exported JSON Schemas,
                  translation layer (labels <-> numbers), formulas, stats, commands
                  and bindings, layouts (template copies), modes (turn order strategies),
                  linter rules
  effects/        effect primitives (move, damage, wield, tags, set_attribute) +
                  registry, typed effect trees with Resolve, interpreter, command
                  instantiation, after_command hooks
  procedures/     automatic, check, attack, turns, rounds and mode changes,
                  initiative, who takes part in a fight, triggers and reactions
  modules/        one gameplay feature per folder, loaded only by rulesets that list
                  it (ADR 0038): trade (pay, transfer, buy) and knowledge (facts,
                  reveal rules, sight, handles, perceive and known_facts, the knows
                  and within requirements, inspect and read)
  behaviours/     scripted choices for GM characters (aggressive)
  engine.py       whose_turn, execute and end_turn: the one way a command runs
  registry_lint.py  gm-lint's checks of names against the filled registries
  consequences/   harm, shift_attitude, ... (registry in place)
  validate/       policy precedence (policy_for); ruling validation next
  agents/         Agent base class, prompt blocks and builder, reply parser, model port
  briefing/       perspectives rendered into briefing blocks
  pipeline/       controllers and the turn loop; the per-message pipeline (M4)
  observe/        event log storage, decision records, trace viewer
content/
  rulesets/basic/     ruleset (proficiency table), abilities, skills, tags (with their
                      rules), label sets with their numbers, difficulty formulas, modes,
                      commands/
  modules/<name>/     a module's commands (trade: buy; knowledge: tell, inspect, read)
  templates/          shared templates (tpl.*) that layouts place any number of times
  worlds/thornfield/  world.yaml, one YAML file per entity and location (with its facts
                      and what it discloses); each location's layout places its
                      templates and entities; an optional facts/ holds standalone facts
schemas/          JSON Schema of every content file, for editors
tests/            unit tests, architecture tests (determinism, layering), scenarios
                  (whole adventures through the engine), golden replays
docs/adr/         architecture decision records
```

Code holds mechanisms; `content/` holds the game. A new monster or item touches only `content/`.
A new kind of effect is one module in `src/tabletop_gm/effects/` and one test.

## Getting started

Needs Python 3.12+ and [uv](https://docs.astral.sh/uv/).

```bash
uv sync                      # install, about 10 seconds
uv run pytest                # all tests, about 1 second
uv run ruff check .          # Google style (docstrings, 80 columns) and common bugs
uv run pyright               # strict type checking
uv run lint-imports          # the layering rule: lower layers never import higher ones
uv run gm-lint content/      # check the YAML content: prints "content OK"
```

All six must pass before a commit; CI runs the same checks on every push and pull request.

### Playing

Keys live only in `.env` at the repository root, which git ignores; they are never printed or
logged:

```bash
ZHIPU_API_KEY=...            # the provider in content/agents/roles.yaml
LANGSMITH_API_KEY=...        # optional, for tracing
LANGSMITH_TRACING=true       # optional: turns tracing on
```

```bash
uv run python -m tabletop_gm.play --world thornfield --style simple
```

Type what your character does; the narration follows, and the GM's out-of-character asides are
marked `[GM]`. `/quit` ends the session. Every session is saved in `sessions/<session id>/`:
the event log, the transcript, the call log (`calls.jsonl`), the trace file the console opens,
and `play.json` with the seed.

- `--log-prompts` writes each call's full prompt into the call log, for debugging prompts.
- `--style immersive` starts in the longer style; asking in play ("use the immersive style")
  switches it.
- `--replay <session id>` plays a saved session again from its transcript and call log, with
  the same dice and no model call.

LangSmith tracing is optional: `uv sync --extra tracing` installs its SDK; with
`LANGSMITH_TRACING=true` and `LANGSMITH_API_KEY` in `.env`, every message, model call and engine
call of a session is a run in the `LANGSMITH_PROJECT` project (default `tabletop-gm`).

## Editing content

Content is strict YAML: a repeated key is an error, and only `true` and `false` are booleans
(`yes`, `no`, `on` and `off` stay strings). Each file is checked against a Pydantic model, exported
as JSON Schema in [`schemas/`](schemas/). After changing a content model, regenerate them (a test
fails until you do):

```bash
uv run python -m tabletop_gm.ruleset.schemas
```

For autocomplete and inline errors while editing, install a YAML language server (in VS Code, the
Red Hat YAML extension) and map the schemas to the files, for example in `.vscode/settings.json`:

```json
{
  "yaml.schemas": {
    "schemas/entity.json": "content/worlds/*/entities/*.yaml",
    "schemas/world.json": "content/worlds/*/world.yaml",
    "schemas/policies.json": "content/worlds/*/policies.yaml",
    "schemas/ruleset.json": "content/rulesets/*/ruleset.yaml",
    "schemas/modes.json": "content/rulesets/*/modes.yaml",
    "schemas/abilities.json": "content/rulesets/*/abilities.yaml",
    "schemas/tags.json": "content/rulesets/*/tags.yaml",
    "schemas/labels.json": "content/rulesets/*/labels.yaml"
  }
}
```

## Adding an effect

```python
# src/tabletop_gm/effects/heal.py
@effect("heal")
class Heal(Effect[HealParams]):
    Params = HealParams
    def validate(self, ctx, params): ...   # may it run here? return a Refusal or None
    def apply(self, ctx, params): ...      # return Applied(changed=(copy,), result=...)
```

Entities are frozen: `apply` returns changed copies (`entity.with_attributes(hp=3)`) and the
interpreter swaps them into the command's working state. A tree runs it as
`{"type": "effect", "effect": "heal", "params": {...}}`.

Import it in `effects/__init__.py` and add `tests/unit/effects/test_heal.py`. Its parameter
schema is exported automatically for prompts and docs.

## Milestones

1. Skeleton: core, effect registry, content linter, CI, ADRs ✓
2. Foundation hardening ([plan](docs/plan/m1.5-foundation.md)) ✓
3. Engine: effects, procedures (`automatic`, `check`, `attack`), the translation layer, combat
   turns, commands and `Engine.execute` ([plan](docs/plan/m2-engine.md)) ✓
4. Space: positions, paths, sight, templates and layouts, modes and the turn loop, menus and
   triggers ([plan](docs/plan/m2.5-space.md)) ✓; routes between locations and the grid renderer
   come after M3. Knowledge and feature modules: facts and reveal rules, handles, the query
   interface, `tell`, `inspect` and `read`, trade and knowledge as modules
   ([plan](docs/plan/m2.6-knowledge.md)) ✓
5. Agents, consequences and the adjudicator ← **next**
6. Narrator on labels, decision records, replay from stored rulings, a playable CLI
7. More procedures (`contest`, `save`, `progress`) and precedents
8. World expansion (`introduce`) and tooling

Contributors (people and Claude Code): read [`CLAUDE.md`](CLAUDE.md) and
[`CONTRIBUTING.md`](CONTRIBUTING.md) first.

## Background

This is the v6 redesign of a course project, the Persistent Tabletop Game Master Agent. Earlier
versions had four hard-coded verbs; v6 replaces them with general procedures, a consequence menu
and data-driven rules, informed by how the Avrae Discord bot and human DMs split the work in the
[FIREBALL dataset](https://www.cis.upenn.edu/~ccb/publications/fireball-dataset.pdf).

## License

MIT
