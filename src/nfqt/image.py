"""Image view with physical axes, LUT, linked views, line profiles and overlays (pyqtgraph).

:class:`ImageView` shows a 2-D array in a ``PlotItem`` with axes in µm (from the pixel size), a
histogram / LUT with a colour bar label (unit), a cursor read-out, optional linking of zoom and pan
with other views, overlays (markers, rectangles, masks) and line profiles; optionally a hover
tool tip from a callback and a rectangle-selection mode for map editors (Q2, IQprep
``PositionView`` interactions).

Array convention (all four repositories): axis 0 = y, axis 1 = x; the image is drawn as stored —
row 0 at the bottom, y up, x to the right (a plain plot of the numbers, no display convention).

:class:`LineProfile` is a ``LineSegmentROI`` with a band width; :func:`line_profile` is the pure
computation behind it (mean across the band, samples with fewer than ``min_valid`` valid points
across the band are NaN — the ≥ 50 % rule of ConfocalStudio).

Adapted from Albameasure ``preview_label.py`` and ConfocalStudio ``views.py`` /
``profile_line.py`` (colleague, used with permission).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QGraphicsRectItem, QLabel, QToolTip, QVBoxLayout, QWidget

__all__ = ["line_profile", "symmetric_levels", "complex_to_rgb", "OverlayItem", "ImageView",
           "LineProfile"]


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


# ----------------------------------------------------------------------------------------------
# widgets
# ----------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class OverlayItem:
    """A simple overlay in physical units: ``kind`` ``"rect"`` (x, y, w, h), ``"point"`` (x, y),
    ``"polyline"`` (xs, ys) or ``"mask"`` (boolean array on the image grid)."""

    kind: str
    data: Any
    color: str = "y"
    label: str = ""


class LineProfile(pg.LineSegmentROI):
    """Line ROI with a band width (in physical units of the view)."""

    def __init__(self, positions, width: float = 0.0, **kwargs):
        super().__init__(positions, **kwargs)
        self.width = float(width)


class _SelectViewBox(pg.ViewBox):
    """ViewBox whose left drag draws a selection rectangle while ``selecting`` is on."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.selecting = False
        self.on_selected = None
        self.band = QGraphicsRectItem()
        self.band.setPen(pg.mkPen("y", width=1, style=Qt.DashLine))
        self.band.setBrush(pg.mkBrush(255, 255, 0, 40))
        self.band.setZValue(1e9)
        self.band.hide()
        self.addItem(self.band, ignoreBounds=True)

    def mouseDragEvent(self, ev, axis=None):  # noqa: N802 - Qt naming
        if not self.selecting or ev.button() != Qt.LeftButton:
            super().mouseDragEvent(ev, axis)
            return
        ev.accept()
        start = self.mapSceneToView(ev.buttonDownScenePos())
        end = self.mapSceneToView(ev.scenePos())
        x0, x1 = sorted((start.x(), end.x()))
        y0, y1 = sorted((start.y(), end.y()))
        self.band.setRect(x0, y0, x1 - x0, y1 - y0)
        self.band.show()
        if ev.isFinish():
            self.band.hide()
            if self.on_selected is not None and x1 > x0 and y1 > y0:
                self.on_selected((x0, y0, x1 - x0, y1 - y0))


class ImageView(QWidget):
    """pyqtgraph image in a plot with physical axes, LUT, cursor read-out and overlays.

    Signals
    -------
    roi_changed(object)
        The ROI that changed (after the drag ended).
    profile_changed(object)
        ``(distance, values)`` of the line profile after it changed.
    rect_selected(object)
        ``(x, y, width, height)`` in axis units of a rectangle drawn in selection mode (Q2).
    """

    roi_changed = Signal(object)
    profile_changed = Signal(object)
    rect_selected = Signal(object)

    #: Largest width of the histogram next to the image in px (the colour bar stays fully visible).
    HISTOGRAM_WIDTH_PX = 36

    def __init__(self, parent: QWidget | None = None, *, title: str = "", unit: str = "µm",
                 placeholder: str = "No image"):
        super().__init__(parent)
        self.axis_unit = unit
        self._data: np.ndarray | None = None
        self._pixel = (1.0, 1.0)  # (y, x) size of one pixel in axis units
        self._origin = (0.0, 0.0)  # (y, x) of the centre of pixel [0, 0]
        self._overlays: list[Any] = []
        self.profile: LineProfile | None = None
        self.hover = None  # callable(x, y, value) -> str | None (Q2)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.graphics = pg.GraphicsLayoutWidget(self)
        layout.addWidget(self.graphics, 1)
        self.readout = QLabel(self)
        layout.addWidget(self.readout)

        self.plot = self.graphics.addPlot(title=title, viewBox=_SelectViewBox())
        self.plot.vb.on_selected = self.rect_selected.emit
        self.plot.setAspectLocked(True)
        self.plot.setLabel("bottom", "x", units=None)
        self.plot.setLabel("left", "y", units=None)
        self.image_item = pg.ImageItem(axisOrder="row-major")
        self.plot.addItem(self.image_item)
        self.histogram = pg.HistogramLUTItem(image=self.image_item)
        self.graphics.addItem(self.histogram)
        # readability (Q7): plain axis values, a slim histogram, a colour bar without stop markers
        from .plots import plain_axes

        plain_axes(self.plot)
        self.histogram.axis.enableAutoSIPrefix(False)
        self.histogram.vb.setMaximumWidth(self.HISTOGRAM_WIDTH_PX)
        self.histogram.gradient.showTicks(False)
        self.placeholder_item = pg.TextItem(placeholder, color=(170, 170, 170), anchor=(0.5, 0.5))
        self.plot.addItem(self.placeholder_item, ignoreBounds=True)
        self.plot.scene().sigMouseMoved.connect(self._on_mouse_moved)
        self._update_axis_labels("")
        self._show_empty(True)

    # -- data -----------------------------------------------------------------------------
    @property
    def data(self) -> np.ndarray | None:
        """The array shown (real values, or RGB for complex input)."""
        return self._data

    def set_image(self, data: np.ndarray, *, pixel_um: tuple[float, float] | None = None,
                  unit: str = "", cmap: str | None = "gray",
                  levels: tuple[float, float] | None = None, symmetric: bool = False,
                  origin_um: tuple[float, float] = (0.0, 0.0)) -> None:
        """Show ``data`` (2-D real, 2-D complex → hue/brightness, or (ny, nx, 3) RGB).

        ``pixel_um`` is the pixel size ``(y, x)`` in axis units; ``origin_um`` the position
        ``(y, x)`` of the centre of pixel ``[0, 0]``; ``unit`` labels the values; ``symmetric``
        sets levels ``±`` the 99.5 % quantile of ``|data|``.
        """
        array = np.asarray(data)
        self._show_empty(False)
        if np.iscomplexobj(array):
            array = complex_to_rgb(array)
        previous = (None if self._data is None
                    else (self._data.shape[:2], self._pixel, self._origin))
        self._data = array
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
        self.image_item.setImage(array, autoLevels=False, levels=levels)
        ny, nx = array.shape[:2]
        self.image_item.setRect(self._origin[1] - 0.5 * self._pixel[1],
                                self._origin[0] - 0.5 * self._pixel[0],
                                nx * self._pixel[1], ny * self._pixel[0])
        if array.ndim == 2:
            if cmap:
                try:
                    self.histogram.gradient.setColorMap(pg.colormap.get(cmap, source="matplotlib")
                                                        if cmap != "gray" else
                                                        pg.ColorMap([0, 1], [(0, 0, 0), (255, 255, 255)]))
                except Exception:  # noqa: BLE001 - unknown map name: keep the current LUT
                    pass
                self.histogram.gradient.showTicks(False)  # setColorMap adds the stop markers again
            if levels is not None:
                self.histogram.setLevels(*levels)
        self._update_axis_labels(unit)
        if previous != (array.shape[:2], self._pixel, self._origin):  # new geometry: show all
            self.plot.autoRange(padding=0.02)
        self._emit_profile()

    def clear_image(self) -> None:
        """Remove the image and show the placeholder again."""
        self._data = None
        self.image_item.clear()
        self._show_empty(True)

    def _show_empty(self, empty: bool) -> None:
        """Placeholder text instead of the histogram while there is no image.

        The axes stay visible: showing or hiding them changes the view box geometry, which
        shifts views linked to this one by a fraction of a pixel.
        """
        self.placeholder_item.setVisible(empty)
        self.histogram.setVisible(not empty)
        if empty:
            self.placeholder_item.setPos(0, 0)
            self.plot.setRange(xRange=(-1, 1), yRange=(-1, 1), padding=0)

    def _update_axis_labels(self, unit: str) -> None:
        self.value_unit = unit
        self.histogram.axis.setLabel(unit or "value")
        self.plot.setLabel("bottom", f"x [{self.axis_unit}]")
        self.plot.setLabel("left", f"y [{self.axis_unit}]")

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

    def _on_mouse_moved(self, pos) -> None:
        if not self.plot.sceneBoundingRect().contains(pos):
            return
        point = self.plot.vb.mapSceneToView(pos)
        value = self.value_at(point.x(), point.y())
        text = f"x {point.x():.3f} {self.axis_unit}   y {point.y():.3f} {self.axis_unit}"
        if value is not None:
            text += f"   value {np.asarray(value).round(6)} {self.value_unit}"
        self.readout.setText(text)
        tip = self.hover_text(point.x(), point.y())
        if tip:
            QToolTip.showText(self.graphics.mapToGlobal(self.graphics.mapFromScene(pos)), tip,
                              self.graphics)
        elif self.hover is not None:
            QToolTip.hideText()

    # -- interaction (Q2) -----------------------------------------------------------------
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
        """Rectangle-selection mode: a left drag emits ``rect_selected`` instead of panning."""
        self.plot.vb.selecting = bool(enabled)

    @property
    def rect_selection(self) -> bool:
        """True while the rectangle-selection mode is on."""
        return self.plot.vb.selecting

    # -- views ----------------------------------------------------------------------------
    def link(self, other: "ImageView") -> None:
        """Link zoom and pan with another view."""
        self.plot.setXLink(other.plot)
        self.plot.setYLink(other.plot)

    def set_overlay(self, items: Sequence[OverlayItem]) -> None:
        """Replace the overlays."""
        for graphic in self._overlays:
            self.plot.removeItem(graphic)
        self._overlays = []
        for item in items:
            graphic = self._make_overlay(item)
            if graphic is not None:
                self.plot.addItem(graphic)
                self._overlays.append(graphic)

    @property
    def overlay_items(self) -> list[Any]:
        """The pyqtgraph items of the current overlays."""
        return list(self._overlays)

    def _make_overlay(self, item: OverlayItem):
        pen = pg.mkPen(item.color, width=1.5)
        if item.kind == "rect":
            x, y, w, h = item.data
            return pg.PlotDataItem([x, x + w, x + w, x, x], [y, y, y + h, y + h, y], pen=pen)
        if item.kind == "point":
            x, y = item.data
            return pg.ScatterPlotItem([x], [y], pen=pen, brush=pg.mkBrush(item.color), size=8)
        if item.kind == "polyline":
            xs, ys = item.data
            return pg.PlotDataItem(list(xs), list(ys), pen=pen)
        if item.kind == "mask":
            mask = np.asarray(item.data, dtype=bool)
            rgba = np.zeros(mask.shape + (4,), dtype=np.uint8)
            color = pg.mkColor(item.color)
            rgba[mask] = (color.red(), color.green(), color.blue(), 90)
            graphic = pg.ImageItem(rgba, axisOrder="row-major")
            ny, nx = mask.shape
            graphic.setRect(self._origin[1] - 0.5 * self._pixel[1],
                            self._origin[0] - 0.5 * self._pixel[0], nx * self._pixel[1],
                            ny * self._pixel[0])
            return graphic
        raise ValueError(f"unknown overlay kind {item.kind!r}")

    def add_line_profile(self, start_xy: Sequence[float], end_xy: Sequence[float],
                         width: float = 0.0) -> LineProfile:
        """Add (or replace) the line-profile ROI; ``width`` is the band width in axis units."""
        if self.profile is not None:
            self.plot.removeItem(self.profile)
        self.profile = LineProfile([list(start_xy), list(end_xy)], width=width,
                                   pen=pg.mkPen("c", width=1.5))
        self.plot.addItem(self.profile)
        self.profile.sigRegionChangeFinished.connect(self._on_profile_moved)
        self._emit_profile()
        return self.profile

    def profile_endpoints(self) -> tuple[tuple[float, float], tuple[float, float]]:
        """End points ``(x, y)`` of the profile ROI in axis units."""
        points = [self.profile.mapToParent(p) for p in self.profile.listPoints()]
        return (points[0].x(), points[0].y()), (points[1].x(), points[1].y())

    def profile_values(self) -> tuple[np.ndarray, np.ndarray] | None:
        """``(distance in axis units, values)`` along the profile ROI (None without data/ROI)."""
        if self.profile is None or self._data is None or self._data.ndim != 2:
            return None
        (x0, y0), (x1, y1) = self.profile_endpoints()
        start = self.to_pixel(x0, y0)
        end = self.to_pixel(x1, y1)
        width_px = max(self.profile.width / self._pixel[1], 1.0)
        distance_px, values = line_profile(self._data, start, end, width_px=width_px)
        length_axis = float(np.hypot(x1 - x0, y1 - y0))
        length_px = float(np.hypot(end[0] - start[0], end[1] - start[1]))
        scale = length_axis / length_px if length_px > 0 else 1.0
        return distance_px * scale, values

    def _on_profile_moved(self, *_args) -> None:
        self.roi_changed.emit(self.profile)
        self._emit_profile()

    def _emit_profile(self) -> None:
        values = self.profile_values()
        if values is not None:
            self.profile_changed.emit(values)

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
