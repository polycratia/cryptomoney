# cryptomoney

Crypto amounts without float bugs: decimal money, per-asset precision, satoshi
and wei units, parsing and formatting.

## Status

The core value objects (`Asset`, `Money`), the asset registry, arithmetic, base
unit conversion, allocation, totals, conversion at a rate, parsing and
formatting are implemented.

## Usage

```python
from decimal import Decimal

from cryptomoney import BTC, Money

balance = Money(Decimal("0.5"), BTC)
fee = Money("0.000125", BTC)

print(balance - fee)                      # 0.49987500 BTC
print(3 * fee)                            # 0.00037500 BTC
print((3 * fee).format(trim=True))        # 0.000375 BTC
```

`Money` is immutable, hashable and bound to one asset. Floats are refused at
construction, so rounding errors cannot enter a balance:

```python
Money(0.1, BTC)                  # TypeError: float is refused
Money("0.000000001", BTC)        # ValueError: BTC is divisible into 8 decimal places
Money("1", BTC) + Money("1", ETH)  # CurrencyMismatch
```

## Why not float

A `float` is binary. Decimal fractions like 0.1 have no exact binary form, so
the number you wrote is not the number you got, and the gap surfaces as soon as
it is added, multiplied or rounded:

```python
0.1 + 0.2        # 0.30000000000000004
1.1 * 3          # 3.3000000000000003
sum([0.1] * 10)  # 0.9999999999999999
round(2.675, 2)  # 2.67, not 2.68
int(0.29 * 100)  # 28
```

In a ledger that becomes three failure modes:

- **Balances stop reconciling.** Credit 0.1 BTC ten times and the balance is
  0.9999999999999999 BTC. The user asks to withdraw 1 BTC and the check says
  there is not enough, while every screen that shows 8 decimal places agrees
  the money is there.
- **Comparisons are almost true.** `total == expected` and `balance >= amount`
  decide payouts, and an error of 1e-17 decides them the wrong way. The bug is
  not in the branch, it is in the two numbers.
- **Digits fall off the end.** A double holds about 15 to 17 significant
  decimal digits. An ETH balance in wei needs more than that, so the smallest
  units stop existing:

  ```python
  float(10**18 + 1) == float(10**18)  # True, one wei rounded away
  ```

`Decimal` has none of this: it keeps the digits you wrote, in base ten, and
`Money` refuses a float at the door rather than converting one.

## Why not integers alone

Base units are exact, so the next instinct is to keep every amount as an `int`
of satoshi or wei. That is the right storage format and the wrong type to
compute with, because an integer carries no context:

- **It does not know its asset.** `50_000_000 + 50_000_000` runs whether the
  operands are satoshi or wei, and `balance > price` compares two chains
  happily. Nothing raises; the result is simply meaningless.
- **It does not know its scale.** `12_500_000` is 12.5 USDT at 6 decimals and
  0.125 BTC at 8. Read a field with the wrong asset's precision and the amount
  is off by a factor of 100 while still looking plausible.
- **It does not make division safe, only silent.** `10 // 3` drops a satoshi
  that has to end up somewhere, and `-10 // 3 == -4` floors towards minus
  infinity, so a refund of 10 satoshi split three ways pays out 12.
- **Rates lead back to the type you were avoiding.** A 0.15% fee is
  `units * 15 // 10_000` at one call site and `int(units * 0.0015)` at the
  next. The second is a float again, and neither says how it rounds.
- **Text is written by hand.** `units / 10**8` is another float and prints one
  satoshi as `1e-08`; reading user input means writing the same shifting code
  backwards, once per call site.

`Money` keeps the exactness of the integer and adds what it is missing: the
asset, its precision, and a rounding mode wherever the result may not fit.

```python
from decimal import ROUND_UP

from cryptomoney import BTC, ETH, Money, from_satoshi

Money("1", BTC) + Money("1", ETH)          # CurrencyMismatch, not a number
from_satoshi(12_500_000)                   # 0.12500000 BTC, the scale travels along
Money.from_base_units(-10, BTC).split(3)   # -4, -3, -3 satoshi, still -10 in total
Money("1", BTC).multiply("0.0015", rounding=ROUND_UP)  # 0.00150000 BTC
str(from_satoshi(1))                       # '0.00000001 BTC'
```

## Arithmetic

Sums and comparisons stay within one asset: mixing two assets raises
`CurrencyMismatch` instead of producing a number that means nothing. Addition,
subtraction and multiplication by a whole number are exact, so they are plain
operators. Anything that may not fit the asset's precision asks for its
rounding mode and has no default:

```python
from decimal import ROUND_DOWN, ROUND_HALF_UP

from cryptomoney import BTC, Money

Money("0.5", BTC) / 3                                      # TypeError: / is refused
Money("0.5", BTC).divide(3, rounding=ROUND_DOWN)           # 0.16666666 BTC
Money("1", BTC).multiply("0.015", rounding=ROUND_HALF_UP)  # 0.01500000 BTC
```

The result is quantized to the asset's precision with the mode you passed, so
nothing is ever trimmed behind your back. When the whole amount has to survive
the division, `split` works in base units and hands the remainder to the first
shares:

```python
from cryptomoney import BTC, Money, total

shares = Money("0.00000010", BTC).split(3)
[str(share) for share in shares]   # ['0.00000004 BTC', '0.00000003 BTC', '0.00000003 BTC']
total(shares)                      # 0.00000010 BTC
```

## Allocation

Shares are rarely equal. `allocate` divides an amount in proportion to integer
weights, again in base units, so the shares still add back up to the amount
exactly and the leftover units go to the earliest shares:

```python
from cryptomoney import BTC, Money

payout = Money("0.00000010", BTC)

[share.to_base_units() for share in payout.allocate([3, 1, 1])]  # [6, 2, 2]
[share.to_base_units() for share in payout.allocate([1, 1, 1])]  # [4, 3, 3]
Money.from_base_units(1, BTC).allocate([0, 1, 1])                # 0, 1 and 0 satoshi
```

A weight of zero always gets zero, even while a remainder is still being handed
out. `split(parts)` is `allocate([1] * parts)`. Weights that cannot describe a
division are refused rather than guessed: an empty sequence, a negative weight
and weights that are all zero each raise.

## Totals

`total` adds up many amounts of one asset. The built-in `sum` starts from the
integer `0` and `Money` refuses to add an integer, so the sum of a list is its
own function rather than a convention repeated at every call site:

```python
from cryptomoney import BTC, ETH, Money, total

shares = Money("0.00000010", BTC).split(3)

total(shares)                               # 0.00000010 BTC
total([], asset=BTC)                        # 0.00000000 BTC
total([])                                   # ValueError, the asset is unknown
total([Money("1", BTC), Money("1", ETH)])   # CurrencyMismatch
```

The addition happens in a context wide enough for every digit of every amount,
so a balance in wei keeps its smallest units however long the list is. The
asset comes from the amounts themselves; `asset=` names it instead, which is
what an iterable that may be empty needs, and it is then the asset every amount
is checked against.

## The rounding contract

Every step that can land below an asset's precision takes `rounding=` and has
no default: `multiply`, `divide`, `convert`, `parse_amount` on text that is
finer than the asset, and `format(decimals=...)` when digits have to go. The
accepted modes are the eight of `decimal`.

Six of them are defined towards or away from zero, so they treat an amount and
its negation alike, down to the last base unit:
`(-x).multiply(f, rounding=m) == -x.multiply(f, rounding=m)`. `ROUND_FLOOR` and
`ROUND_CEILING` are the two that are not, because they lean towards an infinity
instead. The suite writes this as a subtraction: `SYMMETRIC_MODES` is every
accepted mode minus the asymmetric pair named in `ASYMMETRIC_MODES`, so a mode
added to the package joins the symmetry test by default and has to opt out by
name rather than go untested. See `tests/test_invariants.py`.

Division by `/` is refused because the rounding of the result would be
implicit, and `divide(divisor, rounding=...)` asks for the mode. When the whole
amount has to survive instead, `allocate(weights)` and `split(parts)` work in
base units and hand the leftover units to the earliest shares, so they need no
mode and lose nothing. See `tests/test_round_trips.py`.

`format(decimals=..., rounding=...)` quantizes with the same mode as the
arithmetic, so the text agrees with the number it came from. A negative amount
is where the modes that look alike part ways:

```python
from decimal import ROUND_CEILING, ROUND_DOWN, ROUND_FLOOR

from cryptomoney import BTC, Money

refund = Money("-0.00012500", BTC)

refund.format(decimals=4, rounding=ROUND_DOWN)     # '-0.0001 BTC', towards zero
refund.format(decimals=4, rounding=ROUND_FLOOR)    # '-0.0002 BTC', towards minus infinity
refund.format(decimals=4, rounding=ROUND_CEILING)  # '-0.0001 BTC'
refund.format(decimals=4)                          # ValueError, no mode given
```

Above zero the pairs swap: `ROUND_DOWN` and `ROUND_FLOOR` then agree, and it is
`ROUND_UP` and `ROUND_CEILING` that are indistinguishable. See
`tests/test_precision_edges.py`.

## Assets

An `Asset` is a symbol plus the number of decimal places it is divisible into:
BTC has 8, ETH has 18, USDT has 6. The package ships a registry of common
assets, available both as constants and by symbol:

```python
from cryptomoney import ASSETS, ETH

ASSETS.get("ETH") is ETH   # True
"USDT" in ASSETS           # True
sorted(ASSETS.symbols())   # ['BNB', 'BTC', 'DOGE', 'ETH', 'LTC', 'SOL', 'USDC', 'USDT']
```

The defaults are a convenience, not a source of truth: the same ticker can have
different precision on different chains. Build your own registry when that
matters:

```python
from cryptomoney import ASSETS, Asset, AssetRegistry

assets = ASSETS.copy()
assets.register(Asset("USDT", 18), replace=True)  # USDT on BNB Smart Chain
assets.register(Asset("XMR", 12))

own = AssetRegistry([Asset("POINTS", 0)])         # or start from nothing
```

Looking up a symbol that is not registered raises `UnknownAsset`.

## Base units

Chain APIs speak integers: satoshi, wei, the smallest unit an asset is
divisible into. Conversion goes both ways and is exact:

```python
from cryptomoney import BTC, USDT, Money, from_wei, to_satoshi

to_satoshi(Money("0.5", BTC))            # 50000000
from_wei(1)                              # 0.000000000000000001 ETH

Money("12.5", USDT).to_base_units()      # 12500000
Money.from_base_units(12500000, USDT)    # 12.500000 USDT
```

An amount finer than its asset cannot be constructed in the first place, so a
conversion never has a remainder to round away. `to_base_units()` and
`from_base_units()` work for any asset; `to_satoshi`, `from_satoshi`, `to_wei`
and `from_wei` are the named shorthands for BTC and ETH.

## Conversion at a rate

`convert` moves an amount into another asset. The rate reads in one direction
only: units of the target per one unit of this asset. The result is quantized
to the target's precision with the mode you pass, and it carries the target
asset from there on:

```python
from decimal import ROUND_DOWN, ROUND_HALF_UP

from cryptomoney import BTC, USDT, Money

Money("0.4", BTC).convert(USDT, "62500.5", rounding=ROUND_HALF_UP)
# 25000.200000 USDT
Money("100", USDT).convert(BTC, "0.000016", rounding=ROUND_DOWN)
# 0.00160000 BTC
```

The quote in the other direction is the inverse rate, passed explicitly: a
reverse quote is never inferred, because the rounding of the inverse is a
decision about money and belongs to the caller. A rate is read like any other
amount, so a float is refused, and zero, a negative number and a non-finite
value are refused too:

```python
Money("1", BTC).convert(USDT, 60000.0, rounding=ROUND_DOWN)  # TypeError
Money("1", BTC).convert(USDT, "0", rounding=ROUND_DOWN)      # ValueError
Money("1", BTC).convert(USDT, "-1", rounding=ROUND_DOWN)     # ValueError
Money("1", BTC).convert(USDT, "1")                           # TypeError, no default mode
```

Converting into a coarser asset is where the mode earns its keep: one satoshi
at 0.5 USDT per BTC is five billionths of a USDT, which `ROUND_DOWN` turns
into nothing and `ROUND_UP` into one micro-USDT.

## Parsing

`parse_amount` reads one amount of an asset you already know, `parse_money`
also reads the symbol. Both take untrusted text: surrounding whitespace, a
leading sign, thousands separators and exponent notation are accepted, and the
symbol may come before, after or attached to the number:

```python
from cryptomoney import BTC, USDT, parse_amount, parse_money

parse_amount("0.5", BTC)          # 0.50000000 BTC
parse_amount(" 1 234.50 ", USDT)  # 1234.500000 USDT
parse_amount("1.25e3", USDT)      # 1250.000000 USDT
parse_money("0.5 BTC")            # 0.50000000 BTC
parse_money("12.5btc")            # 12.50000000 BTC
parse_money("BTC 0.5")            # 0.50000000 BTC
```

Text that does not describe exactly one amount raises `ParseError`, and an
amount finer than its asset is not rounded unless you say how:

```python
from decimal import ROUND_DOWN

parse_amount("1e-9", BTC)                       # ParseError: needs 9 decimal places
parse_amount("1e-9", BTC, rounding=ROUND_DOWN)  # 0.00000000 BTC
parse_amount("NaN", BTC)                        # ParseError
parse_amount(0.5, BTC)                          # TypeError: float is refused
parse_money("0.5 XMR")                          # UnknownAsset
```

`parse_money` looks the symbol up in `ASSETS` by default; pass `assets=` to use
your own registry. Input longer than 256 characters and exponents beyond ±64
are refused before any arithmetic happens, so a hostile string cannot become a
Decimal with millions of digits.

## Formatting

`format()` renders an amount as fixed point text. A wei amount never comes out
as `1E-18` and a large balance never turns into `1.2345E+7`:

```python
from decimal import ROUND_DOWN

from cryptomoney import BTC, USDT, Money, from_wei

fee = Money("0.00012500", BTC)

fee.format()                                 # '0.00012500 BTC'
fee.format(trim=True)                        # '0.000125 BTC'
fee.format(decimals=4, rounding=ROUND_DOWN)  # '0.0001 BTC'
fee.format(symbol=False)                     # '0.00012500'
str(from_wei(1))                             # '0.000000000000000001 ETH'
Money("1234567.5", USDT).format(group=True)  # '1,234,567.500000 USDT'
```

Shortening an amount needs a rounding mode: `fee.format(decimals=4)` raises
instead of dropping digits quietly, and `decimals` cannot ask for more places
than the asset has. `trim=True` drops trailing zeros, `group=True` inserts
thousands separators, `plus=True` keeps the sign on positive amounts and
`symbol=False` leaves the ticker out. `str(money)` is `format()` with its
defaults, and everything it produces can be read back by `parse_money`.

### One canonical form

An amount is quantized to its asset's precision the moment it is built, the
shape `from_base_units` already produced. Amounts that compare equal are then
the very same digits, so they share one `str`, one `format()` and one
`as_tuple`:

```python
from cryptomoney import BTC, Money, from_satoshi

Money("0.5", BTC) == from_satoshi(50_000_000)    # True, as before
str(Money("0.5", BTC))                           # '0.50000000 BTC'
str(from_satoshi(50_000_000))                    # '0.50000000 BTC'
Money("0.5", BTC).format(trim=True)              # '0.5 BTC', the short form
```

Nothing is rounded on the way in: an amount finer than its asset is still
refused at construction, so padding with zeros is all that ever happens.

## Installation

```bash
pip install cryptomoney
```

## Development

```bash
pip install -e ".[dev]"
python -m pytest
```

The suite is parameterized over every registered asset: round trips between
amounts, base units and text, the invariants of signs, ordering and hashing,
and the behaviour at the edges of each asset's precision. Random cases are
seeded per asset, so a failure comes back on the next run.

## License

MIT, see [LICENSE](LICENSE).

Maintained by [polycratia](https://polycratia.com).
