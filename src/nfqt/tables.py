"""Read-only comparison table that marks the cells differing from a reference column.

``DiffTable`` shows values side by side, for example parameter sets A to D (rows = parameters,
columns = variants). A cell whose value differs from the reference column in its row gets two cues,
so the difference does not depend on colour alone: a tint (default ``#F2D3D7``, the redesign's
``accent_soft``) and bold text, plus the tooltip and accessible description "differs from <column>".
Rows that hold results rather than settings can be left out of the comparison (``compared_rows``).

Values are compared, not their texts; a ``formatter`` decides only what is shown. ``to_rows`` and
``export_csv`` give the values (or the shown texts) for :func:`nfqt.table_io.write_csv`.
"""

from __future__ import annotations

import math
import numbers
import os
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from typing import Any

import numpy as np
from PySide6.QtCore import QCoreApplication, Qt
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (QAbstractItemView, QHeaderView, QTableWidget, QTableWidgetItem,
                               QWidget)

from nfqt.table_io import format_value, write_csv

__all__ = ["DEFAULT_TINT", "DiffTable", "default_equal"]

DEFAULT_TINT = "#F2D3D7"
"""Tint of differing cells (the ``accent_soft`` token of the OffAxisHolo redesign)."""

Formatter = Callable[[int, int, Any], str]
"""``formatter(row, column, value) -> str``: text shown in a cell."""


def _is_nan(value: Any) -> bool:
    return (isinstance(value, numbers.Real) and not isinstance(value, numbers.Integral)
            and math.isnan(value))


def default_equal(a: Any, b: Any) -> bool:
    """Exact equality for table cells.

    NaN equals NaN (both mean "no value"); NumPy arrays are equal when shape and elements agree;
    everything else uses ``==`` (so ``1 == 1.0``). There is no tolerance: pass ``equal=`` to
    :meth:`DiffTable.set_data` for one.

    Parameters
    ----------
    a, b : object

    Returns
    -------
    bool
    """
    if a is b:
        return True
    if _is_nan(a) or _is_nan(b):
        return _is_nan(a) and _is_nan(b)
    if isinstance(a, np.ndarray) or isinstance(b, np.ndarray):
        return bool(np.array_equal(np.asarray(a), np.asarray(b)))
    return bool(a == b)


def _color(value: QColor | str) -> QColor:
    color = QColor(value)
    if not color.isValid():
        raise ValueError(f"{value!r} is not a valid colour")
    return color


def _labels(labels: Iterable[str], what: str) -> list[str]:
    labels = list(labels)
    for label in labels:
        if not isinstance(label, str):
            raise TypeError(f"{what} must be str, got {type(label).__name__} {label!r}")
    return labels


def _default_formatter(row: int, column: int, value: Any) -> str:
    return format_value(value)


class DiffTable(QTableWidget):
    """Read-only table that marks cells differing from a reference column.

    Parameters
    ----------
    parent : QWidget, optional
    tint : QColor or str
        Background of differing cells.

    Notes
    -----
    A style sheet rule that sets ``QTableView::item { background: … }`` overrides item backgrounds
    in Qt, so the tint only shows when the application style sheet leaves item backgrounds to the
    model; the bold text, tooltip and accessible description remain either way.
    """

    def __init__(self, parent: QWidget | None = None, *, tint: QColor | str = DEFAULT_TINT):
        super().__init__(parent)
        self._tint = _color(tint)
        self._row_header = ""
        self._row_labels: list[str] = []
        self._column_labels: list[str] = []
        self._cells: list[list[Any]] = []
        self._texts: list[list[str]] = []
        self._differences: frozenset[tuple[int, int]] = frozenset()
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)

    # ----------------------------------------------------------------------------- data
    def set_data(self, row_labels: Sequence[str], column_labels: Sequence[str],
                 cells: Sequence[Sequence[Any]], *, reference_column: int = 0,
                 highlight: bool = True, equal: Callable[[Any, Any], bool] | None = None,
                 compared_rows: Iterable[int] | None = None, formatter: Formatter | None = None,
                 row_header: str = "") -> None:
        """Show ``cells`` and mark those that differ from the reference column.

        Parameters
        ----------
        row_labels : sequence of str
            Vertical header, one per row.
        column_labels : sequence of str
            Horizontal header, one per column (at least one).
        cells : sequence of sequences
            ``cells[row][column]``, one row per row label, each as long as ``column_labels``.
        reference_column : int
            Column the others are compared with; it is never marked itself.
        highlight : bool
            False shows the values without any marks.
        equal : callable, optional
            ``equal(value, reference_value) -> bool``; default :func:`default_equal`.
        compared_rows : iterable of int, optional
            Rows that are compared (e.g. settings, not results); default all rows.
        formatter : callable, optional
            ``formatter(row, column, value) -> str`` for the shown text; default
            :func:`nfqt.table_io.format_value` (locale-neutral, ``None`` / NaN empty).
        row_header : str
            First header cell of :meth:`to_rows` and :meth:`export_csv` (title of the label
            column).

        Raises
        ------
        ValueError
            Shapes that do not match the labels, no column, or a reference column or compared row
            out of range.
        TypeError
            A label is not a string.
        """
        row_labels = _labels(row_labels, "row labels")
        column_labels = _labels(column_labels, "column labels")
        if not isinstance(row_header, str):
            raise TypeError(f"row_header must be str, got {type(row_header).__name__}")
        n_rows, n_columns = len(row_labels), len(column_labels)
        if n_columns == 0:
            raise ValueError("the table needs at least one column")
        rows = [list(row) for row in cells]
        if len(rows) != n_rows:
            raise ValueError(f"{len(rows)} rows of cells for {n_rows} row labels")
        for index, row in enumerate(rows):
            if len(row) != n_columns:
                raise ValueError(f"row {index} (0-based) has {len(row)} cells for {n_columns} "
                                 "column labels")
        if (isinstance(reference_column, bool) or not isinstance(reference_column, int)
                or not 0 <= reference_column < n_columns):
            raise ValueError(f"reference_column {reference_column!r} is not a column index of "
                             f"{n_columns} columns")
        compared = range(n_rows) if compared_rows is None else sorted(set(compared_rows))
        for row in compared:
            if not 0 <= row < n_rows:
                raise ValueError(f"compared row {row} is not a row index of {n_rows} rows")
        equal = default_equal if equal is None else equal
        formatter = _default_formatter if formatter is None else formatter

        texts = [[formatter(r, c, rows[r][c]) for c in range(n_columns)] for r in range(n_rows)]
        differences: set[tuple[int, int]] = set()
        if highlight:
            for r in compared:
                reference = rows[r][reference_column]
                differences.update((r, c) for c in range(n_columns)
                                   if c != reference_column and not equal(rows[r][c], reference))

        self._row_header = row_header
        self._row_labels, self._column_labels = row_labels, column_labels
        self._cells, self._texts = rows, texts
        self._differences = frozenset(differences)
        note = QCoreApplication.translate("DiffTable", "differs from {column}").format(
            column=column_labels[reference_column])

        self.clear()
        self.setRowCount(n_rows)
        self.setColumnCount(n_columns)
        self.setHorizontalHeaderLabels(column_labels)
        self.setVerticalHeaderLabels(row_labels)
        flags = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
        for r in range(n_rows):
            for c in range(n_columns):
                item = QTableWidgetItem(texts[r][c])
                item.setFlags(flags)
                if (r, c) in self._differences:
                    item.setBackground(QBrush(self._tint))
                    font = item.font()
                    font.setBold(True)
                    item.setFont(font)
                    item.setToolTip(note)
                    item.setData(Qt.ItemDataRole.AccessibleDescriptionRole, note)
                self.setItem(r, c, item)

    @property
    def differences(self) -> frozenset[tuple[int, int]]:
        """``(row, column)`` of the marked cells."""
        return self._differences

    # ----------------------------------------------------------------------------- tint
    @property
    def tint(self) -> QColor:
        """Background of differing cells (a copy)."""
        return QColor(self._tint)

    def set_tint(self, color: QColor | str) -> None:
        """Change the tint, also of the cells marked already.

        Raises
        ------
        ValueError
            ``color`` is not a valid colour.
        """
        self._tint = _color(color)
        for row, column in self._differences:
            self.item(row, column).setBackground(QBrush(self._tint))

    # ----------------------------------------------------------------------------- export
    def to_rows(self, *, as_text: bool = False) -> tuple[list[str], list[list[Any]]]:
        """Return the table for :func:`nfqt.table_io.write_csv`.

        Parameters
        ----------
        as_text : bool
            False gives the values (numbers stay numbers, so ``write_csv`` applies its decimal
            separator); True gives the shown texts (e.g. with units from the formatter).

        Returns
        -------
        header : list of str
            ``[row_header, *column_labels]``.
        rows : list of list
            ``[row_label, *cells]`` per row.
        """
        source = self._texts if as_text else self._cells
        header = [self._row_header, *self._column_labels]
        return header, [[label, *row] for label, row in zip(self._row_labels, source, strict=True)]

    def export_csv(self, path: str | os.PathLike, *, as_text: bool = False,
                   **write_csv_kwargs: Any) -> Path:
        """Write :meth:`to_rows` with :func:`nfqt.table_io.write_csv`.

        Parameters
        ----------
        path : path-like
        as_text : bool
            See :meth:`to_rows`.
        **write_csv_kwargs
            ``delimiter``, ``decimal``, ``encoding``, ``float_format``, ``overwrite``.

        Returns
        -------
        Path
            The written file.
        """
        header, rows = self.to_rows(as_text=as_text)
        return write_csv(path, header, rows, **write_csv_kwargs)
