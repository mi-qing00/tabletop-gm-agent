# 0022. Items, inventories and coins

- Status: accepted
- Date: 2026-12-05

## Context

v5 traded a bag of gold for the sword, item for item. Buying, carrying, dropping and wielding
need one clear answer to "where is this item?" and "what does it cost?".

## Decision

- Items are entities. Characters have an `inventory` field: a tuple of item ids.
- An item is in exactly one place: one character's inventory, or a location through its
  `location` relation. The linter checks this.
- Money is a `coins` attribute on characters. Items for sale carry a `price` attribute in coins.
- Two effects: `transfer` moves an item between inventories or between an inventory and a
  location; `pay` moves coins between characters and refuses when the payer has too few.
- Buying is an authored action: `pay` the item's price to whoever holds it, then `transfer` it.

## Consequences

- "Who holds this?" is answered by one engine function scanning inventories.
- Refusals are specific (`not_enough_coins`, `not_held`), which the narrator can tell in story.
