"""Text produced by ``format``: every flag, and the ways it refuses to guess."""

from __future__ import annotations

from decimal import (
    ROUND_CEILING,
    ROUND_DOWN,
    ROUND_FLOOR,
    ROUND_HALF_UP,
    ROUND_UP,
    Decimal,
)

import pytest

from cryptomoney import (
    BTC,
    ETH,
    USDT,
    Asset,
    Money,
    from_wei,
    parse_amount,
    parse_money,
)

COARSE = Asset("POINTS", 0)

# The integer part is separated in threes from the right, whatever its length.
GROUPED_INTEGERS = (
    ("0", "0"),
    ("1", "1"),
    ("12", "12"),
    ("123", "123"),
    ("1000", "1,000"),
    ("1234", "1,234"),
    ("12345", "12,345"),
    ("123456", "123,456"),
    ("1234567", "1,234,567"),
)

FLAG_COMBINATIONS = (
    {"plus": True, "group": True},
    {"plus": True, "trim": True},
    {"plus": True, "group": True, "trim": True},
    {"group": True, "trim": True},
)
FLAG_IDS = tuple("-".join(sorted(flags)) for flags in FLAG_COMBINATIONS)

COMBINATION_UNITS = (0, 1, -1, 123_456_789, -1_000_000_000, 10**12)


def test_the_rounding_mode_is_checked_even_when_nothing_is_shortened():
    money = Money("0.5", BTC)
    assert money.format(rounding=ROUND_UP) == "0.50000000 BTC"
    assert money.format(rounding=ROUND_UP) == money.format()
    with pytest.raises(ValueError, match="unknown rounding mode"):
        money.format(rounding="ROUND_SOMEHOW")
    with pytest.raises(ValueError, match="unknown rounding mode"):
        money.format(rounding="round_down")
    with pytest.raises(TypeError):
        money.format(rounding=1)


def test_decimals_must_be_an_int_the_asset_has():
    money = Money("0.5", BTC)
    with pytest.raises(TypeError):
        money.format(decimals=True)
    with pytest.raises(TypeError):
        money.format(decimals=False)
    with pytest.raises(TypeError):
        money.format(decimals="2")
    with pytest.raises(TypeError):
        money.format(decimals=2.0)
    with pytest.raises(ValueError, match="between 0 and 8"):
        money.format(decimals=-1)
    with pytest.raises(ValueError, match="between 0 and 8"):
        money.format(decimals=9)
    # The options are keyword only, so a bare number is not read as decimals.
    with pytest.raises(TypeError):
        money.format(2)


def test_dropping_zeros_needs_no_mode_but_dropping_a_digit_does(asset):
    whole = Money.from_base_units(10**asset.decimals, asset)
    assert whole.format(decimals=0) == f"1 {asset.symbol}"
    assert whole.format(trim=True) == f"1 {asset.symbol}"
    assert Money.zero(asset).format(decimals=0) == f"0 {asset.symbol}"

    smallest = Money.from_base_units(1, asset)
    assert smallest.format(decimals=asset.decimals) == smallest.format()
    with pytest.raises(ValueError, match="does not fit"):
        smallest.format(decimals=asset.decimals - 1)
    assert smallest.format(decimals=0, rounding=ROUND_UP) == f"1 {asset.symbol}"


def test_an_amount_rounded_away_carries_no_sign():
    satoshi = Money.from_base_units(-1, BTC)
    assert satoshi.format(decimals=4, rounding=ROUND_DOWN) == "0.0000 BTC"
    assert satoshi.format(decimals=4, rounding=ROUND_CEILING) == "0.0000 BTC"
    assert satoshi.format(decimals=4, rounding=ROUND_FLOOR) == "-0.0001 BTC"
    # The sign is read from the quantized amount, so plus= has nothing to add
    # and trim= is left with a plain zero.
    assert satoshi.format(decimals=4, rounding=ROUND_DOWN, plus=True) == "0.0000 BTC"
    assert satoshi.format(decimals=4, rounding=ROUND_DOWN, trim=True) == "0 BTC"
    assert parse_money(satoshi.format(decimals=4, rounding=ROUND_DOWN)).is_zero

    half = Money("-0.5", BTC)
    assert half.format(decimals=0, rounding=ROUND_DOWN) == "0 BTC"
    assert half.format(decimals=0, rounding=ROUND_HALF_UP) == "-1 BTC"
    assert half.format(decimals=0, rounding=ROUND_FLOOR) == "-1 BTC"


def test_plus_signs_a_positive_amount_only(asset):
    one = Money.from_base_units(1, asset)
    zero = Money.zero(asset)
    assert one.format(plus=True) == f"+{one.format()}"
    assert (-one).format(plus=True) == (-one).format()
    assert (-one).format().startswith("-")
    assert zero.format(plus=True) == zero.format()
    assert parse_money(one.format(plus=True)) == one


@pytest.mark.parametrize("digits,grouped", GROUPED_INTEGERS)
def test_group_separates_the_integer_in_threes(digits, grouped):
    money = Money(digits, USDT)
    assert money.format(group=True, trim=True, symbol=False) == grouped
    assert money.format(group=True, symbol=False) == f"{grouped}.000000"
    assert parse_amount(money.format(group=True, symbol=False), USDT) == money


def test_group_leaves_the_fraction_alone():
    assert Money("1234567.5", USDT).format(group=True) == "1,234,567.500000 USDT"
    assert (
        Money("-1234567.5", USDT).format(group=True, trim=True)
        == "-1,234,567.5 USDT"
    )
    assert from_wei(1).format(group=True) == "0.000000000000000001 ETH"
    assert Money("1", ETH).format(group=True, symbol=False) == "1." + "0" * 18

    big = Money(Decimal("1E+30"), ETH)
    assert big.format(group=True, trim=True, symbol=False) == "1," + ",".join(
        ["000"] * 10
    )
    assert parse_money(big.format(group=True)) == big


def test_trim_drops_trailing_zeros_only():
    assert Money("1.10", BTC).format(trim=True) == "1.1 BTC"
    assert Money("1.0001", BTC).format(trim=True) == "1.0001 BTC"
    assert Money("1", BTC).format(trim=True) == "1 BTC"
    assert Money("0.5", BTC).format(decimals=8, trim=True) == "0.5 BTC"
    assert (
        Money("1.5", BTC).format(decimals=0, rounding=ROUND_DOWN, trim=True)
        == "1 BTC"
    )
    # An asset without decimals has no fraction for trim= to touch.
    assert Money("5", COARSE).format(trim=True) == "5 POINTS"
    assert Money("5", COARSE).format(decimals=0, rounding=ROUND_UP) == "5 POINTS"


def test_symbol_false_leaves_the_number_alone(asset):
    money = Money.from_base_units(-12_345, asset)
    number = money.format(symbol=False)
    assert asset.symbol not in number
    assert str(money) == f"{number} {asset.symbol}"
    assert parse_amount(number, asset) == money


@pytest.mark.parametrize("flags", FLAG_COMBINATIONS, ids=FLAG_IDS)
def test_the_flags_combine_into_text_that_reads_back(asset, flags):
    for units in COMBINATION_UNITS:
        money = Money.from_base_units(units, asset)
        number = money.format(symbol=False, **flags)
        assert "e" not in number.lower()
        # Grouping separates with a comma, so the number stays one token and the
        # symbol is still the last word of the text.
        assert " " not in number
        assert parse_amount(number, asset) == money
        assert parse_money(money.format(**flags)) == money
