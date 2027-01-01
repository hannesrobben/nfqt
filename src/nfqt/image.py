"""Image view with physical axes, LUT, linked views, line profiles and overlays (pyqtgraph).

:class:`ImageView` shows a 2-D array in a ``PlotItem`` with axes in µm (from the pixel size), a
histogram / LUT with a colour bar label (unit), a cursor read-out, optional linking of zoom and pan
with other views, overlays (markers, rectangles, masks) and line profiles; optionally a hover
tool tip from a callback and a rectangle-selection mode for map editors (Q2, IQprep
``PositionView`` interactions).

The redesign of 2026-12-27 (Q14) adds, each off by default or equal to the earlier behaviour:
hidden axes (``show_axes=False``), a slim colour bar with the unit and three labels instead of the
histogram (``colorbar="slim"``, :class:`SlimColorBar`) or none, a scale bar rounded to 1-2-5
(:class:`ScaleBar`, :func:`scale_bar_length`), a ``pg.ColorMap`` as colour map, overlay kinds
``circle``, ``ellipse`` and ``text`` with dashed or filled outlines and labels drawn as tags
(:data:`TAG_STYLES`), several named line profiles with a live, throttled signal, edge marks and
band edges, tools (``set_tool``), linked levels and profiles (``link`` / ``unlink``), a read-out in
the separators of the default ``QLocale`` and pens from :mod:`nfqt.tokens` when ``tokens`` is
given (without it the earlier colours stay).

Array convention (all four repositories): axis 0 = y, axis 1 = x; the image is drawn as stored —
row 0 at the bottom, y up, x to the right (a plain plot of the numbers, no display convention).

:class:`LineProfile` is a ``LineSegmentROI`` with a band width; :func:`line_profile` is the pure
computation behind it (mean across the band, samples with fewer than ``min_valid`` valid points
across the band are NaN — the ≥ 50 % rule of ConfocalStudio).

Adapted from Albameasure ``preview_label.py`` and ConfocalStudio ``views.py`` /
``profile_line.py`` (colleague, used with permission).
"""

from __future__ import annotations

import math
import time
import weakref
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np
import pyqtgraph as pg
import shiboken6
from PySide6.QtCore import QLocale, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QFont, QFontMetricsF, QLinearGradient, QPainter, QPainterPath,
                           QPolygonF)
from PySide6.QtWidgets import (QGraphicsLineItem, QGraphicsPathItem, QGraphicsRectItem, QLabel,
                               QToolTip, QVBoxLayout, QWidget)

from .i18n import fmt
from .tokens import LIGHT, Tokens, relative_luminance

__all__ = ["line_profile", "symmetric_levels", "complex_to_rgb", "scale_bar_length",
           "OverlayItem", "ImageView", "LineProfile", "SlimColorBar", "ScaleBar", "TAG_STYLES",
           "COLORBAR_MODES", "TOOLS", "make_tag"]

# Colour-bar modes of ImageView ("histogram" is the earlier histogram / LUT item).
COLORBAR_MODES = ("histogram", "slim", "none")
# Tools of ImageView.set_tool.
TOOLS = ("pan", "line", "rect", "split")
# Tag styles of overlay labels: (token of the background, token of the text).
TAG_STYLES = {"light": ("overlay_light", "ink"), "accent": ("accent", "white"),
              "dark": ("tag_dark", "overlay_light")}
_LINE_STYLES = {"solid": Qt.SolidLine, "dashed": Qt.DashLine}


# ----------------------------------------------------------------------------------------------
# pure helpers
# ----------------------------------------------------------------------------------------------
def symmetric_levels(data: np.ndarray, quantile: float = 0.995) -> tuple[float, float]:
    """``(-a, a)`` with ``a`` the ``quantile`` of ``|data|`` (finite values; default 99.5 %)."""
    values = np.abs(np.asarray(data, dtype=float))
    values = values[np.isfinite(values)]
    a = float(np.quantile(values, quantile)) if values.size else 1.0
    return (-a, a) if a > 0 else (-1.0, 1.0)


def complex_to_rgb(field: np.ndarray, amplitude_quantile: float = 0.995) -> np.ndarray:
    """RGB image of a complex field: hue = phase, brightness = amplitude (uint8, shape (..., 3))."""
    field = np.asarray(field)
    amplitude = np.abs(field)
    finite = amplitude[np.isfinite(amplitude)]
    scale = float(np.quantile(finite, amplitude_quantile)) if finite.size else 1.0
    value = np.clip(amplitude / (scale if scale > 0 else 1.0), 0.0, 1.0)
    hue = (np.angle(field) + np.pi) / (2 * np.pi)  # 0..1
    hue = np.where(np.isfinite(hue), hue, 0.0)
    value = np.where(np.isfinite(value), value, 0.0)
    h6 = hue * 6.0
    c = value
    x = c * (1 - np.abs(np.mod(h6, 2) - 1))
    zeros = np.zeros_like(c)
    sector = np.floor(h6).astype(int) % 6
    r = np.choose(sector, [c, x, zeros, zeros, x, c])
    g = np.choose(sector, [x, c, c, x, zeros, zeros])
    b = np.choose(sector, [zeros, zeros, x, c, c, x])
    rgb = np.stack([r, g, b], axis=-1)
    rgb[~np.isfinite(field)] = 0.0
    return np.round(rgb * 255).astype(np.uint8)


def line_profile(data: np.ndarray, start_yx: Sequence[float], end_yx: Sequence[float], *,
                 width_px: float = 1.0, step_px: float = 1.0, min_valid: float = 0.5
                 ) -> tuple[np.ndarray, np.ndarray]:
    """Profile of ``data`` along a line, averaged across a band.

    Parameters
    ----------
    data : ndarray (ny, nx)
        Real image; NaN marks invalid pixels.
    start_yx, end_yx : (y, x) in pixels
        Line end points (pixel centres are integer coordinates).
    width_px : float
        Band width across the line (1 = the line only).
    step_px : float
        Sample spacing along the line.
    min_valid : float
        Minimum fraction of valid samples across the band; below it the profile value is NaN.

    Returns
    -------
    distance_px, values : ndarray
        Distance from ``start`` along the line, and the band means (bilinear sampling).
    """
    data = np.asarray(data, dtype=float)
    p0 = np.asarray(start_yx, dtype=float)
    p1 = np.asarray(end_yx, dtype=float)
    length = float(np.hypot(*(p1 - p0)))
    n = max(int(np.floor(length / step_px)) + 1, 2)
    t = np.linspace(0.0, 1.0, n)
    along = p0[None, :] + t[:, None] * (p1 - p0)[None, :]
    direction = (p1 - p0) / length if length > 0 else np.array([0.0, 1.0])
    normal = np.array([direction[1], -direction[0]])
    m = max(int(round(width_px)), 1)
    offsets = (np.arange(m) - (m - 1) / 2.0)
    pts = along[:, None, :] + offsets[None, :, None] * normal[None, None, :]
    samples = _bilinear(data, pts[..., 0], pts[..., 1])
    valid = np.isfinite(samples)
    count = valid.sum(axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        mean = np.where(valid, samples, 0.0).sum(axis=1) / count
    mean[count < min_valid * m] = np.nan
    return t * length, mean


def _bilinear(data: np.ndarray, y: np.ndarray, x: np.ndarray) -> np.ndarray:
    ny, nx = data.shape
    out = np.full(y.shape, np.nan)
    inside = (y >= 0) & (y <= ny - 1) & (x >= 0) & (x <= nx - 1)
    yi, xi = y[inside], x[inside]
    y0 = np.clip(np.floor(yi).astype(int), 0, max(ny - 2, 0))
    x0 = np.clip(np.floor(xi).astype(int), 0, max(nx - 2, 0))
    y1 = np.minimum(y0 + 1, ny - 1)
    x1 = np.minimum(x0 + 1, nx - 1)
    wy, wx = yi - y0, xi - x0
    total = np.zeros(yi.shape)
    for yy, xx, w in ((y0, x0, (1 - wy) * (1 - wx)), (y0, x1, (1 - wy) * wx),
                      (y1, x0, wy * (1 - wx)), (y1, x1, wy * wx)):
        value = data[yy, xx]
        total += np.where(w > 0, value * np.where(w > 0, w, 0.0), 0.0)  # a zero weight ignores NaN
    out[inside] = total
    return out
def scale_bar_length(limit: float) -> float:
    """The longest of 1, 2 or 5 × 10^k that does not exceed ``limit`` (the length of a scale bar).

    Parameters
    ----------
    limit : float
        Longest length allowed, in axis units; finite and > 0.

    Returns
    -------
    float
        E.g. 13 → 10, 27 → 20, 99 → 50, 0.7 → 0.5.
    """
    limit = float(limit)
    if not (math.isfinite(limit) and limit > 0):
        raise ValueError(f"the scale-bar limit must be finite and > 0, got {limit!r}")
    exponent = math.floor(math.log10(limit))
    for step in (5.0, 2.0, 1.0):
        length = step * 10.0 ** exponent
        if length <= limit * (1 + 1e-12):
            return float(f"{length:.12g}")
    return float(f"{10.0 ** exponent:.12g}")  # pragma: no cover - 1 × 10^k ≤ limit always


def _decimals_for(step: float) -> int:
    """Decimals that show ``step`` (> 0) without rounding it away: 20 → 0, 0.2 → 1, 0.05 → 2.
    """
    return max(0, -math.floor(math.log10(step) + 1e-9))


# ----------------------------------------------------------------------------------------------
# widgets
# ----------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class OverlayItem:
    """A simple overlay in physical units.

    Kinds and their ``data``: ``"rect"`` (x, y, w, h), ``"point"`` (x, y), ``"polyline"`` (xs, ys),
    ``"mask"`` (boolean array on the image grid), ``"circle"`` (cx, cy, r), ``"ellipse"``
    (cx, cy, a, b, angle_deg — semi-axis ``a`` turned by ``angle_deg`` counter-clockwise from the
    x axis, ``b`` across it) and ``"text"`` (x, y; the text is ``label``, centred there).

    Attributes
    ----------
    color : str or tuple
        Pen colour (pyqtgraph colour).
    label : str
        Drawn as a small tag next to the item (circle and ellipse: on the outline at 45°, rect:
        top-left corner, point: to the right, polyline: last vertex, mask: centroid); empty =
        no tag. Required for ``"text"``. A tag is drawn for circle, ellipse and text whenever
        ``label`` is set; for rect, point, polyline and mask only when ``tag_style`` is given
        too (these kinds drew no tag before the tags existed, so earlier callers stay as
        they were).
    style : str
        ``"solid"`` or ``"dashed"`` outline.
    width : float
        Pen width in screen pixels.
    fill : colour, optional
        Fill of rect, circle and ellipse (e.g. ``(255, 0, 0, 40)``); None = no fill.
    tag_style : str, optional
        Look of the label tag, a key of :data:`TAG_STYLES`. None (default): circle, ellipse
        and text use ``"light"``; rect, point, polyline and mask draw no tag.
    """

    kind: str
    data: Any
    color: str = "y"
    label: str = ""
    style: str = "solid"
    width: float = 1.5
    fill: Any = None
    tag_style: str | None = None


def make_tag(text: str, style: str = "light", *, tokens: Tokens = LIGHT,
             anchor: tuple[float, float] = (0.0, 1.0)) -> pg.TextItem:
    """A text tag (filled box, constant size on screen) in one of :data:`TAG_STYLES`."""
    if style not in TAG_STYLES:
        raise ValueError(f"unknown tag style {style!r}; use one of {sorted(TAG_STYLES)}")
    background, foreground = (getattr(tokens, name) for name in TAG_STYLES[style])
    return pg.TextItem(text, color=foreground, fill=pg.mkBrush(background), anchor=anchor)


def _text_color_on(background, tokens: Tokens) -> str:
    """``overlay_light`` on a dark background, ``ink`` on a light one."""
    color = pg.mkColor(background)
    luminance = relative_luminance(f"#{color.red():02x}{color.green():02x}{color.blue():02x}")
    return tokens.overlay_light if luminance < 0.18 else tokens.ink


class LineProfile(pg.LineSegmentROI):
    """Line ROI with a band width (in physical units of the view) and a name (Q14)."""

    def __init__(self, positions, width: float = 0.0, *, name: str = "1", **kwargs):
        super().__init__(positions, **kwargs)
        self.width = float(width)
        self.name = str(name)
        self.marks: tuple[float, ...] = ()
        self.show_band = False
        self.color_spec: Any = None  # colour asked for (None: the view's default)


class _SelectViewBox(pg.ViewBox):
    """ViewBox whose left drag draws a selection rectangle while ``selecting`` is on, or a line
    while ``drawing_line`` is on (Q14).

    A drawn line is reported by the signal ``line_drawn`` rather than a stored callback: a bound
    method of the owning view kept here would put the view into a reference cycle, and the cycle
    collector then frees a live widget in any order (heap corruption).
    """

    line_drawn = Signal(object)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.selecting = False
        self.drawing_line = False
        self.on_selected = None
        self.band = QGraphicsRectItem()
        self.band.setPen(pg.mkPen("y", width=1, style=Qt.DashLine))
        self.band.setBrush(pg.mkBrush(255, 255, 0, 40))
        self.band.setZValue(1e9)
        self.band.hide()
        self.addItem(self.band, ignoreBounds=True)
        self.line_preview = QGraphicsLineItem()
        self.line_preview.setPen(pg.mkPen("c", width=1.5))
        self.line_preview.setZValue(1e9)
        self.line_preview.hide()
        self.addItem(self.line_preview, ignoreBounds=True)

    def mouseDragEvent(self, ev, axis=None):  # noqa: N802 - Qt naming
        if ev.button() != Qt.LeftButton or not (self.selecting or self.drawing_line):
            super().mouseDragEvent(ev, axis)
            return
        ev.accept()
        start = self.mapSceneToView(ev.buttonDownScenePos())
        end = self.mapSceneToView(ev.scenePos())
        if not self.selecting:
            self.line_preview.setLine(start.x(), start.y(), end.x(), end.y())
            self.line_preview.show()
            if ev.isFinish():
                self.line_preview.hide()
                if (start.x(), start.y()) != (end.x(), end.y()):
                    self.line_drawn.emit(((start.x(), start.y()), (end.x(), end.y())))
            return
        x0, x1 = sorted((start.x(), end.x()))
        y0, y1 = sorted((start.y(), end.y()))
        self.band.setRect(x0, y0, x1 - x0, y1 - y0)
        self.band.show()
        if ev.isFinish():
            self.band.hide()
            if self.on_selected is not None and x1 > x0 and y1 > y0:
                self.on_selected((x0, y0, x1 - x0, y1 - y0))


class SlimColorBar(pg.GraphicsWidget):
    """Slim colour bar with the unit and three value labels (low, middle, high; mockups 1, 8).

    Vertical: the unit above the bar, labels to the right, high at the top. Horizontal: labels
    below the bar, low at the left, the unit after the high label. Numbers use the separators of
    the default ``QLocale`` with decimals from the span (span / 10 shown without rounding away).

    Parameters
    ----------
    orientation : str
        ``"vertical"`` or ``"horizontal"``.
    text_color : colour, optional
        Colour of the labels (default: pyqtgraph's foreground).
    """

    BAR_PX = 10
    WIDTH_PX = 64  # vertical
    HEIGHT_PX = 36  # horizontal

    def __init__(self, orientation: str = "vertical", *, text_color=None, parent=None):
        super().__init__(parent)
        if orientation not in ("vertical", "horizontal"):
            raise ValueError(f"orientation must be 'vertical' or 'horizontal', got {orientation!r}")
        self.orientation = orientation
        self.colormap = pg.ColorMap([0.0, 1.0], [(0, 0, 0), (255, 255, 255)])
        self.levels: tuple[float, float] | None = None
        self.unit = ""
        self.text_color = pg.mkColor(pg.getConfigOption("foreground") if text_color is None
                                     else text_color)
        if orientation == "vertical":
            self.setMinimumWidth(self.WIDTH_PX)
            self.setMaximumWidth(self.WIDTH_PX)
        else:
            self.setMinimumHeight(self.HEIGHT_PX)
            self.setMaximumHeight(self.HEIGHT_PX)

    def set_colormap(self, colormap: pg.ColorMap) -> None:
        """Colours of the bar."""
        self.colormap = colormap
        self.update()

    def set_levels(self, levels: tuple[float, float] | None) -> None:
        """Values at the low and high end (None: no labels)."""
        self.levels = None if levels is None else (float(levels[0]), float(levels[1]))
        self.update()

    def set_unit(self, unit: str) -> None:
        """Unit shown with the labels."""
        self.unit = str(unit)
        self.update()

    def label_texts(self) -> list[str]:
        """The three value labels in drawing order (vertical: high first; horizontal: low first)."""
        if self.levels is None:
            return []
        low, high = self.levels
        span = abs(high - low)
        decimals = _decimals_for(span / 10.0) if span > 0 else 0
        texts = [fmt(v, decimals) for v in (low, 0.5 * (low + high), high)]
        return texts[::-1] if self.orientation == "vertical" else texts

    def _gradient(self, start: QPointF, stop: QPointF) -> QLinearGradient:
        gradient = QLinearGradient(start, stop)
        positions, colors = self.colormap.getStops(mode=pg.ColorMap.BYTE)
        for position, color in zip(positions, colors):
            gradient.setColorAt(float(position), QColor(*(int(c) for c in color)))
        return gradient

    def paint(self, painter: QPainter, *_args) -> None:  # noqa: D401 - Qt API
        """Draw the bar and its labels."""
        rect = self.boundingRect()
        metrics = QFontMetricsF(painter.font())
        height = metrics.height()
        painter.setRenderHint(QPainter.Antialiasing, False)
        painter.setPen(self.text_color)
        texts = self.label_texts()
        if self.orientation == "vertical":
            top = rect.top() + height + 4
            bar_height = max(rect.bottom() - height / 2 - top, 1.0)
            bar = QRectF(rect.left() + 2, top, self.BAR_PX, bar_height)
            painter.fillRect(bar, self._gradient(bar.bottomLeft(), bar.topLeft()))
            if self.unit:
                painter.drawText(QPointF(rect.left() + 2, rect.top() + metrics.ascent()), self.unit)
            for fraction, text in zip((0.0, 0.5, 1.0), texts):
                y = bar.top() + fraction * bar.height()
                baseline = y + (metrics.ascent() - metrics.descent()) / 2
                painter.drawText(QPointF(bar.right() + 6, baseline), text)
            return
        bar = QRectF(rect.left() + 2, rect.top() + 2, max(rect.width() - 4, 1), self.BAR_PX)
        painter.fillRect(bar, self._gradient(bar.topLeft(), bar.topRight()))
        if not texts:
            return
        baseline = bar.bottom() + 4 + metrics.ascent()
        texts = texts[:2] + [texts[2] + (f" {self.unit}" if self.unit else "")]
        painter.drawText(QPointF(bar.left(), baseline), texts[0])
        painter.drawText(QPointF(bar.center().x() - metrics.horizontalAdvance(texts[1]) / 2,
                                 baseline), texts[1])
        painter.drawText(QPointF(bar.right() - metrics.horizontalAdvance(texts[2]), baseline),
                         texts[2])


class ScaleBar(pg.GraphicsObject):
    """Scale bar at the bottom left of a view box: a 1-2-5 length on a dark tag (mockups 1, 8).

    The length is the longest 1, 2 or 5 × 10^k not above :attr:`FRACTION` of the visible width
    (:func:`scale_bar_length`); the label ("10 µm") uses the default ``QLocale``. It follows zoom
    and resizing.

    Attributes
    ----------
    length : float or None
        Shown length in axis units (None before the first layout).
    text : str
        The label.
    """

    FRACTION = 0.2
    MARGIN_PX = 12
    PAD_PX = 8
    TICK_PX = 5

    def __init__(self, view_box: pg.ViewBox, unit: str = "µm", *, tokens: Tokens = LIGHT):
        super().__init__()
        self.setParentItem(view_box)
        self.view_box = view_box
        self.unit = unit
        self.tokens = tokens
        self.length: float | None = None
        self.text = ""
        self._bar_px = 0.0
        self._size = (0.0, 0.0)
        self._font = QFont()
        self.setZValue(1e8)
        self.hide()
        view_box.sigRangeChanged.connect(self.update_scale)
        view_box.sigResized.connect(self.update_scale)

    def boundingRect(self) -> QRectF:  # noqa: N802 - Qt API
        return QRectF(0.0, 0.0, *self._size)

    def update_scale(self, *_args) -> None:
        """Recompute length, label and place from the visible range."""
        (x0, x1), _ = self.view_box.viewRange()
        width_px = float(self.view_box.width())
        if not (width_px > 0 and x1 > x0):
            return
        length = scale_bar_length(self.FRACTION * (x1 - x0))
        self.text = fmt(length, _decimals_for(length), self.unit)
        self._bar_px = length * width_px / (x1 - x0)
        metrics = QFontMetricsF(self._font)
        width = 3 * self.PAD_PX + self._bar_px + metrics.horizontalAdvance(self.text)
        height = 2 * self.PAD_PX + metrics.height()
        self.prepareGeometryChange()
        self._size = (width, height)
        self.setPos(self.MARGIN_PX, float(self.view_box.height()) - self.MARGIN_PX - height)
        self.length = length
        self.update()

    def paint(self, painter: QPainter, *_args) -> None:  # noqa: D401 - Qt API
        """Draw the tag, the bar with end ticks and the label."""
        width, height = self._size
        painter.setFont(self._font)
        painter.fillRect(QRectF(0, 0, width, height), pg.mkColor(self.tokens.tag_dark))
        pen = pg.mkPen(self.tokens.overlay_light, width=1.5)
        painter.setPen(pen)
        y = height / 2 + self.TICK_PX / 2
        x0, x1 = self.PAD_PX, self.PAD_PX + self._bar_px
        painter.drawLine(QPointF(x0, y), QPointF(x1, y))
        painter.drawLine(QPointF(x0, y), QPointF(x0, y - self.TICK_PX))
        painter.drawLine(QPointF(x1, y), QPointF(x1, y - self.TICK_PX))
        metrics = QFontMetricsF(self._font)
        baseline = height / 2 + (metrics.ascent() - metrics.descent()) / 2
        painter.drawText(QPointF(x1 + self.PAD_PX, baseline), self.text)


class ImageView(QWidget):
    """pyqtgraph image in a plot with physical axes, LUT, cursor read-out and overlays.

    Parameters
    ----------
    parent : QWidget, optional
    title : str
        Plot title.
    unit : str
        Unit of the axes.
    placeholder : str, optional
        Text shown while there is no image (default: "No image", translated).
    show_axes : bool
        Show the x and y axes (Q14; off for the central image of the redesign).
    colorbar : str
        ``"histogram"`` (histogram / LUT item, the default), ``"slim"`` (:class:`SlimColorBar`)
        or ``"none"``.
    colorbar_orientation : str
        ``"vertical"`` (right of the image) or ``"horizontal"`` (below it).
    scale_bar : bool
        Show a :class:`ScaleBar` at the bottom left.
    readout : bool
        Show the cursor read-out line below the image.
    background : colour, optional
        Background of the plot area (e.g. ``tokens.image_bg``); None = pyqtgraph's default.
    tokens : Tokens, optional
        Colours of the profile, selection band, placeholder and tags; None keeps the earlier
        colours (cyan profile, yellow band, grey placeholder; tags use :data:`nfqt.tokens.LIGHT`).

    Signals
    -------
    roi_changed(object)
        The ROI that changed (after the drag ended).
    profile_changed(object)
        ``(distance, values)`` of the default line profile (name "1") after it changed.
    rect_selected(object)
        ``(x, y, width, height)`` in axis units of a rectangle drawn in selection mode (Q2).
    profile_moved(str, object)
        ``name, (distance, values)`` of any profile: live while it is dragged (at most every
        :attr:`PROFILE_LIVE_INTERVAL_S`, the newest position always arrives), when it is added,
        when the drag ends and for a new image.
    tool_changed(str)
        The new tool of :meth:`set_tool`.
    levels_changed(object)
        ``(low, high)`` of the colour scale after it changed.
    line_drawn(object)
        ``((x0, y0), (x1, y1))`` of a line drawn with the line tool.
    """

    roi_changed = Signal(object)
    profile_changed = Signal(object)
    rect_selected = Signal(object)
    profile_moved = Signal(str, object)
    tool_changed = Signal(str)
    levels_changed = Signal(object)
    line_drawn = Signal(object)

    # Largest width of the histogram next to the image in px (the colour bar stays fully visible).
    HISTOGRAM_WIDTH_PX = 36
    # Name of the default profile (``profile``, ``profile_changed``).
    DEFAULT_PROFILE = "1"
    # Shortest interval between two live ``profile_moved`` signals of one profile (about 30 Hz).
    PROFILE_LIVE_INTERVAL_S = 1.0 / 30.0
    # Half length of an edge mark across a profile, as a fraction of the profile length.
    MARK_FRACTION = 0.04

    def __init__(self, parent: QWidget | None = None, *, title: str = "", unit: str = "µm",
                 placeholder: str | None = None, show_axes: bool = True,
                 colorbar: str = "histogram", colorbar_orientation: str = "vertical",
                 scale_bar: bool = False, readout: bool = True, background=None,
                 tokens: Tokens | None = None):
        super().__init__(parent)
        if colorbar not in COLORBAR_MODES:
            raise ValueError(f"colorbar must be one of {COLORBAR_MODES}, got {colorbar!r}")
        if colorbar_orientation not in ("vertical", "horizontal"):
            raise ValueError("colorbar_orientation must be 'vertical' or 'horizontal', got "
                             f"{colorbar_orientation!r}")
        self.axis_unit = unit
        self.value_unit = ""
        self.show_axes = bool(show_axes)
        self.colorbar_mode = colorbar
        self.tokens = tokens
        self._tag_tokens = tokens if tokens is not None else LIGHT
        self._data: np.ndarray | None = None
        self._pixel = (1.0, 1.0)  # (y, x) size of one pixel in axis units
        self._origin = (0.0, 0.0)  # (y, x) of the centre of pixel [0, 0]
        self._overlays: list[Any] = []
        self._profiles: dict[str, LineProfile] = {}
        self._profile_parts: dict[str, dict[str, Any]] = {}
        # linked views, held weakly: two views holding each other would form a reference cycle
        self._profile_links: list[weakref.ref[ImageView]] = []
        self._level_links: list[weakref.ref[ImageView]] = []
        self._receiving = False  # set while a linked view moves a profile or the levels here
        self._last_levels: tuple[float, float] | None = None
        self._live_last: dict[str, float] = {}
        self._live_pending: set[str] = set()
        self._tool = "pan"
        self.line_tool_profile = self.DEFAULT_PROFILE  # the profile the line tool draws
        self._colormap = pg.ColorMap([0.0, 1.0], [(0, 0, 0), (255, 255, 255)])
        self.hover = None  # callable(x, y, value) -> str | None (Q2)
        self._live_timer = QTimer(self)
        self._live_timer.setSingleShot(True)
        self._live_timer.timeout.connect(self._flush_live)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.graphics = pg.GraphicsLayoutWidget(self)
        if background is not None:
            self.graphics.setBackground(background)
        layout.addWidget(self.graphics, 1)
        self.readout = QLabel(self)
        layout.addWidget(self.readout)
        self.readout.setVisible(bool(readout))

        self.plot = self.graphics.addPlot(row=0, col=0, title=title, viewBox=_SelectViewBox())
        self.plot.vb.on_selected = self.rect_selected.emit
        self.plot.vb.line_drawn.connect(self._on_line_drawn)
        self.plot.setAspectLocked(True)
        self.plot.setLabel("bottom", "x", units=None)
        self.plot.setLabel("left", "y", units=None)
        self.image_item = pg.ImageItem(axisOrder="row-major")
        self.plot.addItem(self.image_item)
        horizontal = colorbar_orientation == "horizontal"
        position = {"row": 1, "col": 0} if horizontal else {"row": 0, "col": 1}
        self.histogram: pg.HistogramLUTItem | None = None
        self.colorbar: SlimColorBar | None = None
        if colorbar == "histogram":
            self.histogram = pg.HistogramLUTItem(image=self.image_item,
                                                 orientation=colorbar_orientation)
            self.graphics.addItem(self.histogram, **position)
            self.histogram.sigLevelsChanged.connect(self._levels_updated)
        else:
            self.image_item.setColorMap(self._colormap)
            if colorbar == "slim":
                text_color = (None if background is None
                              else _text_color_on(background, self._tag_tokens))
                self.colorbar = SlimColorBar(colorbar_orientation, text_color=text_color)
                self.graphics.addItem(self.colorbar, **position)
        # readability (Q7): plain axis values, a slim histogram, a colour bar without stop markers
        from .plots import plain_axes

        plain_axes(self.plot)
        if self.histogram is not None:
            self.histogram.axis.enableAutoSIPrefix(False)
            if horizontal:
                self.histogram.vb.setMaximumHeight(self.HISTOGRAM_WIDTH_PX)
            else:
                self.histogram.vb.setMaximumWidth(self.HISTOGRAM_WIDTH_PX)
            self.histogram.gradient.showTicks(False)
        if background is not None:
            placeholder_color = _text_color_on(background, self._tag_tokens)
        elif tokens is not None:
            placeholder_color = tokens.ink_muted
        else:
            placeholder_color = (170, 170, 170)
        text = placeholder if placeholder is not None else self.tr("No image")
        self.placeholder_item = pg.TextItem(text, color=placeholder_color, anchor=(0.5, 0.5))
        self.plot.addItem(self.placeholder_item, ignoreBounds=True)
        if tokens is not None:
            self.plot.vb.band.setPen(pg.mkPen(tokens.overlay_second, width=1, style=Qt.DashLine))
            band_fill = pg.mkColor(tokens.overlay_second)
            band_fill.setAlpha(40)
            self.plot.vb.band.setBrush(pg.mkBrush(band_fill))
            self.plot.vb.line_preview.setPen(pg.mkPen(tokens.overlay_accent, width=1.5))
        self.scale_bar_item: ScaleBar | None = (
            ScaleBar(self.plot.vb, unit, tokens=self._tag_tokens) if scale_bar else None)
        self.plot.scene().sigMouseMoved.connect(self._on_mouse_moved)
        self._update_axis_labels("")
        self._show_empty(True)

    # -- data -----------------------------------------------------------------------------
    @property
    def data(self) -> np.ndarray | None:
        """The array shown (real values, or RGB for complex input)."""
        return self._data

    @property
    def colormap(self) -> pg.ColorMap:
        """The colour map of real images (the last one set; grey at the start)."""
        return self._colormap

    def set_image(self, data: np.ndarray, *, pixel_um: tuple[float, float] | None = None,
                  unit: str = "", cmap: str | pg.ColorMap | None = "gray",
                  levels: tuple[float, float] | None = None, symmetric: bool = False,
                  origin_um: tuple[float, float] = (0.0, 0.0)) -> None:
        """Show ``data`` (2-D real, 2-D complex → hue/brightness, or (ny, nx, 3) RGB).

        ``pixel_um`` is the pixel size ``(y, x)`` in axis units; ``origin_um`` the position
        ``(y, x)`` of the centre of pixel ``[0, 0]``; ``unit`` labels the values; ``symmetric``
        sets levels ``±`` the 99.5 % quantile of ``|data|``. ``cmap`` is a matplotlib name,
        ``"gray"``, a ``pg.ColorMap`` (Q14) or None (keep the current one); an unknown name keeps
        the current colour map.
        """
        array = np.asarray(data)
        if np.iscomplexobj(array):
            array = complex_to_rgb(array)
        previous = (None if self._data is None
                    else (self._data.shape[:2], self._pixel, self._origin))
        self._data = array
        self._show_empty(False)
        self._pixel = tuple(float(v) for v in (pixel_um or (1.0, 1.0)))
        self._origin = (float(origin_um[0]), float(origin_um[1]))
        if array.ndim == 2 and levels is None:
            finite = array[np.isfinite(array)] if array.dtype.kind == "f" else array.ravel()
            if symmetric:
                levels = symmetric_levels(array)
            elif finite.size:
                lo, hi = float(np.min(finite)), float(np.max(finite))
                levels = (lo, hi if hi > lo else lo + 1.0)
        if array.ndim == 3:
            levels = (0, 255)
            if self.histogram is None:
                self.image_item.setLookupTable(None)  # RGB is shown as it is
        self.image_item.setImage(array, autoLevels=False, levels=levels)
        ny, nx = array.shape[:2]
        self.image_item.setRect(self._origin[1] - 0.5 * self._pixel[1],
                                self._origin[0] - 0.5 * self._pixel[0],
                                nx * self._pixel[1], ny * self._pixel[0])
        if array.ndim == 2:
            self._apply_cmap(cmap)
            if self.histogram is not None and levels is not None:
                self.histogram.setLevels(*levels)
        self._update_axis_labels(unit)
        if previous != (array.shape[:2], self._pixel, self._origin):  # new geometry: show all
            self.plot.autoRange(padding=0.02)
        self._levels_updated()
        self._update_colorbar_visibility()
        for name in self._profiles:
            self._update_profile_graphics(name)
        self._emit_profile()
        for name in list(self._profiles):
            self._emit_moved(name)

    def _apply_cmap(self, cmap: str | pg.ColorMap | None) -> None:
        """Use ``cmap`` for real images (None or an unknown name: keep the current map)."""
        colormap = None
        if isinstance(cmap, pg.ColorMap):
            colormap = cmap
        elif cmap == "gray":
            colormap = pg.ColorMap([0, 1], [(0, 0, 0), (255, 255, 255)])
        elif cmap:
            try:
                colormap = pg.colormap.get(cmap, source="matplotlib")
            except Exception:  # noqa: BLE001 - unknown map name: keep the current LUT
                colormap = None
        if colormap is not None:
            self._colormap = colormap
        if self.histogram is not None:
            if colormap is not None:
                self.histogram.gradient.setColorMap(colormap)
            self.histogram.gradient.showTicks(False)  # setColorMap adds the stop markers again
        else:
            self.image_item.setColorMap(self._colormap)
        if self.colorbar is not None:
            self.colorbar.set_colormap(self._colormap)

    def clear_image(self) -> None:
        """Remove the image and show the placeholder again."""
        self._data = None
        self.image_item.clear()
        self._show_empty(True)

    def _show_empty(self, empty: bool) -> None:
        """Placeholder text instead of the colour bar and scale bar while there is no image.

        The axes stay visible: showing or hiding them changes the view box geometry, which
        shifts views linked to this one by a fraction of a pixel.
        """
        self.placeholder_item.setVisible(empty)
        if self.histogram is not None:
            self.histogram.setVisible(not empty)
        self._update_colorbar_visibility()
        if self.scale_bar_item is not None:
            self.scale_bar_item.setVisible(not empty)
            if not empty:
                self.scale_bar_item.update_scale()
        if empty:
            self.placeholder_item.setPos(0, 0)
            self.plot.setRange(xRange=(-1, 1), yRange=(-1, 1), padding=0)

    def _update_colorbar_visibility(self) -> None:
        if self.colorbar is not None:
            self.colorbar.setVisible(self._data is not None and self._data.ndim == 2)

    def _update_axis_labels(self, unit: str) -> None:
        self.value_unit = unit
        if self.histogram is not None:
            self.histogram.axis.setLabel(unit or "value")
        if self.colorbar is not None:
            self.colorbar.set_unit(unit)
        self.plot.setLabel("bottom", f"x [{self.axis_unit}]")
        self.plot.setLabel("left", f"y [{self.axis_unit}]")
        if not self.show_axes:  # setLabel shows the axis again
            self.plot.hideAxis("left")
            self.plot.hideAxis("bottom")

    # -- levels (Q14) ---------------------------------------------------------------------
    def levels(self) -> tuple[float, float] | None:
        """``(low, high)`` of the colour scale of a real image (None without one)."""
        if self._data is None or self._data.ndim != 2:
            return None
        levels = self.image_item.getLevels()
        if levels is None:
            return None
        return float(levels[0]), float(levels[1])

    def set_levels(self, low: float, high: float) -> None:
        """Set the colour scale to ``low … high`` (``high > low``); linked views follow."""
        low, high = float(low), float(high)
        if not high > low:
            raise ValueError(f"levels need high > low, got ({low}, {high})")
        self.image_item.setLevels((low, high))
        if self.histogram is not None:
            self.histogram.setLevels(low, high)
        self._levels_updated()

    def _levels_updated(self, *_args) -> None:
        levels = self.levels()
        if self.colorbar is not None:
            self.colorbar.set_levels(levels)
        if levels is None or levels == self._last_levels:
            return
        self._last_levels = levels
        self.levels_changed.emit(levels)
        if not self._receiving:
            for other in _alive(self._level_links):
                other._receive_levels(levels)

    def _receive_levels(self, levels: tuple[float, float]) -> None:
        self._receiving = True
        try:
            self.set_levels(*levels)
        finally:
            self._receiving = False

    # -- coordinates and read-out ---------------------------------------------------------
    def to_pixel(self, x: float, y: float) -> tuple[float, float]:
        """Axis coordinates → pixel coordinates ``(row, column)``."""
        return (y - self._origin[0]) / self._pixel[0], (x - self._origin[1]) / self._pixel[1]

    def value_at(self, x: float, y: float) -> Any:
        """Value of the pixel at axis coordinates (None outside)."""
        if self._data is None:
            return None
        row, col = (int(round(v)) for v in self.to_pixel(x, y))
        if 0 <= row < self._data.shape[0] and 0 <= col < self._data.shape[1]:
            return self._data[row, col]
        return None

    def readout_text(self, x: float, y: float) -> str:
        """The read-out line for axis coordinates, in the separators of the default ``QLocale``."""
        text = f"x {fmt(x, 3, self.axis_unit)}   y {fmt(y, 3, self.axis_unit)}"
        value = self.value_at(x, y)
        if value is not None:
            label = self.tr("value")  # outside the f-string so lupdate finds it
            text += f"   {label} {_format_value(value)}"
            if self.value_unit:
                text += f" {self.value_unit}"
        return text

    def _on_mouse_moved(self, pos) -> None:
        if not self.plot.sceneBoundingRect().contains(pos):
            return
        point = self.plot.vb.mapSceneToView(pos)
        self.readout.setText(self.readout_text(point.x(), point.y()))
        tip = self.hover_text(point.x(), point.y())
        if tip:
            QToolTip.showText(self.graphics.mapToGlobal(self.graphics.mapFromScene(pos)), tip,
                              self.graphics)
        elif self.hover is not None:
            QToolTip.hideText()

    # -- interaction (Q2, Q14) ------------------------------------------------------------
    def set_hover(self, callback) -> None:
        """Show ``callback(x, y, value)`` as tool tip under the cursor (None or "" = no tip).

        For map editors: e.g. the name of the structure or capture under the cursor. ``None``
        switches the tool tip off.
        """
        self.hover = callback

    def hover_text(self, x: float, y: float) -> str | None:
        """The tool-tip text at axis coordinates (None without callback or item)."""
        if self.hover is None:
            return None
        text = self.hover(x, y, self.value_at(x, y))
        return str(text) if text else None

    def set_rect_selection(self, enabled: bool) -> None:
        """Rectangle-selection mode: a left drag emits ``rect_selected`` instead of panning.

        Same as ``set_tool("rect")`` / ``set_tool("pan")``.
        """
        self.set_tool("rect" if enabled else "pan")

    @property
    def rect_selection(self) -> bool:
        """True while the rectangle-selection mode is on."""
        return self.plot.vb.selecting

    @property
    def tool(self) -> str:
        """The active tool (one of :data:`TOOLS`)."""
        return self._tool

    def set_tool(self, tool: str) -> None:
        """Choose what a left drag in the image does (Q14).

        ``"pan"`` moves the view (default), ``"line"`` draws the profile
        :attr:`line_tool_profile` (``line_drawn``), ``"rect"`` draws a rectangle
        (``rect_selected``), ``"split"`` pans like ``"pan"``; a split view
        (:class:`nfqt.compare.SplitImageView`) reacts to it. Emits ``tool_changed`` on a change.
        """
        if tool not in TOOLS:
            raise ValueError(f"unknown tool {tool!r}; use one of {TOOLS}")
        self.plot.vb.selecting = tool == "rect"
        self.plot.vb.drawing_line = tool == "line"
        if tool != self._tool:
            self._tool = tool
            self.tool_changed.emit(tool)

    def _on_line_drawn(self, line) -> None:
        start, end = line
        name = self.line_tool_profile
        if name in self._profiles:
            self._move_profile(name, start, end)
        else:
            self.add_line_profile(start, end, name=name)
        self.line_drawn.emit((tuple(start), tuple(end)))

    # -- views ----------------------------------------------------------------------------
    def link(self, other: "ImageView", *, levels: bool = False, profile: bool = False) -> None:
        """Link zoom and pan with another view; optionally the colour levels and the profiles.

        With ``levels`` a change of the levels in either view is copied to the other (the last
        change wins, also a new image). With ``profile`` profiles of the same name are added,
        moved and removed together; the profiles of this view are copied to ``other`` now.
        """
        self.plot.setXLink(other.plot)
        self.plot.setYLink(other.plot)
        if levels:
            for a, b in ((self, other), (other, self)):
                if b not in _alive(a._level_links):
                    a._level_links.append(weakref.ref(b))
            current = self.levels()
            if current is not None:
                other._receive_levels(current)
        if profile:
            for a, b in ((self, other), (other, self)):
                if b not in _alive(a._profile_links):
                    a._profile_links.append(weakref.ref(b))
            for name, roi in self._profiles.items():
                other._receive_profile(name, roi)

    def unlink(self, other: "ImageView") -> None:
        """Undo :meth:`link` with ``other`` (zoom, levels and profiles)."""
        for a, b in ((self, other), (other, self)):
            for axis, setter in ((pg.ViewBox.XAxis, a.plot.setXLink),
                                 (pg.ViewBox.YAxis, a.plot.setYLink)):
                if a.plot.vb.linkedView(axis) is b.plot.vb:
                    setter(None)
            a._level_links = [ref for ref in a._level_links if ref() not in (None, b)]
            a._profile_links = [ref for ref in a._profile_links if ref() not in (None, b)]

    def set_overlay(self, items: Sequence[OverlayItem]) -> None:
        """Replace the overlays (a label adds a tag item after the item's graphic)."""
        graphics = []
        for item in items:
            graphics.extend(self._make_overlay(item))
        for graphic in self._overlays:
            self.plot.removeItem(graphic)
        self._overlays = []
        for graphic in graphics:
            self.plot.addItem(graphic)
            self._overlays.append(graphic)

    @property
    def overlay_items(self) -> list[Any]:
        """The pyqtgraph items of the current overlays."""
        return list(self._overlays)

    def _make_overlay(self, item: OverlayItem) -> list[Any]:
        if item.style not in _LINE_STYLES:
            raise ValueError(f"unknown overlay style {item.style!r}; use one of "
                             f"{sorted(_LINE_STYLES)}")
        if item.label and item.tag_style is not None and item.tag_style not in TAG_STYLES:
            raise ValueError(f"unknown tag style {item.tag_style!r}; use one of "
                             f"{sorted(TAG_STYLES)}")
        pen = pg.mkPen(item.color, width=item.width, style=_LINE_STYLES[item.style])
        graphic, tag_at, anchor = None, None, (0.0, 1.0)
        if item.kind == "rect":
            x, y, w, h = _numbers(item, 4)
            xs, ys = [x, x + w, x + w, x, x], [y, y, y + h, y + h, y]
            graphic = (pg.PlotDataItem(xs, ys, pen=pen) if item.fill is None
                       else _path_item(xs, ys, pen, item.fill))
            tag_at = (x, y + h)
        elif item.kind == "point":
            x, y = _numbers(item, 2)
            brush = pg.mkBrush(item.color if item.fill is None else item.fill)
            graphic = pg.ScatterPlotItem([x], [y], pen=pen, brush=brush, size=8)
            tag_at, anchor = (x, y), (-0.15, 0.5)
        elif item.kind == "polyline":
            xs, ys = item.data
            graphic = pg.PlotDataItem(list(xs), list(ys), pen=pen)
            if len(xs):
                tag_at = (float(list(xs)[-1]), float(list(ys)[-1]))
        elif item.kind == "mask":
            mask = np.asarray(item.data, dtype=bool)
            rgba = np.zeros(mask.shape + (4,), dtype=np.uint8)
            color = pg.mkColor(item.color)
            rgba[mask] = (color.red(), color.green(), color.blue(), 90)
            graphic = pg.ImageItem(rgba, axisOrder="row-major")
            ny, nx = mask.shape
            graphic.setRect(self._origin[1] - 0.5 * self._pixel[1],
                            self._origin[0] - 0.5 * self._pixel[0], nx * self._pixel[1],
                            ny * self._pixel[0])
            if mask.any():
                rows, cols = np.nonzero(mask)
                tag_at = (self._origin[1] + cols.mean() * self._pixel[1],
                          self._origin[0] + rows.mean() * self._pixel[0])
                anchor = (0.5, 0.5)
        elif item.kind in ("circle", "ellipse"):
            if item.kind == "circle":
                cx, cy, a = _numbers(item, 3)
                b, angle = a, 0.0
            else:
                cx, cy, a, b, angle = _numbers(item, 5)
            if a <= 0 or b <= 0:
                raise ValueError(f"{item.kind} needs positive radii, got {item.data!r}")
            xs, ys = _ellipse_points(cx, cy, a, b, angle, np.linspace(0, 2 * np.pi, 129))
            graphic = _path_item(xs, ys, pen, item.fill)
            (tx,), (ty,) = _ellipse_points(cx, cy, a, b, angle, np.array([np.pi / 4]))
            tag_at, anchor = (float(tx), float(ty)), (0.5, 0.5)
        elif item.kind == "text":
            x, y = _numbers(item, 2)
            if not item.label:
                raise ValueError("a text overlay needs a label")
            tag = make_tag(item.label, item.tag_style or "light", tokens=self._tag_tokens,
                           anchor=(0.5, 0.5))
            tag.setPos(x, y)
            return [tag]
        else:
            raise ValueError(f"unknown overlay kind {item.kind!r}")
        graphics = [graphic]
        tagged_by_default = item.kind in ("circle", "ellipse")
        if (item.label and tag_at is not None
                and (tagged_by_default or item.tag_style is not None)):
            tag = make_tag(item.label, item.tag_style or "light", tokens=self._tag_tokens,
                           anchor=anchor)
            tag.setPos(*tag_at)
            graphics.append(tag)
        return graphics

    # -- line profiles --------------------------------------------------------------------
    @property
    def profile(self) -> LineProfile | None:
        """The default profile (name :attr:`DEFAULT_PROFILE`), None without it."""
        return self._profiles.get(self.DEFAULT_PROFILE)

    def profiles(self) -> dict[str, LineProfile]:
        """``{name: LineProfile}`` of every profile, in the order they were added."""
        return dict(self._profiles)

    def add_line_profile(self, start_xy: Sequence[float], end_xy: Sequence[float],
                         width: float = 0.0, *, name: str = DEFAULT_PROFILE, color=None,
                         show_band: bool = False) -> LineProfile:
        """Add (or replace) the line-profile ROI ``name`` (band ``width`` in axis units).

        Parameters
        ----------
        start_xy, end_xy : (x, y)
            End points in axis units.
        width : float
            Band width in axis units (0 = the line only).
        name : str
            Profile name; the default profile "1" drives ``profile_changed`` and ``roi_changed``.
        color : colour, optional
            Pen colour; None = ``tokens.overlay_accent`` with tokens, else cyan.
        show_band : bool
            Draw the two band edges (dashed) when ``width > 0``.
        """
        roi = self._add_profile(name, start_xy, end_xy, width, color, show_band)
        for other in _alive(self._profile_links):
            other._receive_profile(name, roi)
        return roi

    def _add_profile(self, name, start_xy, end_xy, width, color, show_band) -> LineProfile:
        name = str(name)
        if name in self._profiles:
            self._remove_profile(name)
        pen_color = color if color is not None else (
            self.tokens.overlay_accent if self.tokens is not None else "c")
        handles = {} if self.tokens is None else {"handlePen": pg.mkPen(pen_color, width=1.5)}
        roi = LineProfile([list(start_xy), list(end_xy)], width=width, name=name,
                          pen=pg.mkPen(pen_color, width=1.5), **handles)
        roi.show_band = bool(show_band)
        roi.color_spec = color
        self.plot.addItem(roi)
        marks = pg.PlotDataItem([], [], pen=roi.pen, connect="pairs")
        band_pen = pg.mkPen(roi.pen.color(), width=1, style=Qt.DashLine)
        band = [pg.PlotDataItem([], [], pen=band_pen), pg.PlotDataItem([], [], pen=band_pen)]
        for item in (marks, *band):
            self.plot.addItem(item, ignoreBounds=True)
            item.hide()
        self._profiles[name] = roi
        self._profile_parts[name] = {"marks": marks, "band": band}
        # bound methods of this QObject, not partials: a partial held by the connection would
        # keep the view alive after its last Python reference is gone
        roi.sigRegionChanged.connect(self._on_roi_changing)
        roi.sigRegionChangeFinished.connect(self._on_roi_finished)
        self._update_profile_graphics(name)
        if name == self.DEFAULT_PROFILE:
            self._emit_profile()
        self._emit_moved(name)
        return roi

    def _receive_profile(self, name: str, roi: LineProfile) -> None:
        start, end = _roi_endpoints(roi)
        self._add_profile(name, start, end, roi.width, roi.color_spec, roi.show_band)

    def remove_profile(self, name: str) -> None:
        """Remove the profile ``name`` (``KeyError`` if there is none); linked views follow."""
        if name not in self._profiles:
            raise KeyError(f"no profile {name!r}; profiles: {sorted(self._profiles)}")
        self._remove_profile(name)
        for other in _alive(self._profile_links):
            if name in other._profiles:
                other._remove_profile(name)

    def _remove_profile(self, name: str) -> None:
        roi = self._profiles.pop(name)
        parts = self._profile_parts.pop(name)
        self.plot.removeItem(roi)
        for item in (parts["marks"], *parts["band"]):
            self.plot.removeItem(item)
        self._live_pending.discard(name)
        self._live_last.pop(name, None)

    def _profile(self, name: str | None) -> LineProfile:
        key = self.DEFAULT_PROFILE if name is None else name
        if key not in self._profiles:
            raise KeyError(f"no profile {key!r}; profiles: {sorted(self._profiles)}")
        return self._profiles[key]

    def profile_endpoints(self, name: str | None = None
                          ) -> tuple[tuple[float, float], tuple[float, float]]:
        """End points ``(x, y)`` of a profile ROI in axis units (default: profile "1")."""
        return _roi_endpoints(self._profile(name))

    def set_profile_endpoints(self, start_xy: Sequence[float], end_xy: Sequence[float], *,
                              name: str = DEFAULT_PROFILE) -> None:
        """Move the end points of profile ``name``; signals as after a drag, linked views follow."""
        self._profile(name)
        self._move_profile(name, start_xy, end_xy)

    def _move_profile(self, name: str, start_xy, end_xy, *, finish: bool = True) -> None:
        roi = self._profiles[name]
        first, second = roi.getHandles()[:2]
        roi.movePoint(first, QPointF(float(start_xy[0]), float(start_xy[1])), finish=False)
        roi.movePoint(second, QPointF(float(end_xy[0]), float(end_xy[1])), finish=finish)

    def set_profile_marks(self, name: str, distances: Sequence[float]) -> None:
        """Draw short marks across profile ``name`` at ``distances`` (axis units from its start),
        e.g. the object edges of a profile metric; an empty sequence removes them."""
        roi = self._profile(name)
        roi.marks = tuple(float(d) for d in distances)
        self._update_profile_graphics(name)

    def profile_marks(self, name: str) -> tuple[float, ...]:
        """The mark distances of profile ``name``."""
        return self._profile(name).marks

    def profile_mark_item(self, name: str) -> pg.PlotDataItem:
        """The item that draws the marks of profile ``name``."""
        self._profile(name)
        return self._profile_parts[name]["marks"]

    def profile_band_items(self, name: str) -> tuple[pg.PlotDataItem, pg.PlotDataItem]:
        """The two band-edge items of profile ``name`` (left and right of the line)."""
        self._profile(name)
        lower, upper = self._profile_parts[name]["band"]
        return lower, upper

    def _update_profile_graphics(self, name: str) -> None:
        roi = self._profiles[name]
        parts = self._profile_parts[name]
        (x0, y0), (x1, y1) = _roi_endpoints(roi)
        length = float(np.hypot(x1 - x0, y1 - y0))
        marks, (lower, upper) = parts["marks"], parts["band"]
        if length <= 0:
            for item in (marks, lower, upper):
                item.hide()
            return
        ux, uy = (x1 - x0) / length, (y1 - y0) / length
        nx, ny = -uy, ux
        if roi.marks:
            half = self.MARK_FRACTION * length
            xs, ys = [], []
            for d in roi.marks:
                px, py = x0 + d * ux, y0 + d * uy
                xs += [px - half * nx, px + half * nx]
                ys += [py - half * ny, py + half * ny]
            marks.setData(xs, ys)
            marks.show()
        else:
            marks.setData([], [])
            marks.hide()
        if roi.show_band and roi.width > 0:
            h = 0.5 * roi.width
            lower.setData([x0 - h * nx, x1 - h * nx], [y0 - h * ny, y1 - h * ny])
            upper.setData([x0 + h * nx, x1 + h * nx], [y0 + h * ny, y1 + h * ny])
            lower.show()
            upper.show()
        else:
            lower.hide()
            upper.hide()

    def profile_values(self, name: str | None = None) -> tuple[np.ndarray, np.ndarray] | None:
        """``(distance in axis units, values)`` along a profile ROI (default: profile "1"; None
        without data or ROI)."""
        key = self.DEFAULT_PROFILE if name is None else name
        roi = self._profiles.get(key)
        if roi is None or self._data is None or self._data.ndim != 2:
            return None
        (x0, y0), (x1, y1) = _roi_endpoints(roi)
        start = self.to_pixel(x0, y0)
        end = self.to_pixel(x1, y1)
        width_px = max(roi.width / self._pixel[1], 1.0)
        distance_px, values = line_profile(self._data, start, end, width_px=width_px)
        length_axis = float(np.hypot(x1 - x0, y1 - y0))
        length_px = float(np.hypot(end[0] - start[0], end[1] - start[1]))
        scale = length_axis / length_px if length_px > 0 else 1.0
        return distance_px * scale, values

    def _on_roi_changing(self, roi: LineProfile) -> None:
        if self._profiles.get(roi.name) is roi:
            self._on_profile_changing(roi.name)

    def _on_roi_finished(self, roi: LineProfile) -> None:
        if self._profiles.get(roi.name) is roi:
            self._on_profile_finished(roi.name)

    def _on_profile_changing(self, name: str, *_args) -> None:
        if name not in self._profiles:
            return
        self._update_profile_graphics(name)
        if not self._receiving:
            self._send_endpoints(name, finish=False)
        now = time.monotonic()
        if now - self._live_last.get(name, -math.inf) >= self.PROFILE_LIVE_INTERVAL_S:
            self._live_last[name] = now
            self._live_pending.discard(name)
            self._emit_moved(name)
        else:
            self._live_pending.add(name)
            if not self._live_timer.isActive():
                wait_s = self.PROFILE_LIVE_INTERVAL_S - (now - self._live_last[name])
                self._live_timer.start(max(1, int(math.ceil(wait_s * 1000))))

    def _flush_live(self) -> None:
        now = time.monotonic()
        for name in sorted(self._live_pending):
            if name in self._profiles:
                self._live_last[name] = now
                self._emit_moved(name)
        self._live_pending.clear()

    def _on_profile_finished(self, name: str, *_args) -> None:
        if name not in self._profiles:
            return
        self._live_pending.discard(name)
        if not self._receiving:
            self._send_endpoints(name, finish=True)
        if name == self.DEFAULT_PROFILE:
            self.roi_changed.emit(self._profiles[name])
            self._emit_profile()
        self._emit_moved(name)

    def _send_endpoints(self, name: str, *, finish: bool) -> None:
        start, end = _roi_endpoints(self._profiles[name])
        for other in _alive(self._profile_links):
            if name in other._profiles:
                other._receiving = True
                try:
                    other._move_profile(name, start, end, finish=finish)
                finally:
                    other._receiving = False

    def _emit_profile(self) -> None:
        values = self.profile_values()
        if values is not None:
            self.profile_changed.emit(values)

    def _emit_moved(self, name: str) -> None:
        values = self.profile_values(name)
        if values is not None:
            self.profile_moved.emit(name, values)

    # -- presentation ---------------------------------------------------------------------
    def toggle_full_screen(self) -> None:
        """Show this view alone in full screen, or return it to its place."""
        if self.isFullScreen():
            self.setWindowFlags(self._saved_flags)
            self.showNormal()
            self.setParent(self._saved_parent)
            if self._saved_layout is not None:
                self._saved_layout.addWidget(self)
            self.show()
        else:
            self._saved_parent = self.parentWidget()
            self._saved_layout = self._saved_parent.layout() if self._saved_parent else None
            self._saved_flags = self.windowFlags()
            self.setParent(None)
            self.setWindowFlags(Qt.Window)
            self.showFullScreen()


# ----------------------------------------------------------------------------------------------
# small helpers of the widgets
# ----------------------------------------------------------------------------------------------
def _numbers(item: OverlayItem, count: int) -> tuple[float, ...]:
    """``item.data`` as ``count`` floats; ``ValueError`` names the kind otherwise."""
    try:
        values = tuple(float(v) for v in item.data)
    except (TypeError, ValueError):
        values = ()
    if len(values) != count:
        raise ValueError(f"overlay {item.kind!r} needs {count} numbers, got {item.data!r}")
    return values


def _ellipse_points(cx: float, cy: float, a: float, b: float, angle_deg: float,
                    t: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    phi = math.radians(angle_deg)
    u, v = a * np.cos(t), b * np.sin(t)
    return cx + u * math.cos(phi) - v * math.sin(phi), cy + u * math.sin(phi) + v * math.cos(phi)


def _path_item(xs, ys, pen, fill) -> QGraphicsPathItem:
    """A closed outline in axis units (cosmetic pen), filled when ``fill`` is given."""
    path = QPainterPath()
    path.addPolygon(QPolygonF([QPointF(float(x), float(y)) for x, y in zip(xs, ys)]))
    path.closeSubpath()
    item = QGraphicsPathItem(path)
    item.setPen(pen)
    item.setBrush(pg.mkBrush(fill) if fill is not None else pg.mkBrush(None))
    return item


def _alive(refs: Sequence[weakref.ref]) -> list[Any]:
    """The linked views of ``refs`` that still exist (Python object and Qt object)."""
    views = []
    for ref in refs:
        view = ref()
        if view is not None and shiboken6.isValid(view):
            views.append(view)
    return views


def _roi_endpoints(roi: LineProfile) -> tuple[tuple[float, float], tuple[float, float]]:
    points = [roi.mapToParent(p) for p in roi.listPoints()]
    return (points[0].x(), points[0].y()), (points[1].x(), points[1].y())


def _format_value(value: Any) -> str:
    """A pixel value in the default ``QLocale`` (six significant digits, no grouping)."""
    array = np.asarray(value)
    if array.ndim:
        return " ".join(_format_value(v) for v in array.ravel())
    locale = QLocale()
    locale.setNumberOptions(QLocale.NumberOption.OmitGroupSeparator)
    if array.dtype.kind in "iub":
        return locale.toString(int(array))
    return locale.toString(float(array), "g", 6)

