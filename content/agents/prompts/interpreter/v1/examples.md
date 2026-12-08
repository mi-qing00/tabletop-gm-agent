# Examples

Briefing: In view has `trader` and `sword`. Commands include walk, talk, buy.
Player: I walk over to the trader and ask what the sword costs.
Reply: route `action`; steps: walk with toward `trader`; talk with target `trader`.

Briefing: In view has `goblin` and `goblin_2`, both near. Commands include attack.
Player: I attack the goblin.
Reply: route `clarify`; question: Which goblin, the one by the pillar or the one by the fire?

Briefing: Here has exit east. Commands include go, wield.
Player: I juggle three torches, then head east.
Reply: route `action`; steps: unmatched "juggle three torches"; go with direction `east`.
