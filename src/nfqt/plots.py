"""Small plot helpers: movable limit lines that cannot cross (e.g. PSD band limits), plain axes, a
logarithmic axis that labels only 1, 2 and 5 of every decade, and an axis with the decimal
separator of the default locale.

For the redesign of 2026-12-27 (Q18): :func:`mini_plot` (a small, static plot for curves in
panels and sheets), :class:`MarkerLine` (a vertical line with a value tag such as "18,4"),
:class:`CursorPair` (two red cursors with triangle heads on :class:`BoundedLines` and a dimension
line with a centred label such as "Distance 28.2 µm, plateau 4.05 µm") and :class:`CurveSet`
(curves kept by name). Colours come from :mod:`nfqt.tokens`, numbers from :func:`nfqt.i18n.fmt`.

Adapted from ConfocalStudio ``spectrum_window.py`` (colleague, used with permission).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QLocale, QObject, Signal

from .i18n import fmt
from .tokens import LIGHT, Tokens

__all__ = ["BoundedLines", "DecadeAxis", "LocaleAxis", "plain_axes", "mini_plot", "MarkerLine",
           "CursorPair", "CurveSet"]


def plain_axes(plot) -> None:
    """Show axis values as they are, without pyqtgraph's automatic scaling such as "(x0.001)".

    The automatic SI prefix turns 0.3 rad into "300 rad (x0.001)", which operators misread (Q7).

    Parameters
    ----------
    plot : pyqtgraph.PlotWidget or pyqtgraph.PlotItem
    """
    item = plot.getPlotItem() if hasattr(plot, "getPlotItem") else plot
    for name in ("left", "bottom", "right", "top"):
        item.getAxis(name).enableAutoSIPrefix(False)


class DecadeAxis(pg.AxisItem):
    """Logarithmic axis that labels only 1, 2 and 5 of every decade (Q9).

    pyqtgraph labels every minor tick of a log axis, so 0.05 to 0.1 run into each other. Two GUIs need
    the readable axis: the PSD plots of OffAxisHolo (L29) and MIRA (MI-105). Use it with
    ``pg.PlotWidget(axisItems={"bottom": DecadeAxis("bottom"), "left": DecadeAxis("left")})``.
    """

    def logTickStrings(self, values, scale, spacing):  # name of the pyqtgraph API
        texts = super().logTickStrings(values, scale, spacing)
        digits = [round(10.0 ** (float(v) % 1.0), 6) for v in values]
        return [s if d in (1.0, 2.0, 5.0, 10.0) else "" for s, d in zip(texts, digits, strict=True)]


class LocaleAxis(pg.AxisItem):
    """Axis whose tick labels use the decimal separator and minus sign of the default ``QLocale``
    (Q11): "18,4" after ``nfqt.i18n.set_language("de")``.

    Values are shown plainly, without pyqtgraph's automatic SI prefix (as :func:`plain_axes`), and
    without thousands separators. The labels come from the parent class and are only localised,
    so ``class LogAxis(LocaleAxis, DecadeAxis)`` gives a readable, localised log axis. The locale
    is read at every redraw.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.enableAutoSIPrefix(False)

    def tickStrings(self, values, scale, spacing):  # name of the pyqtgraph API
        texts = super().tickStrings(values, scale, spacing)
        locale = QLocale()
        decimal, minus = locale.decimalPoint(), locale.negativeSign()
        return [_localise(text, decimal, minus) for text in texts]


def _localise(text: str, decimal: str, minus: str) -> str:
    """Swap "." and a leading "-" of a pyqtgraph tick label for the locale's characters."""
    if text.startswith("-"):
        text = minus + text[1:]
    return text.replace(".", decimal)


class BoundedLines(QObject):
    """Vertical (or horizontal) movable lines kept in strictly increasing order.

    Each line can only move between its neighbours (minus ``gap``), so limits such as
    ``f_min < 1/λc < f_max`` never cross.

    Signals
    -------
    changed(object)
        The tuple of positions after a drag ended.
    """

    changed = Signal(object)

    def __init__(self, plot: pg.PlotItem, positions: Sequence[float], *, angle: float = 90,
                 bounds: tuple[float, float] = (float("-inf"), float("inf")), gap: float = 0.0,
                 labels: Sequence[str] | None = None, parent: QObject | None = None):
        super().__init__(parent)
        values = [float(p) for p in positions]
        if any(b <= a for a, b in zip(values, values[1:])):
            raise ValueError("positions must be strictly increasing")
        self.plot = plot
        self.bounds = (float(bounds[0]), float(bounds[1]))
        self.gap = float(gap)
        self.lines: list[pg.InfiniteLine] = []
        for i, value in enumerate(values):
            label = labels[i] if labels else None
            line = pg.InfiniteLine(pos=value, angle=angle, movable=True, label=label,
                                   labelOpts={"position": 0.9} if label else None)
            line.sigPositionChanged.connect(self._update_bounds)
            line.sigPositionChangeFinished.connect(self._emit)
            plot.addItem(line)
            self.lines.append(line)
        self._update_bounds()

    def positions(self) -> tuple[float, ...]:
        """Current positions, increasing."""
        return tuple(float(line.value()) for line in self.lines)

    def set_positions(self, positions: Sequence[float]) -> None:
        """Move all lines (must stay strictly increasing)."""
        values = [float(p) for p in positions]
        if len(values) != len(self.lines) or any(b <= a for a, b in zip(values, values[1:])):
            raise ValueError("need one strictly increasing position per line")
        for line, value in zip(self.lines, values):
            line.blockSignals(True)
            line.setBounds((None, None))
            line.setValue(value)
            line.blockSignals(False)
        self._update_bounds()

    def _update_bounds(self, *_args) -> None:
        values = [float(line.value()) for line in self.lines]
        for i, line in enumerate(self.lines):
            low = values[i - 1] + self.gap if i > 0 else self.bounds[0]
            high = values[i + 1] - self.gap if i + 1 < len(values) else self.bounds[1]
            line.setBounds((low if low != float("-inf") else None,
                            high if high != float("inf") else None))

    def _emit(self, *_args) -> None:
        self.changed.emit(self.positions())


# ----------------------------------------------------------------------------------------------
# redesign helpers (Q18)
# ----------------------------------------------------------------------------------------------
def _plot_item(plot) -> pg.PlotItem:
    return plot.getPlotItem() if hasattr(plot, "getPlotItem") else plot


def mini_plot(parent=None, *, tokens: Tokens = LIGHT, axes: bool = False) -> pg.PlotWidget:
    """A small plot for curves in panels and sheets (mockups 5, 8, 10).

    Transparent background (the panel shows through), no mouse zoom or pan, no context menu and
    no auto-range button. With ``axes`` the left and bottom axes are :class:`LocaleAxis` with
    ``tick`` lines and ``ink_muted`` labels; without, both are hidden.

    Parameters
    ----------
    parent : QWidget, optional
    tokens : Tokens
        Colours of the axes.
    axes : bool
        Show the left and bottom axes.

    Returns
    -------
    pyqtgraph.PlotWidget
    """
    axis_items = ({"left": LocaleAxis("left"), "bottom": LocaleAxis("bottom")} if axes
                  else None)
    plot = pg.PlotWidget(parent, background=None, axisItems=axis_items)
    item = plot.getPlotItem()
    item.setMenuEnabled(False)
    item.hideButtons()
    item.setMouseEnabled(x=False, y=False)
    item.vb.setDefaultPadding(0.02)
    plain_axes(item)
    if axes:
        for name in ("left", "bottom"):
            axis = item.getAxis(name)
            axis.setPen(pg.mkPen(tokens.tick))
            axis.setTextPen(pg.mkPen(tokens.ink_muted))
    else:
        item.hideAxis("left")
        item.hideAxis("bottom")
    return plot


class MarkerLine:
    """A fixed vertical line with a value tag at its top ("18,4"; mockups 5, 8, 9).

    Parameters
    ----------
    plot : pyqtgraph.PlotWidget or PlotItem
    value : float
        Position on the x axis.
    text : str, optional
        Tag text; None = ``value`` through :func:`nfqt.i18n.fmt` with ``decimals``.
    color : colour, optional
        Line and tag colour (default ``tokens.accent``).
    tokens : Tokens
    filled : bool
        A filled tag with white text (default) or plain text in ``color`` with a thin line (for
        a secondary mark such as "before 18.4").
    decimals : int
        Decimals of the automatic text.
    """

    def __init__(self, plot, value: float, text: str | None = None, color=None, *,
                 tokens: Tokens = LIGHT, filled: bool = True, decimals: int = 1):
        self.plot = _plot_item(plot)
        self.decimals = int(decimals)
        self._auto = text is None
        color = tokens.accent if color is None else color
        label_opts = {"position": 1.0, "anchors": [(0.5, 0.0), (0.5, 0.0)], "movable": False,
                      "color": tokens.white if filled else color,
                      "fill": pg.mkBrush(color) if filled else None}
        self.line = pg.InfiniteLine(pos=float(value), angle=90, movable=False,
                                    pen=pg.mkPen(color, width=2 if filled else 1),
                                    label="", labelOpts=label_opts)
        self.label = self.line.label
        self.plot.addItem(self.line, ignoreBounds=True)
        self.set_value(value, text)

    def value(self) -> float:
        """Position of the line."""
        return float(self.line.value())

    def text(self) -> str:
        """The tag text."""
        return self.label.toPlainText()

    def set_value(self, value: float, text: str | None = None) -> None:
        """Move the line; ``text`` None keeps a given text, or formats the value when the
        marker was made without one."""
        if text is not None:
            self._auto = False
            self._text = str(text)
        elif self._auto:
            self._text = fmt(float(value), self.decimals)
        self.label.setFormat(self._text.replace("{", "{{").replace("}", "}}"))
        self.line.setValue(float(value))
        self.label.valueChanged()

    def remove(self) -> None:
        """Take the line off the plot."""
        self.plot.removeItem(self.line)


class CursorPair(QObject):
    """Two red cursors that cannot cross, with a dimension line and a centred label (mockup 1).

    Built on :class:`BoundedLines`; each cursor has a triangle head at the top. A horizontal
    line joins the cursors at ``label_height`` of the visible y range and breaks around the
    label, e.g. "Distance 28.2 µm, plateau 4.05 µm" from ``label_fmt``.

    Parameters
    ----------
    plot : pyqtgraph.PlotWidget or PlotItem
    positions : (float, float)
        Increasing x positions.
    label_fmt : callable, optional
        ``label_fmt((a, b)) -> str``; default: the distance ``b - a`` with one decimal
        (:func:`nfqt.i18n.fmt`). Call :meth:`refresh` when its result changes for other reasons.
    color : colour, optional
        Default ``tokens.accent``.
    tokens : Tokens
    bounds : (float, float)
        Range the cursors stay in.
    gap : float
        Smallest distance between the cursors.
    label_height : float
        Height of the dimension line as a fraction of the visible y range (0 = bottom).
    parent : QObject, optional
        Qt parent. Without one keep a reference to the pair: once it is freed the cursors stay
        on the plot but no longer keep their order or update the label.

    Signals
    -------
    moved(object)
        ``(a, b)`` live while a cursor moves.
    changed(object)
        ``(a, b)`` after a drag ended.
    """

    moved = Signal(object)
    changed = Signal(object)

    LABEL_GAP_PX = 6
    HEAD_PX = 12

    def __init__(self, plot, positions: Sequence[float], *,
                 label_fmt: Callable[[tuple[float, float]], str] | None = None, color=None,
                 tokens: Tokens = LIGHT,
                 bounds: tuple[float, float] = (float("-inf"), float("inf")), gap: float = 0.0,
                 label_height: float = 0.2, parent: QObject | None = None):
        super().__init__(parent)
        values = [float(p) for p in positions]
        if len(values) != 2:
            raise ValueError(f"a cursor pair needs two positions, got {len(values)}")
        self.plot = _plot_item(plot)
        self.label_fmt = label_fmt
        self.label_height = float(label_height)
        color = tokens.accent if color is None else color
        self.bounded = BoundedLines(self.plot, values, bounds=bounds, gap=gap, parent=self)
        self.lines = self.bounded.lines
        for line in self.lines:
            line.setPen(pg.mkPen(color, width=1.5))
            line.setHoverPen(pg.mkPen(color, width=2.5))
            line.addMarker("v", position=1.0, size=self.HEAD_PX)
            line.sigPositionChanged.connect(self._on_moved)
        self.bounded.changed.connect(self._on_changed)
        pen = pg.mkPen(color, width=1.2)
        self.dimension_items = (pg.PlotDataItem([], [], pen=pen), pg.PlotDataItem([], [], pen=pen))
        self.label_item = pg.TextItem("", color=tokens.ink, anchor=(0.5, 0.5))
        for item in (*self.dimension_items, self.label_item):
            self.plot.addItem(item, ignoreBounds=True)
        self.plot.vb.sigRangeChanged.connect(self.refresh)
        self.plot.vb.sigTransformChanged.connect(self.refresh)  # also after a resize
        self.refresh()

    def positions(self) -> tuple[float, float]:
        """The two cursor positions, increasing."""
        a, b = self.bounded.positions()
        return a, b

    def set_positions(self, positions: Sequence[float]) -> None:
        """Move both cursors (strictly increasing) without signals."""
        self.bounded.set_positions(positions)
        self.refresh()

    def set_label_fmt(self, label_fmt: Callable[[tuple[float, float]], str] | None) -> None:
        """Change the label function (None: the distance)."""
        self.label_fmt = label_fmt
        self.refresh()

    def label_text(self) -> str:
        """The label for the current positions."""
        positions = self.positions()
        if self.label_fmt is None:
            return fmt(positions[1] - positions[0], 1)
        return str(self.label_fmt(positions))

    def refresh(self, *_args) -> None:
        """Redraw label and dimension line (after zoom, a move, or new label data)."""
        a, b = self.positions()
        self.label_item.setText(self.label_text())
        (_, _), (y0, y1) = self.plot.vb.viewRange()
        y = y0 + self.label_height * (y1 - y0)
        middle = 0.5 * (a + b)
        self.label_item.setPos(middle, y)
        try:
            pixel_x = float(self.plot.vb.viewPixelSize()[0])
        except Exception:  # noqa: BLE001 - no geometry yet: draw the line unbroken
            pixel_x = 0.0
        half = (0.5 * self.label_item.boundingRect().width() + self.LABEL_GAP_PX) * pixel_x
        first, second = self.dimension_items
        if pixel_x > 0 and b - a > 2 * half:
            first.setData([a, middle - half], [y, y])
            second.setData([middle + half, b], [y, y])
        else:
            first.setData([a, b], [y, y])
            second.setData([], [])

    def _on_moved(self, *_args) -> None:
        self.refresh()
        self.moved.emit(self.positions())

    def _on_changed(self, positions) -> None:
        self.refresh()
        self.changed.emit(tuple(positions))


class CurveSet:
    """Curves of one plot kept by name (focus curves per object, mockups 8, 10).

    Parameters
    ----------
    plot : pyqtgraph.PlotWidget or PlotItem
    tokens : Tokens
        ``series_1`` is the colour of a curve given without one.
    width : float
        Pen width in pixels.
    """

    def __init__(self, plot, *, tokens: Tokens = LIGHT, width: float = 1.5):
        self.plot = _plot_item(plot)
        self.tokens = tokens
        self.width = float(width)
        self._items: dict[str, pg.PlotDataItem] = {}

    def set_curves(self, curves: Mapping[str, tuple]) -> None:
        """Show exactly ``{name: (x, y, color)}``: update curves of known names, add new ones,
        remove the others. ``color`` None = ``tokens.series_1``."""
        checked = {}
        for name, (x, y, color) in curves.items():
            x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
            if x.ndim != 1 or x.shape != y.shape:
                raise ValueError(f"curve {name!r}: x and y must be 1-D of one length, got "
                                 f"{x.shape} and {y.shape}")
            checked[str(name)] = (x, y, self.tokens.series_1 if color is None else color)
        for name in [n for n in self._items if n not in checked]:
            self.plot.removeItem(self._items.pop(name))
        for name, (x, y, color) in checked.items():
            pen = pg.mkPen(color, width=self.width)
            item = self._items.get(name)
            if item is None:
                item = pg.PlotDataItem(x, y, pen=pen, name=name)
                self.plot.addItem(item)
                self._items[name] = item
            else:
                item.setData(x, y, pen=pen)

    def curves(self) -> dict[str, pg.PlotDataItem]:
        """``{name: item}`` of the shown curves."""
        return dict(self._items)

    def clear(self) -> None:
        """Remove every curve."""
        self.set_curves({})
