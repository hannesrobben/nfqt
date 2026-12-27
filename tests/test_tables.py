"""DiffTable: cells that differ from the reference column carry a tint and bold text (offscreen)."""

import math

import numpy as np
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QColor  # noqa: E402
from PySide6.QtWidgets import QAbstractItemView  # noqa: E402

from nfqt.table_io import read_csv  # noqa: E402
from nfqt.tables import DiffTable, default_equal  # noqa: E402

ROWS = ["Window", "Edge falloff", "Filter radius", "Distance z", "Pore depth"]
COLUMNS = ["A", "B", "C", "D"]
CELLS = [
    ["Tukey", "Hard edge", "Gauss", "Tukey"],
    [0.18, None, None, 0.18],
    [94, 94, 94, 48],
    [18.4, 18.4, 18.4, 18.4],
    [1.27, 1.41, 0.79, 0.12],
]
PARAMETER_DIFFS = {(0, 1), (0, 2), (1, 1), (1, 2), (2, 3)}
TINT = QColor("#F2D3D7")


def _table(qtbot, **kwargs):
    table = DiffTable(**{k: kwargs.pop(k) for k in ("tint",) if k in kwargs})
    qtbot.addWidget(table)
    table.set_data(ROWS, COLUMNS, CELLS, **kwargs)
    return table


def _marked(table):
    """Cells with tint, bold font, tooltip and accessible description, checked to agree."""
    marked = set()
    for row in range(table.rowCount()):
        for column in range(table.columnCount()):
            item = table.item(row, column)
            cues = (item.data(Qt.ItemDataRole.BackgroundRole) is not None, item.font().bold(),
                    bool(item.toolTip()),
                    bool(item.data(Qt.ItemDataRole.AccessibleDescriptionRole)))
            assert len(set(cues)) == 1, f"cell {(row, column)} has partial cues {cues}"
            if cues[0]:
                marked.add((row, column))
    return marked


def test_marks_exactly_the_cells_that_differ_from_the_reference(qtbot):
    table = _table(qtbot, compared_rows=range(4))
    assert table.rowCount() == 5 and table.columnCount() == 4
    assert table.differences == frozenset(PARAMETER_DIFFS)
    assert _marked(table) == PARAMETER_DIFFS
    item = table.item(2, 3)
    assert item.background().color() == TINT
    assert item.font().bold()
    assert item.toolTip() == "differs from A"
    assert item.data(Qt.ItemDataRole.AccessibleDescriptionRole) == "differs from A"
    assert not table.item(2, 0).font().bold()


def test_all_rows_are_compared_by_default(qtbot):
    table = _table(qtbot)
    assert table.differences == frozenset(PARAMETER_DIFFS | {(4, 1), (4, 2), (4, 3)})
    assert _marked(table) == set(table.differences)


def test_headers_and_default_texts(qtbot):
    table = _table(qtbot)
    assert [table.horizontalHeaderItem(c).text() for c in range(4)] == COLUMNS
    assert [table.verticalHeaderItem(r).text() for r in range(5)] == ROWS
    assert table.item(1, 0).text() == "0.18"
    assert table.item(1, 1).text() == ""
    assert table.item(2, 3).text() == "48"
    assert table.item(0, 2).text() == "Gauss"


def test_formatter_sets_the_displayed_text_but_comparison_uses_values(qtbot):
    def formatter(row, column, value):
        if value is None:
            return "none"
        return f"{value} px" if row == 2 else str(value).replace(".", ",")

    table = _table(qtbot, formatter=formatter, compared_rows=range(4))
    assert table.item(1, 1).text() == "none"
    assert table.item(1, 0).text() == "0,18"
    assert table.item(2, 3).text() == "48 px"
    assert table.differences == frozenset(PARAMETER_DIFFS)


def test_other_reference_column(qtbot):
    table = _table(qtbot, reference_column=3, compared_rows=[2])
    assert table.differences == frozenset({(2, 0), (2, 1), (2, 2)})
    assert table.item(2, 0).toolTip() == "differs from D"
    assert not table.item(2, 3).font().bold()


def test_custom_equality(qtbot):
    table = _table(qtbot, compared_rows=[4], equal=lambda a, b: abs(a - b) <= 0.5)
    assert table.differences == frozenset({(4, 3)})


def test_highlight_off_marks_nothing(qtbot):
    table = _table(qtbot, highlight=False)
    assert table.differences == frozenset()
    assert _marked(table) == set()


def test_new_data_clears_old_marks(qtbot):
    table = _table(qtbot)
    table.set_data(["x"], ["A", "B"], [[1, 1]])
    assert table.rowCount() == 1 and table.columnCount() == 2
    assert table.differences == frozenset()
    assert _marked(table) == set()


def test_tint_is_configurable_and_reapplied(qtbot):
    table = _table(qtbot, tint="#00FF00", compared_rows=range(4))
    assert table.tint == QColor("#00FF00")
    assert table.item(0, 1).background().color() == QColor("#00FF00")
    table.set_tint(QColor("#0000FF"))
    assert table.item(0, 1).background().color() == QColor("#0000FF")
    assert table.item(0, 0).data(Qt.ItemDataRole.BackgroundRole) is None
    with pytest.raises(ValueError):
        table.set_tint("no colour")


def test_default_tint_is_the_soft_accent(qtbot):
    table = DiffTable()
    qtbot.addWidget(table)
    assert table.tint == TINT


def test_cells_are_read_only(qtbot):
    table = _table(qtbot)
    assert table.editTriggers() == QAbstractItemView.EditTrigger.NoEditTriggers
    for row in range(table.rowCount()):
        for column in range(table.columnCount()):
            assert not table.item(row, column).flags() & Qt.ItemFlag.ItemIsEditable


def test_to_rows_returns_values_or_texts(qtbot):
    table = _table(qtbot, row_header="Parameter", formatter=lambda r, c, v: f"<{v}>")
    header, rows = table.to_rows()
    assert header == ["Parameter", *COLUMNS]
    assert rows[1] == ["Edge falloff", 0.18, None, None, 0.18]
    assert len(rows) == 5
    _, texts = table.to_rows(as_text=True)
    assert texts[1] == ["Edge falloff", "<0.18>", "<None>", "<None>", "<0.18>"]


def test_export_csv_round_trip_with_semicolon_and_decimal_comma(tmp_path, qtbot):
    table = _table(qtbot, row_header="Parameter")
    path = table.export_csv(tmp_path / "variants.csv", delimiter=";", decimal=",")
    header, rows = read_csv(path, delimiter=";")
    assert header == ["Parameter", *COLUMNS]
    assert rows[1] == ["Edge falloff", "0,18", "", "", "0,18"]
    assert rows[3] == ["Distance z", "18,4", "18,4", "18,4", "18,4"]
    with pytest.raises(FileExistsError):
        table.export_csv(path, delimiter=";", decimal=",")
    table.export_csv(path, overwrite=True, as_text=True)
    assert read_csv(path)[1][1] == ["Edge falloff", "0.18", "", "", "0.18"]


@pytest.mark.parametrize("args, kwargs", [
    ((["a", "b"], ["A"], [[1]]), {}),                    # rows and row labels differ
    ((["a"], ["A", "B"], [[1]]), {}),                    # ragged row
    ((["a"], [], [[]]), {}),                             # no column
    ((["a"], ["A"], [[1]]), {"reference_column": 1}),
    ((["a"], ["A"], [[1]]), {"reference_column": -1}),
    ((["a"], ["A"], [[1]]), {"compared_rows": [1]}),
])
def test_invalid_data_is_refused(qtbot, args, kwargs):
    table = DiffTable()
    qtbot.addWidget(table)
    with pytest.raises(ValueError):
        table.set_data(*args, **kwargs)


def test_default_equal():
    assert default_equal(math.nan, float("nan"))
    assert default_equal(np.float32("nan"), math.nan)
    assert default_equal(None, None)
    assert default_equal(1, 1.0)
    assert default_equal(np.array([1, 2]), np.array([1, 2]))
    assert not default_equal(np.array([1, 2]), np.array([1, 3]))
    assert not default_equal(np.array([1, 2]), np.array([1, 2, 3]))
    assert not default_equal(None, 0)
    assert not default_equal("a", "b")
    assert not default_equal(math.nan, 1.0)
