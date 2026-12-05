from tests.unit.effects.helpers import (
    apply,
    context,
    entity,
    make_state,
    refused,
)


def odo():
    return make_state(
        entity("npc.odo", tags=[{"name": "charmed"}, {"name": "protected"}])
    )


def test_remove_tag_removes_it():
    ctx = context(odo())

    apply(ctx, "remove_tag", entity="npc.odo", tag="charmed")

    assert [t.name for t in ctx.state.get("npc.odo").tags] == ["protected"]


def test_remove_tag_refuses_a_tag_not_carried():
    refusal = refused(
        context(odo()), "remove_tag", entity="npc.odo", tag="defeated"
    )

    assert refusal.refusal.reason == "not_tagged"


def test_remove_tag_refuses_an_unknown_tag():
    refusal = refused(
        context(odo()), "remove_tag", entity="npc.odo", tag="sleepy"
    )

    assert refusal.refusal.reason == "unknown_tag"
