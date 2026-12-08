# CLAUDE.md

Instructions for Claude Code working in this repository. Read this first, then the task plan
you were asked to work on in `docs/plan/`.

## What this project is

An LLM game master for tabletop role-playing. The model **classifies and narrates**; a
deterministic Python engine **owns the rules and the state**. The full design is summarised in
`README.md`; every decision and its reason is in `docs/adr/`.

## How work is split

- **Design** happens outside this repo and lands here as ADRs (`docs/adr/`) and task plans
  (`docs/plan/`). Do not change a decision on your own: if a task conflicts with an ADR, stop and
  say so.
- **Implementation** happens here, one task plan at a time, on a branch, merged by pull request.

## Commands

```bash
uv sync                      # install
uv run pytest                # tests, about 1 second
uv run ruff check .          # style (Google conventions) and common bugs
uv run pyright               # strict types
uv run lint-imports          # layering rule (ADR 0007)
uv run gm-lint content/      # content consistency
```

All six must pass before a commit. CI runs the same checks.

## Rules that are easy to break

1. **Layering (ADR 0007).** `core` imports nothing from the package; `ruleset` only `core`;
   `effects` only those two; `procedures`, `consequences` and `validate` sit above `effects`;
   `engine` and `behaviours` sit above those and never import each other;
   `briefing` sits above them, then `agents`, and `pipeline` is the top and
   joins them (ADR 0032, M3 plan). `observe` is imported by `pipeline` and
   `agents` only. No engine package imports `agents`; `briefing` reaches
   knowledge through `ruleset/perspective.py`, never a module (ADR 0040).
2. **Determinism (ADR 0006).** Never import `random`, `time` or `datetime` outside
   `core/dice.py`. Effects get dice from the `CommandContext` argument.
3. **Models choose labels, never numbers (ADR 0001).** Numbers come from ruleset YAML formulas.
   Prompts never contain modifiers or DCs.
4. **Immutability (ADR 0014).** Entities are frozen. Effects return changed copies; the
   interpreter swaps them into the command's working state.
5. **Code holds mechanisms, `content/` holds the game.** A new monster, item, tag meaning or
   formula is YAML, not code.
6. **One transaction per command (ADR 0005).** Nothing changes state outside a `CommandTransaction`.
7. **One meaning per word (ADR 0030).** Use terms as `docs/glossary.md` defines them. A new
   term gets a glossary entry in the same pull request.

## Style (details in CONTRIBUTING.md)

- Google Python Style Guide: docstrings with `Args:`, `Returns:`, `Raises:`.
- Comments explain *why*. Cite the ADR for design choices:
  `# Design: effects return copies; the transaction swaps them in (ADR 0014).`
- TODOs name an owner and milestone: `# TODO(qing): M3 - add critical slots to Resolve.`
- 80-character lines, type annotations everywhere, no magic numbers.

## Workflow for a task plan

1. Create a branch named after the plan, for example `m1.5-foundation`.
2. Do the tasks in the plan's order. Each task lists its acceptance criteria: write or update the
   tests that prove them.
3. Run all six checks. Commit per task with a message naming the task letter.
4. Open a pull request whose description lists each task and how its criteria were met.
5. If something in the plan is unclear or wrong, write the question in the PR description instead
   of guessing.
