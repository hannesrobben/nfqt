"""Plot helpers of the redesign: small plots, value marks, cursor pair, curve set (Q18)."""

import numpy as np
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")
pytest.importorskip("pyqtgraph")

import pyqtgraph as pg  # noqa: E402
from PySide6.QtCore import QLocale  # noqa: E402

from nfqt.i18n import fmt, set_language  # noqa: E402
from nfqt.plots import (BoundedLines, CurveSet, CursorPair, LocaleAxis, MarkerLine,  # noqa: E402
                        mini_plot)
from nfqt.tokens import LIGHT, parse_hex  # noqa: E402


@pytest.fixture
def language():
    """Switch the default locale for one test and restore it afterwards."""
    previous = QLocale()
    yield set_language
    QLocale.setDefault(previous)


def _rgb(color) -> tuple[int, int, int]:
    c = pg.mkColor(color)
    return c.red(), c.green(), c.blue()


def _plot(qtbot, **kwargs):
    plot = mini_plot(**kwargs)
    qtbot.addWidget(plot)
    plot.resize(600, 160)
    plot.show()
    qtbot.waitExposed(plot)
    plot.setXRange(0.0, 40.0, padding=0)
    plot.setYRange(0.0, 5.0, padding=0)
    return plot


def test_mini_plot_without_axes_is_static_and_transparent(qtbot):
    plot = mini_plot()
    qtbot.addWidget(plot)
    item = plot.getPlotItem()
    assert isinstance(plot, pg.PlotWidget)
    assert not item.getAxis("left").isVisible() and not item.getAxis("bottom").isVisible()
    assert item.vb.state["mouseEnabled"] == [False, False]
    assert item.vb.menu is None or not item.menuEnabled()
    assert plot.backgroundBrush().style() == pg.QtCore.Qt.NoBrush  # the panel shows through


def test_mini_plot_with_locale_axes_in_token_colours(qtbot, language):
    language("de")
    plot = mini_plot(axes=True, tokens=LIGHT)
    qtbot.addWidget(plot)
    item = plot.getPlotItem()
    for name in ("left", "bottom"):
        axis = item.getAxis(name)
        assert isinstance(axis, LocaleAxis) and axis.isVisible()
        assert _rgb(axis.pen().color()) == parse_hex(LIGHT.tick)
        assert _rgb(axis.textPen().color()) == parse_hex(LIGHT.ink_muted)
    assert item.getAxis("bottom").tickStrings([2.5], 1.0, 0.5) == ["2,5"]


def test_marker_line_shows_a_value_tag(qtbot, language):
    language("de")
    plot = _plot(qtbot)
    marker = MarkerLine(plot, 18.4)
    assert marker.text() == "18,4" and marker.value() == pytest.approx(18.4)
    assert _rgb(marker.line.pen.color()) == parse_hex(LIGHT.accent)
    assert _rgb(marker.label.fill.color()) == parse_hex(LIGHT.accent)
    assert _rgb(marker.label.color) == parse_hex(LIGHT.white)
    assert not marker.line.movable
    marker.set_value(27.6)
    assert marker.text() == "27,6" and marker.line.value() == pytest.approx(27.6)
    plain = MarkerLine(plot, 18.4, "before 18.4", LIGHT.ink_muted, filled=False)
    assert plain.text() == "before 18.4" and plain.label.fill.style() == pg.QtCore.Qt.NoBrush
    assert _rgb(plain.label.color) == parse_hex(LIGHT.ink_muted)
    plain.remove()
    assert plain.line.scene() is None


def test_cursor_pair_keeps_order_and_labels_the_distance(qtbot, language):
    language("de")
    plot = _plot(qtbot)
    cursors = CursorPair(plot, (6.0, 34.2),
                         label_fmt=lambda p: f"Distance {fmt(p[1] - p[0], 1, 'µm')}",
                         bounds=(0.0, 40.0))
    assert isinstance(cursors.bounded, BoundedLines) and len(cursors.lines) == 2
    assert cursors.label_text() == "Distance 28,2 µm"
    assert cursors.label_item.pos().x() == pytest.approx(20.1)
    for line in cursors.lines:
        assert _rgb(line.pen.color()) == parse_hex(LIGHT.accent) and line.movable
        assert line.markers, "triangle head"
    first, second = cursors.dimension_items
    xs1, ys1 = first.getData()
    xs2, ys2 = second.getData()
    assert xs1[0] == pytest.approx(6.0) and xs2[-1] == pytest.approx(34.2)
    assert xs1[-1] < 20.1 < xs2[0]  # the line breaks around the label
    assert ys1[0] == pytest.approx(cursors.label_item.pos().y())
    live, done = [], []
    cursors.moved.connect(live.append)
    cursors.changed.connect(done.append)
    cursors.lines[1].setValue(50.0)  # beyond the bound
    assert cursors.positions() == pytest.approx((6.0, 40.0))
    cursors.lines[0].setValue(45.0)  # cannot pass the other cursor
    assert cursors.positions()[0] <= 40.0
    assert live and done == []
    cursors.lines[0].setValue(10.0)
    cursors.lines[0].sigPositionChangeFinished.emit(cursors.lines[0])
    assert done[-1] == pytest.approx((10.0, 40.0))
    assert cursors.label_text() == f"Distance {fmt(30.0, 1, 'µm')}"
    cursors.set_positions((5.0, 15.0))
    assert cursors.positions() == pytest.approx((5.0, 15.0))
    assert cursors.label_item.pos().x() == pytest.approx(10.0)


def test_cursor_pair_default_label_and_refresh(qtbot, language):
    language("de")
    plot = _plot(qtbot)
    state = {"plateau": 4.05}
    cursors = CursorPair(plot, (6.0, 34.2))
    assert cursors.label_text() == fmt(28.2, 1)
    cursors.set_label_fmt(lambda p: f"Plateau {fmt(state['plateau'], 2)}")
    assert cursors.label_text() == "Plateau 4,05"
    state["plateau"] = 3.5
    cursors.refresh()
    assert cursors.label_text() == "Plateau 3,50"
    with pytest.raises(ValueError):
        CursorPair(plot, (1.0, 2.0, 3.0))


def test_curve_set_adds_updates_and_removes_by_name(qtbot):
    plot = _plot(qtbot)
    curves = CurveSet(plot)
    x = np.linspace(0, 40, 50)
    curves.set_curves({"object 1": (x, np.sin(x), None),
                       "object 2": (x, np.cos(x), LIGHT.series_2)})
    items = curves.curves()
    assert set(items) == {"object 1", "object 2"}
    assert _rgb(items["object 1"].opts["pen"].color()) == parse_hex(LIGHT.series_1)
    assert _rgb(items["object 2"].opts["pen"].color()) == parse_hex(LIGHT.series_2)
    first = items["object 1"]
    curves.set_curves({"object 1": (x, 2 * np.sin(x), None)})
    assert curves.curves()["object 1"] is first  # updated in place
    assert np.allclose(first.getData()[1], 2 * np.sin(x))
    assert items["object 2"].scene() is None and set(curves.curves()) == {"object 1"}
    curves.clear()
    assert curves.curves() == {} and first.scene() is None
    with pytest.raises(ValueError):
        curves.set_curves({"bad": (x, x[:3], None)})
