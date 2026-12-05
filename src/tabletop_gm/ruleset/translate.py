"""The translation layer: labels in, numbers inside, labels out.

Design: models choose labels such as "desperate" and read labels such as
"near_death"; the numbers behind them live only in labels.yaml and only this
module turns one into the other (ADR 0001).
"""

from collections.abc import Iterable

from pydantic import BaseModel, ConfigDict

from tabletop_gm.core.outcome import HealthChange
from tabletop_gm.core.space.distance import distance_between
from tabletop_gm.core.state import GameState, UnknownEntity
from tabletop_gm.ruleset.content import LabelSet, Measure, Ruleset

HEALTH = "health"
"""The outbound set for how hurt an entity is, by fraction of max hp."""
MARGIN = "margin"
"""The outbound set for how far a roll beat or missed its difficulty."""
BLOW = "blow"
"""The outbound set for how hard a hit landed, by fraction of max hp."""
DISTANCE = "distance"
"""The outbound set for how far apart two entities in a scene are, in feet
(ADR 0028)."""

_PERCENT = 100
_HP = "hp"
_MAX_HP = "max_hp"


class UnknownLabel(KeyError):
    """A label set or a label in it does not exist."""


class Option(BaseModel):
    """A label a model may choose, as shown in a prompt.

    Attributes:
        name: The label.
        description: What it means, in words.
    """

    model_config = ConfigDict(frozen=True)

    name: str
    description: str


def percent_of(value: int, of: int) -> int:
    """Returns `value` as a percentage of `of`, rounded up.

    Rounding up means only exactly 0 is 0%, so 1 hp is never "defeated".

    Args:
        value: The measured value.
        of: The maximum; must be positive.

    Returns:
        The whole-number percentage.

    Raises:
        ValueError: If `of` is not positive.
    """
    if of <= 0:
        raise ValueError(f"a percentage needs a positive maximum, got {of}")
    return -(-value * _PERCENT // of)


class Translator:
    """Converts between labels and numbers for one ruleset."""

    def __init__(self, ruleset: Ruleset) -> None:
        """Creates a translator.

        Args:
            ruleset: The ruleset whose labels.yaml to use.
        """
        self._sets = ruleset.labels

    def _set(self, set_name: str) -> LabelSet:
        try:
            return self._sets[set_name]
        except KeyError:
            raise UnknownLabel(f"no label set named '{set_name}'") from None

    def to_number(self, set_name: str, label: str) -> int:
        """Returns the modifier an inbound label stands for.

        Args:
            set_name: An inbound set, e.g. "circumstance".
            label: A label in it, e.g. "desperate".

        Returns:
            The label's modifier.

        Raises:
            UnknownLabel: If the set or label does not exist, or the set is
                outbound.
        """
        label_set = self._set(set_name)
        found = label_set.labels.get(label)
        if found is None or found.modifier is None:
            raise UnknownLabel(
                f"'{label}' is not an inbound label of '{set_name}' "
                f"{list(label_set.labels)}"
            )
        return found.modifier

    def to_label(
        self, set_name: str, value: int, *, of: int | None = None
    ) -> str:
        """Returns the outbound label covering a value.

        Args:
            set_name: An outbound set, e.g. "health".
            value: The value to describe, e.g. current hp.
            of: The maximum, for sets measured in percent (e.g. max hp).

        Returns:
            The one label whose range covers the value.

        Raises:
            UnknownLabel: If the set does not exist or is inbound.
            ValueError: If `of` is missing for a percent set, or no label
                covers the value.
        """
        label_set = self._set(set_name)
        if label_set.measure is None:
            raise UnknownLabel(f"'{set_name}' is an inbound set")
        measured = value
        if label_set.measure == Measure.PERCENT:
            if of is None:
                raise ValueError(
                    f"'{set_name}' is measured in percent; pass `of`"
                )
            measured = percent_of(value, of)
        for name, label in label_set.labels.items():
            above_min = label.min is None or measured >= label.min
            below_max = label.max is None or measured <= label.max
            if above_min and below_max:
                return name
        raise ValueError(f"no '{set_name}' label covers {measured}")

    def options(self, set_name: str) -> list[Option]:
        """Returns a set's labels as prompts show them: no numbers.

        Args:
            set_name: Any label set.

        Returns:
            Names and descriptions, in the set's order.

        Raises:
            UnknownLabel: If the set does not exist.
        """
        return [
            Option(name=name, description=label.description)
            for name, label in self._set(set_name).labels.items()
        ]

    def health(self, state: GameState, entity_id: str) -> str | None:
        """Returns an entity's `health` label.

        Args:
            state: The state to read.
            entity_id: The entity.

        Returns:
            The label of its hp out of its max hp, or None if it has no hp
            or is not in the state.
        """
        try:
            entity = state.get(entity_id)
        except UnknownEntity:
            return None
        if _HP not in entity.attributes or _MAX_HP not in entity.attributes:
            return None
        return self.to_label(
            HEALTH, entity.number(_HP), of=entity.number(_MAX_HP)
        )

    def distance_label(self, state: GameState, x: str, y: str) -> str:
        """Returns the `distance` label between two entities in a scene.

        Design: models never see coordinates or feet, only this label
        (ADR 0028).

        Args:
            state: The state to read.
            x: One entity's id.
            y: The other's.

        Returns:
            For example "near".

        Raises:
            DifferentLocations: If they are not in the same scene.
            NoPosition: If either has no position.
        """
        return self.to_label(DISTANCE, distance_between(state, x, y))

    def health_changes(
        self,
        before: GameState,
        after: GameState,
        touched: Iterable[str],
    ) -> dict[str, HealthChange]:
        """Returns the health labels before and after for touched entities.

        Design: the labels come from labels.yaml through this translator,
        never from a separate calculation (ADR 0026).

        Args:
            before: The state before the resolution.
            after: The state after it.
            touched: Ids of the entities its effects changed.

        Returns:
            Health changes by id, for each touched entity with hp, sorted.
        """
        changes: dict[str, HealthChange] = {}
        for entity_id in sorted(set(touched)):
            old = self.health(before, entity_id)
            new = self.health(after, entity_id)
            if old is not None and new is not None:
                changes[entity_id] = HealthChange(before=old, after=new)
        return changes
