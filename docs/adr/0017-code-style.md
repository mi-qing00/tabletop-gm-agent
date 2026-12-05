# 0017. Google Python style, enforced by ruff

- Status: accepted
- Date: 2026-12-05

## Context

Code is written by more than one author (people and Claude Code). It must stay readable, and the
reasons behind design choices must stay next to the code.

## Decision

- The Google Python Style Guide: docstrings with `Args:`, `Returns:`, `Raises:`; 80-character
  lines; naming conventions.
- Ruff enforces it: pydocstyle with `convention = "google"`, the TODO rules, line length 80.
- Comments explain why; design choices cite their ADR (`# Design: ... (ADR 0014).`).
- TODOs name an owner and milestone: `# TODO(qing): M3 - ...`.
- Details and examples: `CONTRIBUTING.md`, and the `tabletop-gm-standards` skill.

## Consequences

- Style review is mostly automatic.
- Reading a module explains both what it does and why it is that way.
