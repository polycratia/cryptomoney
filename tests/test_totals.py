"""Sums over many amounts: the asset they share and the units they keep."""

from __future__ import annotations

import pytest

from cryptomoney import (
    BTC,
    ETH,
    USDT,
    CurrencyMismatch,
    Money,
    from_wei,
    total,
)


def test_total_adds_up_the_base_units(asset, base_units):
    units = base_units[:40]
    monies = [Money.from_base_units(count, asset) for count in units]
    summed = total(monies)
    assert summed.asset == asset
    assert summed.to_base_units() == sum(units)
    assert total(reversed(monies)) == summed


def test_total_takes_the_asset_from_the_amounts(asset):
    one = Money.from_base_units(1, asset)
    assert total([one]) == one
    assert total([one], asset=asset) == one
    assert total(iter([one, one])).to_base_units() == 2


def test_an_empty_total_needs_the_asset_named(asset):
    assert total([], asset=asset) == Money.zero(asset)
    assert total(iter([]), asset=asset).is_zero
    with pytest.raises(ValueError, match="asset"):
        total([])


def test_total_refuses_amounts_of_another_asset():
    with pytest.raises(CurrencyMismatch):
        total([Money("1", BTC), Money("1", ETH)])
    with pytest.raises(CurrencyMismatch):
        total([Money("1", BTC)], asset=USDT)
    # The asset named is the one every amount is checked against, so it is not
    # the first amount that decides what the rest have to be.
    with pytest.raises(CurrencyMismatch):
        total([Money("1", BTC), Money("1", BTC)], asset=ETH)


def test_total_keeps_every_digit_of_a_large_balance():
    big = Money.from_base_units(10**38, ETH)
    assert total([big, big, big, from_wei(1)]).to_base_units() == 3 * 10**38 + 1
    assert total([big, -big]).is_zero
    assert total([from_wei(1)] * 1000).to_base_units() == 1000


def test_total_undoes_a_split_and_an_allocation(asset, base_units):
    for units in base_units[:20]:
        money = Money.from_base_units(units, asset)
        assert total(money.split(7)) == money
        assert total(money.allocate([5, 3, 2])) == money


def test_values_that_are_not_amounts_are_refused():
    money = Money("1", BTC)
    with pytest.raises(TypeError):
        total([money, 1])
    with pytest.raises(TypeError):
        total([money, "1"])
    with pytest.raises(TypeError):
        total([money, money.amount])
    with pytest.raises(TypeError):
        total(money)
    with pytest.raises(TypeError):
        total(5)
    with pytest.raises(TypeError):
        total("1 BTC")
    with pytest.raises(TypeError):
        total([money], asset="BTC")


def test_the_builtin_sum_is_what_total_replaces():
    monies = [Money("1", BTC), Money("2", BTC)]
    # sum() starts from the integer 0 and Money refuses to add an integer.
    with pytest.raises(TypeError):
        sum(monies)
    assert total(monies) == sum(monies[1:], monies[0])
    assert total(monies) == Money("3", BTC)
