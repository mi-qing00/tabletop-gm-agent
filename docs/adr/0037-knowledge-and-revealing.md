# 0037. Knowledge: facts, revealing and handles

- Status: accepted
- Date: 2026-12-07

## Context

Agents must see the world from a character's point of view: what that character *knows*, not
only what it can see. The player should not know the trader's name, the sword's price or the
trader's secret until the story reveals them. NPCs know things too, and learn. A separate store
of "what each character knows" would copy data and drift out of sync with it. Briefings also
showed author ids such as `npc.odo`, which leak names before anyone says them.

## Decision

**Knowledge lives on the data it is about.** Nothing is copied.

- **Facts** are descriptive truths with an id, a text and a reveal rule. They sit in an entity's
  `facts` list, or stand alone as clues in a world's `facts/` folder:

```yaml
facts:
  - {id: odo.look,  text: "a wiry trader in a patched green coat", reveal: sight}
  - {id: odo.name,  text: "his name is Odo",                       reveal: told}
  - {id: odo.raids, text: "he sold the goblins a map of the village", reveal: never}
```

- **Disclosed attributes:** engine data that can become known is listed under `disclose` with its
  reveal rule (`disclose: {price: told}`). Knowing an attribute means knowing its current value.
- **Mechanics are never disclosed.** HP, AC, ability scores and modifiers need no flags; nothing
  renders them for a model.
- **Who knows** is recorded with the fact or disclosed attribute as `known_by: [ids]`, which
  authors can seed. It works for every character, the player and NPCs alike.
- **Every character, item and feature has a `noun`** ("trader", "goblin", "sword"), revealed
  on sight.

**Reveal rules and how each happens:**

| Rule | How it becomes known |
| --- | --- |
| `sight` | automatically, when a character first sees the entity (the engine checks after each command and at load) |
| `told` | `tell(to, fact)`: the teller must know it; the listener must be in the same location within 30 ft |
| `inspect` | `inspect(target)`: a check with the fact's skill; one check reveals every fact whose difficulty it beats; retries allowed; costs the action in combat |
| `read` | `read(item)`: an item carries facts (a note, a book) |
| `never` | engine-only truth |

- Revealing is an **effect**, `reveal(ref, to)`, so entities stay frozen, each reveal is an event,
  and replay stays exact.
- **Commands may require knowledge:** a requirement `knows: {subject, attribute | fact}`. `buy`
  requires the buyer to know the item's `price`; refused with `price_unknown`. The seller, being
  addressed, can then `tell` the price, and the player decides.
- **Facts persist; live state does not.** A learned fact stays known. Where someone stands and
  how hurt they look are shown only while they are visible.
- NPCs learn by the same rules.

**Handles instead of ids.** Agents never see author ids. Each character refers to others by a
**handle**, assigned when it first perceives them and never changed: the noun, numbered when
repeated (`trader`, `goblin_1`, `goblin_2`). Handles are stored per character in the game state.
The pipeline maps them back to ids. Once a name is known, briefings show it beside the handle.

**Query interface for briefings (no prompt text in the engine):**

- `perceive(state, actor)`: what the actor knows is here: handle, noun, known facts, distance
  and other live state while visible;
- `known_facts(state, actor)`: everything else it has learned;
- `knows(state, actor, ref)`.

**Later:** lies and claims (who said what, true or not), and forgetting.

## Consequences

- One source of truth; briefings are a scan of disclosed data from one perspective.
- Discovery becomes play: asking, inspecting, reading.
- Authors write facts with their content; lint checks reveal rules, ids and `known_by`.
- Handles add one mapping step in the pipeline, and prevent the worst kind of spoiler.

## Amendment (2026-12-07): authoring rules

- **`notes` are author-only.** No agent, briefing or query reads them. Anything an agent may
  ever learn is a fact or a disclosed attribute, so secrets have one home.
- **Names are disclosed like attributes** (`disclose: {name: told}`). Until known, a character
  is referred to by its noun.
- **An entity knows its own facts and disclosed attributes.** `known_by` lists only other
  characters who start out knowing something.
- **Difficulty labels are additive modifiers** (easy 0, moderate +5, hard +10, very hard +15) on
  a base of 10, keeping one meaning for `modifier` (ADR 0001 amendment).

## Amendment (2026-12-07): perception details

- **Handles number in perception order:** the first `goblin` a character perceives is `goblin`,
  the next `goblin_2`, so a handle never hints at something unseen.
- **Carried items are seen** when their holder is visible and the item is wielded or marked
  `shown: true` (worn, on display); the rest of an inventory is unseen.
- **Locations have nouns**, and `perceive(state, actor, translator)` returns a `here` record:
  the current location's known name or noun, its known facts, and its exits labelled by what
  the character knows of each destination.
- **`self_knowledge(state, actor)`** returns a character's own facts and disclosed attributes,
  including `never` ones, for that character's own briefing only.
- **`Engine.begin`** runs the after-command hooks once on a freshly loaded world (sight reveals,
  handles); every entry point that starts play must call it.

## Amendment (2026-12-07): inspect, read and earshot

- `inspect` rolls once per distinct skill among the target's hidden facts; each roll reveals that
  skill's facts whose difficulty it beats. With nothing hidden it fails without a roll, so the
  player is not told nothing is there.
- `read` requires holding the item, or being within 5 ft of it and seeing it.
- `within` (a distance requirement, used for earshot) is a core requirement type beside distance
  and sight, not part of the knowledge module.
- `trade` depends on `knowledge`, because `buy` requires knowing the price.
