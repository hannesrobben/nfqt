"""Small plot helpers: movable limit lines that cannot cross (e.g. PSD band limits), plain axes, a
logarithmic axis that labels only 1, 2 and 5 of every decade, and an axis with the decimal
separator of the default locale.

Adapted from ConfocalStudio ``spectrum_window.py`` (colleague, used with permission).
"""

from __future__ import annotations

from collections.abc import Sequence

import pyqtgraph as pg
from PySide6.QtCore import QLocale, QObject, Signal

__all__ = ["BoundedLines", "DecadeAxis", "LocaleAxis", "plain_axes"]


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
