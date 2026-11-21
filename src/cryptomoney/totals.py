"""Sums over many amounts of one asset."""

from __future__ import annotations

from collections.abc import Iterable
from decimal import Decimal, localcontext

from .asset import Asset
from .money import CurrencyMismatch, Money, _exact_precision

__all__ = ["total"]


def total(amounts: Iterable[Money], *, asset: Asset | None = None) -> Money:
    """Add up amounts of one asset, exactly.

    ``asset`` names the asset the sum is in, so an empty iterable still has
    one. Without it the asset is read from the amounts themselves.
    """
    if asset is not None and not isinstance(asset, Asset):
        raise TypeError(f"asset must be an Asset, got {type(asset).__name__}")
    if isinstance(amounts, (str, bytes, bytearray)) or not isinstance(
        amounts, Iterable
    ):
        raise TypeError(
            f"amounts must be an iterable of Money, got {type(amounts).__name__}"
        )
    monies = []
    for value in amounts:
        if not isinstance(value, Money):
            raise TypeError(
                f"every amount must be a Money, got {type(value).__name__}"
            )
        monies.append(value)
    if asset is None:
        if not monies:
            raise ValueError(
                "the asset of an empty total cannot be guessed, pass asset=... "
                "to name it"
            )
        asset = monies[0].asset
    for money in monies:
        if money.asset != asset:
            raise CurrencyMismatch(
                f"{money.asset.symbol} and {asset.symbol} are different assets"
            )
    if not monies:
        return Money.zero(asset)
    added = [money.amount for money in monies]
    with localcontext() as ctx:
        ctx.prec = _exact_precision(*added)
        summed = Decimal(0)
        for amount in added:
            summed += amount
    return Money(summed, asset)
