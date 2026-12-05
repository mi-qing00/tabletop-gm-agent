# 0003. Procedures and a fixed consequence menu

- Status: accepted
- Date: 2026-12-03

## Context

Players can attempt anything, so rules cannot be written per action. Tabletop systems handle this
with a few general resolution recipes and GM judgement about which applies.

## Decision

A procedure (automatic, check, contest, save, attack, progress) is the unit of resolution. The
adjudicator picks one and fills its slots with labels. Consequences come from a fixed menu (harm,
shift_attitude, add_tag, complication, escalate, cost, tick_clock, introduce); their sizes come from
entity data and the ruleset. Both outcomes are committed before the roll.

## Consequences

- Almost every action maps to five or six procedures; the menu rarely grows.
- A ruling cannot invent a brand-new mechanic mid-game; designers add one between sessions.
