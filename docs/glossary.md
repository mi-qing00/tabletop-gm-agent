# Glossary

One meaning per word (ADR 0030). Use these terms in code, content, docs and prompts. A new term
gets an entry here in the same pull request that introduces it. "Formerly" gives the name used
before the M2.5 renames; accepted ADRs written earlier still use it.

## World and content

| Term | Meaning | In code | Not to be confused with |
| --- | --- | --- | --- |
| **entity** | Anything in the game state with an id | `Entity` | |
| **kind** | What an entity is: `character`, `item`, `feature` or `location` | `Entity.kind` | label set kind |
| **character** | An entity that can act: the player character or a GM character | `kind: character` | |
| **player character** | The character the player controls | `controller: player` | |
| **GM character** | A character run by the GM side (a behaviour now, an agent later). ADRs may say "creature" or "NPC" for this | `controller: gm` | |
| **item** | A thing that can be held or lie in a scene, such as the sword. Coins are an attribute, not items | `kind: item` | |
| **feature** | A fixed part of a scene: a gate, a pillar, a table | `kind: feature` | |
| **location** | A place: either a site or a scene | `kind: location` | |
| **site** | A location that contains other locations (Thornfield); it has no geometry | `parent` relation points to it | scene |
| **scene** | A location with no children; it has an area, positions and combat | location with `area` | site |
| **area** | The rectangles, in feet, that make up a scene's floor; outside is wall | `area` | |
| **position** | The north-west corner of the 5-ft square an entity occupies | `position: [x, y]` | distance label |
| **footprint** | The rectangle a feature covers | `footprint` | |
| **exit** | A way out of a scene: where it leads, its square, an optional requirement and blocker | `Exit`, `exits:` | |
| **ruleset** | The rules as data: actions, tags, labels, formulas, tables | `content/rulesets/` | world |
| **world** | One adventure's entities and places | `content/worlds/` | ruleset |
| **attribute** | A named value on an entity: `hp`, `coins`, `open`, `attitude` | `attributes` | tag |
| **relation** | A link from one entity to another: `location`, `wielding`, `parent` | `relations` | |
| **inventory** | The items a character holds | `inventory` | |
| **tag** | A named state with rules attached: `protected`, `defeated`, `prone`. D&D's conditions (poisoned, prone) are tags | `tags`, `tags.yaml` | requirement |
| **requirement** | A check that must hold, such as "the gate is open" or "the actor has the key". Formerly *condition* | `Requirement`, `core/requirements.py`, YAML `requires:` | tag |
| **policy** | Whether a kind of action is allowed against an entity (`harmful: forbid`) | `policy_for` | precedent |
| **precedent** | A recorded past ruling the adjudicator reuses (M3) | | policy |

## Labels

| Term | Meaning | In code | Not to be confused with |
| --- | --- | --- | --- |
| **label** | A word a model chooses or reads instead of a number | | tag |
| **label set** | A named group of labels in `labels.yaml` | | |
| **choice set** | A label set a model chooses from; each label has a modifier (`attitude`, `circumstance`) | `kind: choice` (formerly "inbound") | |
| **range set** | A label set the engine computes from a number, with no gaps (`health`, `margin`, `distance`) | `kind: range` (formerly "outbound") | weapon range |
| **category set** | A label set the engine assigns by name, with an optional modifier (`cover`, `visibility`) | `kind: category` | |
| **modifier** | The number a label adds; the code that reads it decides what it adds to | `modifier`, `Translator.modifier` | |
| **attitude** | How a GM character feels toward the player: `hostile` to `charmed` | attribute `attitude` | harmful |

## Actions and effects

| Term | Meaning | In code | Not to be confused with |
| --- | --- | --- | --- |
| **action** (file) | An authored, named thing a character can do: `buy`, `attack`, `walk` | `content/.../actions/*.yaml` | action (resource) |
| **action** (resource) | The one action a character may take per combat turn; what `cost: action` spends | `cost: action`, `Used.action_used` | action (file) |
| **cost** | What an action spends in combat: `action` or `free`. Movement is spent in feet | `cost` | |
| **binding** | How an action's tree reads its arguments: `{param: item, attribute: price}` | binding terms | |
| **effect** | One primitive state change: `damage`, `move`, `pay`, `transfer` | `@effect`, `effects/` | consequence |
| **effect tree** | The nodes an action runs: `effect` leaves, `sequence`, `resolve` | `Leaf`, `Sequence`, `Resolve` | |
| **harmful** | The category of effects and procedures that harm their target; policies apply to them. Formerly *hostile* (category) | `HARMFUL` | hostile (attitude) |
| **target** | The parameter naming who a harmful effect or procedure acts on (R5) | `target` | |
| **procedure** | A dice rule: `check`, `attack`, `contest`, `save`, `initiative` | `@procedure`, `procedures/` | |
| **resolution** | The record of one procedure run: rolls, verdict, margin, effects, health before and after. Formerly *Outcome* | `Resolution`; events `resolution`, `resolution_settled` | action result |
| **verdict** | `success` or `failure`. Formerly the `outcome` field | `Verdict` | resolution |
| **critical** | A natural 20 or 1 on an attack or check | `critical` | |
| **margin** | How far a roll beat or missed its difficulty, as a label | range set `margin` | |
| **blow** | How hard a hit landed, as a label | range set `blow` | |
| **refusal** | Why an action did not happen, with a reason code; nothing changes | `Refusal` | |
| **consequence** | One entry on the adjudicator's menu: harm, cost, complication... (M3) | `consequences/` | effect |

## Engine

| Term | Meaning | In code | Not to be confused with |
| --- | --- | --- | --- |
| **engine** | The front door: runs actions and creature turns | `Engine.act`, `Engine.next_turn` | |
| **action result** | What `Engine.act` returns: new state, events, resolutions, refusal, combat view. Formerly *TurnOutcome* | `ActionResult` | resolution |
| **step** | One committed `act`; the counter in the state and event ids. Formerly `GameState.turn` | `GameState.step` | combat turn |
| **transaction** | Runs one action all-or-nothing | `TurnTransaction` | |
| **event** | One immutable entry in the log | `Event` | |
| **event log** | All events, append-only | | |
| **turn context** | What effects receive: state, dice, events, ruleset. Formerly `Context` | `TurnContext`, `EffectContext` | briefing |
| **replay** | Re-running with recorded dice | `Dice(replay=...)` | |
| **golden replay** | A recorded scenario compared event by event | `tests/replay/golden/` | |
| **pipeline** | What handles one player message, from text to narration (M4). Formerly the `turn` package | `pipeline/` | combat turn |

## Combat and space

| Term | Meaning | In code | Not to be confused with |
| --- | --- | --- | --- |
| **combat** | A fight with initiative order | `GameState.combat` | |
| **participant** | A character taking part in combat | `participants` | |
| **initiative** | The order characters act in | `procedures/initiative.py` | |
| **round** | Everyone in combat acting once. Durations count rounds | `Combat.round`, `until_round` | step |
| **combat turn** | One participant's go within a round | `Combat.current` | step, pipeline |
| **hostile** | (attitude) a GM character that wants the player harmed. (relation) a player and a hostile GM character are hostile to each other, for paths | attitude `hostile` | harmful |
| **defeated** | At 0 hp: cannot act; harmful actions against it are refused | tag `defeated` | |
| **behaviour** | A scripted function that chooses a GM character's action | `behaviours/` | policy, agent |
| **speed** | Feet a character may move per combat turn | attribute `speed` | |
| **movement** | Feet moved or left this combat turn | `Used.feet_moved`, `feet_allowed` | move |
| **move** | The effect that changes position; its modes are `toward`, `away_from`, `through` | effect `move` | intent |
| **dash** | Spends the action for a second speed of movement | `grants_move` | |
| **reach** | How close a melee attack must be (5 ft by default) | `reach` | range |
| **range** (weapon) | How far a ranged weapon shoots | `range` | range set |
| **distance label** | `engaged` (5 ft), `near` (30), `far` (120), `distant` | range set `distance` | position |
| **path** | The squares a move steps through | `core/space/path.py` | route |
| **route** | The exits a `travel` takes between scenes | | path |
| **sight** | Whether one entity can see another, and with what cover | `sees`, `visible_from` | |
| **cover** | How much an obstacle protects: `none`, `half`, `three_quarters` | category set `cover` | |

## Agents (M3)

| Term | Meaning | In code | Not to be confused with |
| --- | --- | --- | --- |
| **agent** | A model role with its own prompt: interpreter, adjudicator, narrator | `agents/` | behaviour |
| **intent** | What the interpreter reads the player as wanting | | move mode |
| **briefing** | What an agent is told about the state for one call. Formerly "context per agent" | | turn context |
