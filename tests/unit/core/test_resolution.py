from tabletop_gm.core.resolution import (
    EffectResult,
    HealthChange,
    Resolution,
    Total,
    Verdict,
    Working,
    WorkingLine,
)


def attack_resolution() -> Resolution:
    return Resolution(
        procedure="attack",
        actor="pc.hero",
        target="npc.goblin",
        verdict=Verdict.SUCCESS,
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


def test_a_resolution_round_trips_through_json():
    resolution = attack_resolution()

    again = Resolution.model_validate_json(resolution.model_dump_json())

    assert again == resolution


def test_an_automatic_resolution_needs_no_numbers():
    resolution = Resolution(
        procedure="automatic", actor="pc.hero", verdict=Verdict.SUCCESS
    )

    again = Resolution.model_validate_json(resolution.model_dump_json())

    assert again == resolution
    assert resolution.working is None and resolution.rolls == ()
