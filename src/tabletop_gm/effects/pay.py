"""Move coins from one character to another."""

from pydantic import BaseModel, ConfigDict, Field

from tabletop_gm.core.entity import Entity
from tabletop_gm.core.ids import EntityRef
from tabletop_gm.effects.base import (
    Applied,
    Effect,
    EffectResult,
    Refusal,
    effect,
    lookup,
)
from tabletop_gm.effects.context import EffectContext

COINS = "coins"
"""The attribute holding a character's money (ADR 0022)."""


class PayParams(BaseModel):
    """Parameters of `pay`.

    Attributes:
        payer: Who pays.
        payee: Who is paid.
        amount: Coins to move; never negative.
    """

    model_config = ConfigDict(extra="forbid")

    payer: EntityRef
    payee: EntityRef
    amount: int = Field(ge=0)


@effect("pay")
class Pay(Effect[PayParams]):
    """Moves coins, refusing when the payer has too few."""

    Params = PayParams

    def validate(self, ctx: EffectContext, params: PayParams) -> Refusal | None:
        """Refuses unknown characters and payers who can't afford it.

        Args:
            ctx: The command context.
            params: Validated parameters.

        Returns:
            A refusal, or None.
        """
        payer = lookup(ctx, params.payer)
        if isinstance(payer, Refusal):
            return payer
        payee = lookup(ctx, params.payee)
        if isinstance(payee, Refusal):
            return payee
        has = payer.number(COINS)
        if has < params.amount:
            return Refusal(
                reason="not_enough_coins",
                message=f"{payer.name} has too few coins",
                details={"has": has, "needs": params.amount},
            )
        return None

    def apply(self, ctx: EffectContext, params: PayParams) -> Applied:
        """Moves the coins.

        Args:
            ctx: The command context.
            params: Validated parameters.

        Returns:
            The changed payer and payee.
        """
        if params.payee == params.payer:
            changed: tuple[Entity, ...] = ()
        else:
            payer = ctx.state.get(params.payer)
            payee = ctx.state.get(params.payee)
            changed = (
                payer.with_attributes(
                    coins=payer.number(COINS) - params.amount
                ),
                payee.with_attributes(
                    coins=payee.number(COINS) + params.amount
                ),
            )
        return Applied(
            changed=changed,
            result=EffectResult(
                effect=self.name,
                data={
                    "payer": params.payer,
                    "payee": params.payee,
                    "amount": params.amount,
                },
            ),
        )
