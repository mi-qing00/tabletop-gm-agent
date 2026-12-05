from tabletop_gm.core.outcome import (
    EffectResult,
    HealthChange,
    Outcome,
    Total,
    Verdict,
    Working,
    WorkingLine,
)


def attack_outcome() -> Outcome:
    return Outcome(
        procedure="attack",
        actor="pc.hero",
        target="npc.goblin",
        outcome=Verdict.SUCCESS,
        critical=True,
        rolls=(20, 6, 3),
        working=Working(
            roll=Total.of(
                WorkingLine(term="d20", value=20),
                WorkingLine(term="str mod (actor)", value=1),
            ),
            difficulty=Total.of(WorkingLine(term="ac (target)", value=13)),
            damage=Total.of(
                WorkingLine(term="1d8 x2", value=9),
                WorkingLine(term="str mod (actor)", value=1),
            ),
        ),
        margin="easily",
        blow="heavy",
        effects=(
            EffectResult(
                effect="damage",
                data={
                    "target": "npc.goblin",
                    "hp_before": 7,
                    "hp_after": 0,
                    "defeated": True,
                },
            ),
        ),
        health={"npc.goblin": HealthChange(before="healthy", after="defeated")},
    )


def test_an_outcome_round_trips_through_json():
    outcome = attack_outcome()

    assert Outcome.model_validate_json(outcome.model_dump_json()) == outcome


def test_an_automatic_outcome_needs_no_numbers():
    outcome = Outcome(
        procedure="automatic", actor="pc.hero", outcome=Verdict.SUCCESS
    )

    assert Outcome.model_validate_json(outcome.model_dump_json()) == outcome
    assert outcome.working is None and outcome.rolls == ()
