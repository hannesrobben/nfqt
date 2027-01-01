"""Write tables as CSV: locale-neutral defaults, explicit decimal separator, atomic, no overwrite.

``export_bundle`` writes arrays and JSON, which stay locale-free; tables for spreadsheets (parameter
comparisons, object measurements, profile metrics) need CSV in the convention of the reader. The
defaults are the neutral ones (``","`` between cells, ``"."`` in numbers, UTF-8). German callers
pass ``delimiter=";"`` and ``decimal=","``, and ``encoding="utf-8-sig"`` when Excel must show
characters such as "µ" correctly.

Rules:

- numbers are written with the given decimal separator: integers as integers, floats in their
  shortest round-trip form (``repr``) or with an explicit ``float_format``; NaN and ``None`` become
  an empty cell, infinities ``inf`` / ``-inf``; text is never changed;
- the file is written atomically (temporary file in the same folder, ``fsync``, ``os.replace``);
- an existing file is refused unless ``overwrite=True`` (a save dialog passes it after the user
  confirmed replacing the file).

Loads no Qt.
"""

from __future__ import annotations

import codecs
import csv
import io
import math
import numbers
import os
from collections.abc import Sequence
from pathlib import Path

import numpy as np

from nfqt.session import atomic_write_text

__all__ = ["DECIMAL_SEPARATORS", "format_value", "write_csv", "read_csv"]

DECIMAL_SEPARATORS = (".", ",")
"""Accepted decimal separators."""

_FORBIDDEN_DELIMITERS = ('"', "\r", "\n")


def _check_decimal(decimal: str) -> None:
    if decimal not in DECIMAL_SEPARATORS:
        raise ValueError(f"decimal must be one of {DECIMAL_SEPARATORS}, got {decimal!r}")


def _check_delimiter(delimiter: str, decimal: str) -> None:
    if not isinstance(delimiter, str) or len(delimiter) != 1:
        raise ValueError(f"delimiter must be one character, got {delimiter!r}")
    if delimiter in _FORBIDDEN_DELIMITERS:
        raise ValueError(f"delimiter {delimiter!r} is not allowed")
    if delimiter == decimal:
        raise ValueError(f"delimiter and decimal separator must differ (both {delimiter!r})")


def _check_float_format(float_format: str | None) -> None:
    if float_format is None:
        return
    if not isinstance(float_format, str):
        raise TypeError("float_format must be a format spec str, got "
                        f"{type(float_format).__name__}")
    if "," in float_format or "_" in float_format:
        raise ValueError(f"float_format {float_format!r}: grouping separators are not supported")
    if float_format.endswith("n"):
        raise ValueError(f"float_format {float_format!r}: 'n' follows the process locale; pass "
                         "decimal= instead")
    try:
        format(1.5, float_format)
    except ValueError as exc:
        raise ValueError(f"float_format {float_format!r} is not a float format spec: "
                         f"{exc}") from exc


def _format(value: object, decimal: str, float_format: str | None) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, (bool, np.bool_)):
        return str(bool(value))
    if isinstance(value, numbers.Integral):
        return str(int(value))
    if isinstance(value, numbers.Real):
        number = float(value)
        if math.isnan(number):
            return ""
        if math.isinf(number):
            return "inf" if number > 0 else "-inf"
        if float_format is not None:
            text = format(number, float_format)
        elif isinstance(value, np.floating):
            text = str(value)  # shortest form of the value's own precision (float32: "0.1")
        else:
            text = repr(number)
        return text if decimal == "." else text.replace(".", decimal)
    if isinstance(value, numbers.Number):
        raise TypeError(f"{type(value).__name__} value {value!r} has no CSV representation; "
                        "convert it first (e.g. real and imaginary part in two columns)")
    return str(value)


def format_value(value: object, *, decimal: str = ".", float_format: str | None = None) -> str:
    """Return the text of one table cell.

    Parameters
    ----------
    value : object
        ``None`` and NaN give ``""``; ``bool`` gives ``"True"`` / ``"False"``; integers (also NumPy)
        their digits; other real numbers their shortest round-trip form, or ``float_format``;
        infinities ``"inf"`` / ``"-inf"``; strings are returned unchanged; other objects ``str()``.
    decimal : {".", ","}
        Decimal separator of numbers.
    float_format : str, optional
        Format spec for non-integer numbers, e.g. ``".3f"`` or ``".4g"`` (no grouping, no ``n``).

    Returns
    -------
    str

    Raises
    ------
    TypeError
        For complex numbers and other non-real numbers (e.g. ``decimal.Decimal``).
    ValueError
        For an invalid ``decimal`` or ``float_format``.
    """
    _check_decimal(decimal)
    _check_float_format(float_format)
    return _format(value, decimal, float_format)


def write_csv(path: str | os.PathLike, header: Sequence[str], rows: Sequence[Sequence[object]], *,
              delimiter: str = ",", decimal: str = ".", encoding: str = "utf-8",
              float_format: str | None = None, overwrite: bool = False) -> Path:
    """Write a table as CSV atomically.

    Parameters
    ----------
    path : path-like
        Target file; its parent folder is created when missing.
    header : sequence of str
        Column names (at least one).
    rows : sequence of sequences
        Cells, each row as long as ``header``; formatted with :func:`format_value`.
    delimiter : str
        One character between cells (not ``'"'`` or a line break, not ``decimal``).
    decimal : {".", ","}
        Decimal separator of numbers.
    encoding : str
        Text encoding, e.g. ``"utf-8-sig"`` for Excel.
    float_format : str, optional
        Format spec for non-integer numbers (see :func:`format_value`).
    overwrite : bool
        Replace an existing file; without it an existing file is refused.

    Returns
    -------
    Path
        The written file. Lines end with CRLF (RFC 4180); cells containing the delimiter, a quote
        or a line break are quoted.

    Raises
    ------
    FileExistsError
        ``path`` exists and ``overwrite`` is false.
    ValueError
        Invalid options, an empty header or a row whose length differs from the header.
    TypeError
        A header entry is not a string or a cell has no CSV representation.
    LookupError
        Unknown ``encoding``.
    """
    path = Path(path)
    _check_decimal(decimal)
    _check_delimiter(delimiter, decimal)
    _check_float_format(float_format)
    codecs.lookup(encoding)
    header = list(header)
    if not header:
        raise ValueError("the header needs at least one column")
    for name in header:
        if not isinstance(name, str):
            raise TypeError(f"header entries must be str, got {type(name).__name__} {name!r}")
    if path.exists() and not overwrite:
        raise FileExistsError(f"{path} exists; pass overwrite=True to replace it")
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=delimiter, lineterminator="\r\n")
    writer.writerow(header)
    for index, row in enumerate(rows):
        cells = list(row)
        if len(cells) != len(header):
            raise ValueError(f"row {index} (0-based) has {len(cells)} cells, the header has "
                             f"{len(header)}")
        writer.writerow([_format(cell, decimal, float_format) for cell in cells])
    return atomic_write_text(path, buffer.getvalue(), encoding=encoding)


def read_csv(path: str | os.PathLike, *, delimiter: str = ",",
             encoding: str = "utf-8") -> tuple[list[str], list[list[str]]]:
    """Read a CSV file written by :func:`write_csv` (cells stay text).

    Parameters
    ----------
    path : path-like
    delimiter : str
        The delimiter the file was written with.
    encoding : str
        The encoding the file was written with (``"utf-8-sig"`` drops the byte order mark).

    Returns
    -------
    header : list of str
    rows : list of list of str

    Raises
    ------
    ValueError
        The file holds no header line.
    """
    with open(path, newline="", encoding=encoding) as handle:
        records = list(csv.reader(handle, delimiter=delimiter))
    if not records:
        raise ValueError(f"{path} holds no header line")
    return records[0], records[1:]
