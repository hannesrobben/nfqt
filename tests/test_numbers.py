"""Locale-neutral number formatting and parsing (no Qt)."""

import math

import pytest

from nfqt.numbers import format_number, parse_number

NBSP = " "


def test_defaults_are_locale_neutral():
    assert format_number(18.4, 1) == "18.4"
    assert format_number(18.44, 1) == "18.4"
    assert format_number(-0.25, 2) == "-0.25"
    assert format_number(3, 0) == "3"
    assert format_number(1234567.891, 2) == "1234567.89"


def test_german_callers_pass_the_comma():
    assert format_number(18.4, 1, decimal=",") == "18,4"
    assert format_number(632.8, 1, decimal=",", unit="nm") == f"632,8{NBSP}nm"
    assert format_number(632.8, 1, decimal=",", unit="nm", nbsp=False) == "632,8 nm"
    assert format_number(1234567.891, 2, decimal=",", group=".") == "1.234.567,89"
    assert format_number(-1234.5, 1, decimal=",", group=".") == "-1.234,5"
    assert format_number(999.5, 1, decimal=",", group=".") == "999,5"


def test_minus_sign_and_negative_zero():
    assert format_number(-2.5, 1, minus="−") == "−2.5"
    assert format_number(-0.04, 1) == "0.0"  # no "-0.0"
    assert format_number(-0.0, 2) == "0.00"


def test_non_finite_values():
    assert format_number(math.nan, 2) == "NaN"
    assert format_number(math.inf, 2, unit="µm") == f"∞{NBSP}µm"
    assert format_number(-math.inf, 2, minus="−") == "−∞"


def test_invalid_arguments():
    with pytest.raises(ValueError):
        format_number(1.0, -1)
    with pytest.raises(ValueError):
        format_number(1.0, 1, decimal=",", group=",")
    with pytest.raises(ValueError):
        format_number(1.0, 1, decimal="")


@pytest.mark.parametrize("value,decimals", [(18.4, 1), (-27.65, 2), (0.0, 3), (1234567.25, 2),
                                            (-0.004, 3), (42, 0)])
@pytest.mark.parametrize("decimal,group", [(".", ""), (",", ""), (",", "."), (".", ",")])
def test_round_trip(value, decimals, decimal, group):
    text = format_number(value, decimals, decimal=decimal, group=group, unit="µm")
    back = parse_number(text, decimal=decimal, group=group, unit="µm")
    assert back == pytest.approx(round(value, decimals), abs=10 ** -(decimals + 6))


def test_parse_accepts_signs_spaces_and_non_finite():
    assert parse_number(" 18.4 ") == 18.4
    assert parse_number("18,4", decimal=",") == 18.4
    assert parse_number("+3") == 3.0
    assert parse_number("−2,5", decimal=",") == -2.5
    assert parse_number(f"1{NBSP}234,5", decimal=",", group=NBSP) == 1234.5
    assert math.isnan(parse_number("NaN"))
    assert parse_number("∞") == math.inf and parse_number("-∞") == -math.inf
    assert parse_number(f"-∞{NBSP}µm", unit="µm") == -math.inf


def test_parse_refuses_ambiguous_or_broken_text():
    for text, kw in [("18.4", {"decimal": ","}), ("1,234.5", {}), ("", {}), ("abc", {}),
                     ("1.2.3", {}), ("18,4", {}), ("1e5", {}), ("12 µm", {})]:
        with pytest.raises(ValueError):
            parse_number(text, **kw)
