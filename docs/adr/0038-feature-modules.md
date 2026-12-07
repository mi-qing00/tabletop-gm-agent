# 0038. Feature modules

- Status: accepted
- Date: 2026-12-07

## Context

The code is sliced by layer (`core`, `ruleset`, `effects`, `procedures`, ...). One gameplay
feature, such as trading, is spread across several layers plus content files, and so would the
knowledge system. Adding or removing a feature means touching many places, and "how does trading
work?" has no single answer in the tree.

## Decision

**Gameplay features are modules**: one folder per feature under `src/tabletop_gm/modules/`, with
its content under `content/modules/<name>/`.

```text
src/tabletop_gm/modules/trade/
  __init__.py        the manifest: name, depends_on, and what it registers
  effects.py         pay, transfer
  requirements.py    price known (uses knowledge)
  lint.py            module lint rules
content/modules/trade/
  commands/          buy.yaml, ...
tests/unit/modules/trade/
```

- A module registers its effects, procedures, requirements, triggers, lint rules and (from M3)
  briefing renderers through the existing registries.
- A ruleset lists the modules it uses: `modules: [space, combat, trade, knowledge, dialogue]`.
  Only listed modules are imported and their content loaded.
- A module may use the engine's shared machinery and any module it declares in `depends_on`
  (`trade` depends on `knowledge`). import-linter enforces both: undeclared module imports fail
  the build. Inside a module, the usual layer rule still holds (an effect never imports a
  procedure).
- **No plugin framework:** no dynamic discovery, no entry points. A list in the ruleset and plain
  imports.

**Migration is incremental.** M2.6 builds `knowledge` as the first module and moves `trade` as a
trial. Other features (`space`, `combat`, `dialogue`) move only if the shape proves itself; the
remaining shared code is the kernel, without a rename for now.

## Consequences

- A feature is added, read, tested or switched off in one place.
- A ruleset can run without a feature (a social scene without combat).
- Module dependencies become explicit and checked.
- Some shared code stays outside modules; the boundary is reviewed after the trial.
