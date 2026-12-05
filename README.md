# tabletop-gm-agent

An LLM game master for tabletop role-playing games. Players can try anything; the game master
decides whether it is possible, which roll applies and what follows. The model only **classifies
and narrates**. A deterministic engine **owns the rules and the state**.

> Status: v6 skeleton. The core, the effect registry with one example effect, the content
> linter and the architecture checks are in place. Procedures, consequences, the adjudicator
> and the turn pipeline come next (see the milestones below).

## Design in one picture

```text
player input -> interpreter -> authored action fits? -- yes --> authored effect tree --+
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
- **One transaction per turn.** Effects change a working copy; the turn commits or rolls back whole.
- **Deterministic.** Only `core/dice.py` makes random numbers, every roll is recorded, and a saved
  game replays exactly.

Decisions and their reasons are in [`docs/adr/`](docs/adr/).

## Layout

```text
src/tabletop_gm/
  core/           entity, state, ids, dice, events, context, per-turn transaction
  ruleset/        YAML content schemas and loader, content linter (translation layer next)
  effects/        effect primitives + registry + interpreter for effect trees
  procedures/     check, attack, ... (registry in place)
  consequences/   harm, shift_attitude, ... (registry in place)
  validate/       ruling and policy validation
  agents/         model roles and the one model interface they call through
  context/        compact label-only views for each role
  turn/           the turn pipeline
  observe/        event log storage, decision records, trace viewer
content/
  rulesets/basic/     abilities, tags (more ruleset files as features land)
  worlds/thornfield/  world.yaml and one YAML file per entity
tests/            unit tests, architecture tests (determinism, layering)
docs/adr/         architecture decision records
```

Code holds mechanisms; `content/` holds the game. A new monster or item touches only `content/`.
A new kind of effect is one module in `src/tabletop_gm/effects/` and one test.

## Getting started

Needs Python 3.12+ and [uv](https://docs.astral.sh/uv/).

```bash
uv sync                      # install, about 10 seconds
uv run pytest                # all tests, about 1 second
uv run gm-lint content/      # check the YAML content: prints "content OK"
uv run ruff check .          # style and common bugs
uv run pyright               # strict type checking
uv run lint-imports          # the layering rule: lower layers never import higher ones
```

CI runs all of these on every push and pull request.

## Adding an effect

```python
# src/tabletop_gm/effects/heal.py
@effect("heal")
class Heal(Effect[HealParams]):
    Params = HealParams

    def validate(
        self, ctx, params
    ): ...  # may it run here? return a Refusal or None
    def apply(
        self, ctx, params
    ): ...  # change ctx.state, return an EffectResult
```

Import it in `effects/__init__.py` and add `tests/unit/effects/test_heal.py`. Its parameter
schema is exported automatically for prompts and docs.

## Milestones

1. Skeleton: core, effect registry, content linter, CI, ADRs ✓
2. Foundation hardening ([plan](docs/plan/m1.5-foundation.md)) ← **next**
3. Effects, procedures (`automatic`, `check`, `attack`) and the translation layer
4. Agents, consequences and the adjudicator
5. Narrator on labels, decision records, replay from stored rulings, a playable CLI
6. More procedures (`contest`, `save`, `progress`) and precedents
7. World expansion (`introduce`) and tooling

Contributors (people and Claude Code): read [`CLAUDE.md`](CLAUDE.md) and
[`CONTRIBUTING.md`](CONTRIBUTING.md) first.

## Background

This is the v6 redesign of a course project, the Persistent Tabletop Game Master Agent. Earlier
versions had four hard-coded verbs; v6 replaces them with general procedures, a consequence menu
and data-driven rules, informed by how the Avrae Discord bot and human DMs split the work in the
[FIREBALL dataset](https://www.cis.upenn.edu/~ccb/publications/fireball-dataset.pdf).

## License

MIT
