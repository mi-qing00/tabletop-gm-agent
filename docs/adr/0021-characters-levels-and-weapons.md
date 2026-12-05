# 0021. Characters: levels, proficiency and weapons

- Status: accepted
- Date: 2026-12-05

## Context

Checks and attacks need a proficiency bonus and weapon damage. v6 has no character progression.

## Decision

- Characters have a `level` attribute (default 1). The proficiency bonus comes from a table in
  `ruleset.yaml` (D&D: levels 1 to 4 give +2, 5 to 8 +3, 9 to 12 +4, 13 to 16 +5, 17 to 20 +6).
  No experience points or levelling up in v6.
- Characters list their skill proficiencies; `skills.yaml` maps each skill to an ability.
- A character fights with the item in its `wielding` relation. The item carries its damage dice
  (`damage: "1d8"`) and whether it uses strength or dexterity. Unarmed damage is 1 + strength
  modifier. "Draw the sword" is the `wield` action.
- An entity at 0 hp gets the `defeated` tag and stays in place. It cannot act, and hostile
  actions against it are refused.

## Consequences

- Monsters and NPCs use the same rules as the player.
- Levelling can be added later as effects that change `level`; nothing else depends on how a
  level was reached.
