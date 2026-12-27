"""Number text for labels, summaries and undo descriptions, with explicit separators (no Qt).

The defaults are locale-neutral (``"."``, no grouping, ASCII minus); German callers pass
``decimal=","`` (and, if wanted, ``group="."``). Qt-free modules of the GUIs (working state,
parameter registry) format through here; widgets use :func:`nfqt.i18n.fmt`, which takes the
separators from the default ``QLocale`` and calls :func:`format_number`.
"""

from __future__ import annotations

import math
import re

__all__ = ["format_number", "parse_number"]

_NBSP = " "
_NARROW_NBSP = " "
_MINUS_SIGNS = ("-", "−")
_INFINITY = "∞"
_NAN = "NaN"


def _check_separators(decimal: str, group: str) -> None:
    if not decimal:
        raise ValueError("the decimal separator must not be empty")
    if decimal == group:
        raise ValueError(f"decimal and group separator are both {decimal!r}")


def format_number(value: float, decimals: int, *, decimal: str = ".", group: str = "",
                  unit: str = "", nbsp: bool = True, minus: str = "-") -> str:
    """Format ``value`` with ``decimals`` digits after the separator.

    Parameters
    ----------
    value : float
    decimals : int
        Digits after the decimal separator (0: none, no separator).
    decimal : str
        Decimal separator (``","`` for German).
    group : str
        Thousands separator of the integer part (default: none).
    unit : str
        Appended after a space; empty: no unit.
    nbsp : bool
        Use a no-break space between number and unit, so a line never breaks inside "18,4 µm".
    minus : str
        Minus sign (``"\\u2212"`` for the typographic minus).

    Returns
    -------
    str
        ``"NaN"`` for NaN and ``"∞"`` / ``minus + "∞"`` for infinities; a value that rounds to
        zero has no sign ("0.0", never "-0.0").
    """
    decimals = int(decimals)
    if decimals < 0:
        raise ValueError(f"decimals must be >= 0, got {decimals}")
    _check_separators(decimal, group)
    value = float(value)
    if math.isnan(value):
        number = _NAN
    elif math.isinf(value):
        number = (minus if value < 0 else "") + _INFINITY
    else:
        text = f"{abs(value):.{decimals}f}"
        integer, _, fraction = text.partition(".")
        if group:
            head = len(integer) % 3 or 3
            parts = [integer[:head]] + [integer[i:i + 3] for i in range(head, len(integer), 3)]
            integer = group.join(parts)
        number = integer + (decimal + fraction if fraction else "")
        if value < 0 and any(c not in "0" for c in text.replace(".", "")):
            number = minus + number
    if not unit:
        return number
    return number + (_NBSP if nbsp else " ") + unit


def parse_number(text: str, decimal: str = ".", *, group: str = "", unit: str = "") -> float:
    """Parse a number written by :func:`format_number` (or typed by a user).

    Parameters
    ----------
    text : str
        Surrounding white space (also no-break spaces) is ignored. Signs ``+``, ``-`` and
        ``\\u2212`` are accepted, and ``NaN`` / ``∞`` / ``inf``.
    decimal, group : str
        Separators; a separator that is not one of them makes the text invalid, so "18.4" is
        refused with ``decimal=","`` instead of being read as 184.
    unit : str
        A unit that may follow the number (removed before parsing).

    Raises
    ------
    ValueError
        Empty, ambiguous or malformed text; exponents are not accepted.
    """
    _check_separators(decimal, group)
    spaces = " \t" + _NBSP + _NARROW_NBSP
    body = str(text).strip(spaces)
    if unit and body.endswith(unit):
        body = body[: -len(unit)].rstrip(spaces)
    sign = 1.0
    if body[:1] in (*_MINUS_SIGNS, "+"):
        sign = -1.0 if body[0] in _MINUS_SIGNS else 1.0
        body = body[1:]
    if body in (_NAN, "nan"):
        return math.nan
    if body in (_INFINITY, "inf"):
        return sign * math.inf
    if group:
        body = body.replace(group, "")
    integer, sep, fraction = body.partition(decimal)
    if not re.fullmatch(r"\d+", integer or "") or (sep and not re.fullmatch(r"\d+", fraction)):
        raise ValueError(f"not a number with decimal separator {decimal!r}: {text!r}")
    return sign * float(f"{integer}.{fraction}" if sep else integer)
