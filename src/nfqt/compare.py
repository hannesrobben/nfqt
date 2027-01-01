"""Before / after comparison of two images of the same geometry in one view (Q15).

:class:`SplitImageView` holds an :class:`nfqt.image.ImageView` (:attr:`~SplitImageView.view`, the
left or "before" image with axes, colour bar, overlays and profiles) and draws a second image on
top of it, clipped to the right of a draggable vertical divider. A round white handle with "<>"
sits on the divider; two caption tags name the halves ("Before 18.4 µm" in white, "Now 27.6 µm" in
red; mockups 6 and 9). Both halves share the colour map and the levels of the view. Without a
right image only the left one is shown.

The divider can be dragged by the line itself or by the handle; :meth:`SplitImageView.set_split`
moves it without a signal. Captions, handle and hint are drawn in screen pixels and follow zoom
and resizing.
"""

from __future__ import annotations

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QFont, QFontMetricsF, QPainter
from PySide6.QtWidgets import QGraphicsItem, QGraphicsRectItem, QVBoxLayout, QWidget

from .image import TAG_STYLES, ImageView, complex_to_rgb
from .tokens import LIGHT, Tokens

__all__ = ["SplitImageView", "ScreenTag", "SplitHandle"]


class ScreenTag(pg.GraphicsObject):
    """A caption drawn in screen pixels: a filled tag (``style`` of
    :data:`nfqt.image.TAG_STYLES`) or plain text (``style=None``, ``overlay_light``).

    The item's position is its top-left corner in the coordinates of its parent.
    """

    PAD_X_PX = 10
    PAD_Y_PX = 6

    def __init__(self, text: str = "", style: str | None = "light", *, tokens: Tokens = LIGHT,
                 parent=None):
        super().__init__(parent)
        if style is not None and style not in TAG_STYLES:
            raise ValueError(f"unknown tag style {style!r}; use one of {sorted(TAG_STYLES)}")
        self.tokens = tokens
        self.style = style
        self.text = str(text)
        self._font = QFont()
        self.setAcceptedMouseButtons(Qt.NoButton)

    def set_text(self, text: str, style: str | None = None) -> None:
        """Change the text (and the style, when given)."""
        if style is not None and style not in TAG_STYLES:
            raise ValueError(f"unknown tag style {style!r}; use one of {sorted(TAG_STYLES)}")
        self.prepareGeometryChange()
        self.text = str(text)
        if style is not None:
            self.style = style
        self.update()

    def boundingRect(self) -> QRectF:  # noqa: N802 - Qt API
        metrics = QFontMetricsF(self._font)
        pad_x = self.PAD_X_PX if self.style is not None else 0
        pad_y = self.PAD_Y_PX if self.style is not None else 0
        return QRectF(0.0, 0.0, metrics.horizontalAdvance(self.text) + 2 * pad_x,
                      metrics.height() + 2 * pad_y)

    def paint(self, painter: QPainter, *_args) -> None:  # noqa: D401 - Qt API
        """Draw the tag."""
        rect = self.boundingRect()
        painter.setFont(self._font)
        if self.style is None:
            painter.setPen(pg.mkColor(self.tokens.overlay_light))
            painter.drawText(rect, Qt.AlignLeft | Qt.AlignVCenter, self.text)
            return
        background, foreground = (getattr(self.tokens, name) for name in TAG_STYLES[self.style])
        painter.fillRect(rect, pg.mkColor(background))
        painter.setPen(pg.mkColor(foreground))
        painter.drawText(rect, Qt.AlignCenter, self.text)


class SplitHandle(pg.GraphicsObject):
    """Round white handle with a painted "<>" on the divider; dragging it moves the divider.

    The item's position is the centre of the circle (screen pixels in the view box).

    Parameters
    ----------
    view_box : pyqtgraph.ViewBox
        The view box of the image (maps the cursor to axis units).
    divider : pyqtgraph.InfiniteLine
        The line the handle moves. The handle keeps only these two items, not the split view:
        a reference back to the widget would put it into a reference cycle, and the cycle
        collector then frees a live widget in any order (heap corruption).
    """

    RADIUS_PX = 18

    def __init__(self, view_box: pg.ViewBox, divider: pg.InfiniteLine, *, tokens: Tokens = LIGHT,
                 parent=None):
        super().__init__(parent)
        self._view_box = view_box
        self._divider = divider
        self.tokens = tokens
        self.setCursor(Qt.SizeHorCursor)
        self.setZValue(1e8 + 1)

    def boundingRect(self) -> QRectF:  # noqa: N802 - Qt API
        r = self.RADIUS_PX + 1
        return QRectF(-r, -r, 2 * r, 2 * r)

    def paint(self, painter: QPainter, *_args) -> None:  # noqa: D401 - Qt API
        """Draw the circle and the two chevrons."""
        r = self.RADIUS_PX
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setPen(pg.mkPen(self.tokens.line, width=1))
        painter.setBrush(pg.mkBrush(self.tokens.white))
        painter.drawEllipse(QPointF(0, 0), r, r)
        pen = pg.mkPen(self.tokens.ink, width=2)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        painter.setPen(pen)
        w, h, gap = 0.22 * r, 0.3 * r, 0.12 * r
        painter.drawPolyline([QPointF(-gap, -h), QPointF(-gap - w, 0), QPointF(-gap, h)])
        painter.drawPolyline([QPointF(gap, -h), QPointF(gap + w, 0), QPointF(gap, h)])

    def mouseDragEvent(self, ev) -> None:  # noqa: N802 - pyqtgraph API
        """Move the divider to the x of the cursor."""
        if ev.button() != Qt.LeftButton:
            ev.ignore()
            return
        ev.accept()
        self._divider.setValue(self._view_box.mapSceneToView(ev.scenePos()).x())


class SplitImageView(QWidget):
    """Two images of the same geometry in one view, split by a draggable vertical divider.

    Parameters
    ----------
    parent : QWidget, optional
    hint : str, optional
        Text at the bottom left while two images are shown (default: "Drag the divider",
        translated); ``""`` shows none.
    tokens : Tokens
        Colours of handle, captions and hint.
    **view_kwargs
        Passed to :class:`nfqt.image.ImageView` (e.g. ``show_axes=False, colorbar="slim"``).

    Attributes
    ----------
    view : ImageView
        The view with the left image; use it for overlays, profiles, tools and links.
    right_item : pyqtgraph.ImageItem
        The right image, clipped to the right of the divider.
    divider : pyqtgraph.InfiniteLine
    handle : SplitHandle
    left_tag, right_tag : ScreenTag
    hint_item : ScreenTag or None

    Signals
    -------
    split_moved(float)
        The divider position as a fraction of the image width (0 = left edge), after a drag of
        the divider or the handle (not after :meth:`set_split`).
    """

    split_moved = Signal(float)

    GAP_PX = 8
    MARGIN_PX = 12

    def __init__(self, parent: QWidget | None = None, *, hint: str | None = None,
                 tokens: Tokens = LIGHT, **view_kwargs):
        super().__init__(parent)
        self.tokens = tokens
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.view = ImageView(self, **view_kwargs)
        layout.addWidget(self.view)
        plot = self.view.plot
        view_box = plot.vb
        self._fraction = 0.5
        self._silent = False
        self._has_right = False

        self._clip = QGraphicsRectItem()
        self._clip.setPen(pg.mkPen(None))
        self._clip.setBrush(pg.mkBrush(None))
        self._clip.setFlag(QGraphicsItem.ItemClipsChildrenToShape, True)
        plot.addItem(self._clip, ignoreBounds=True)
        self.right_item = pg.ImageItem(axisOrder="row-major")
        self.right_item.setParentItem(self._clip)

        self.divider = pg.InfiniteLine(angle=90, movable=True,
                                       pen=pg.mkPen(tokens.white, width=1.5),
                                       hoverPen=pg.mkPen(tokens.accent, width=2))
        self.divider.setZValue(1e7)
        plot.addItem(self.divider, ignoreBounds=True)
        self.divider.sigPositionChanged.connect(self._on_divider_moved)

        self.handle = SplitHandle(view_box, self.divider, tokens=tokens)
        self.handle.setParentItem(view_box)
        self.left_tag = ScreenTag("", "light", tokens=tokens)
        self.right_tag = ScreenTag("", "accent", tokens=tokens)
        for tag in (self.left_tag, self.right_tag):
            tag.setParentItem(view_box)
            tag.setZValue(1e8)
        text = hint if hint is not None else self.tr("Drag the divider")
        self.hint_item: ScreenTag | None = None
        if text:
            self.hint_item = ScreenTag(text, None, tokens=tokens)
            self.hint_item.setParentItem(view_box)
            self.hint_item.setZValue(1e8)

        view_box.sigRangeChanged.connect(self._place_screen_items)
        view_box.sigResized.connect(self._place_screen_items)
        self.view.levels_changed.connect(self._sync_lut)
        if self.view.histogram is not None:
            self.view.histogram.gradient.sigGradientChanged.connect(self._sync_lut)
        self._show_right(False)

    # -- images ---------------------------------------------------------------------------
    def set_images(self, left: np.ndarray, right: np.ndarray | None = None,
                   **set_image_kwargs) -> None:
        """Show ``left`` (as :meth:`ImageView.set_image` with ``set_image_kwargs``) and ``right``.

        ``right`` must have the shape of ``left`` (complex input becomes hue / brightness as in
        the view); None shows only ``left``. The divider keeps its fraction.
        """
        right_array = None
        if right is not None:
            right_array = np.asarray(right)
            if right_array.shape != np.asarray(left).shape:
                raise ValueError(f"right image shape {right_array.shape} differs from the left "
                                 f"one {np.asarray(left).shape}")
            if np.iscomplexobj(right_array):
                right_array = complex_to_rgb(right_array)
        self.view.set_image(left, **set_image_kwargs)
        if right_array is None:
            self.right_item.clear()
            self._show_right(False)
            return
        self.right_item.setImage(right_array, autoLevels=False,
                                 levels=self.view.levels() or (0, 255))
        rect = self._image_rect()
        self.right_item.setRect(rect.x(), rect.y(), rect.width(), rect.height())
        self._sync_lut()
        self.divider.setBounds((rect.left(), rect.right()))
        self._show_right(True)
        self.set_split(self._fraction)

    def _image_rect(self) -> QRectF:
        item = self.view.image_item
        return item.mapRectToParent(item.boundingRect())

    def _sync_lut(self, *_args) -> None:
        """Give the right image the colour map and the levels of the view."""
        data = self.right_item.image
        if data is None:
            return
        if data.ndim == 3:
            self.right_item.setLookupTable(None)
            self.right_item.setLevels((0, 255))
            return
        if self.view.histogram is not None:
            lut = self.view.histogram.gradient.getLookupTable(512, alpha=False)
        else:
            lut = self.view.colormap.getLookupTable(nPts=512)
        self.right_item.setLookupTable(lut)
        levels = self.view.levels()
        if levels is not None:
            self.right_item.setLevels(levels)

    def _show_right(self, visible: bool) -> None:
        self._has_right = visible
        for item in (self._clip, self.right_item, self.divider, self.handle):
            item.setVisible(visible)
        if self.hint_item is not None:
            self.hint_item.setVisible(visible)
        self.left_tag.setVisible(visible and bool(self.left_tag.text))
        self.right_tag.setVisible(visible and bool(self.right_tag.text))
        if visible:
            self._place_screen_items()

    # -- divider --------------------------------------------------------------------------
    def set_labels(self, left_text: str, right_text: str, *, right_accent: bool = True) -> None:
        """Captions of the two halves (an empty text hides its tag); the right one in red by
        default."""
        self.left_tag.set_text(left_text, "light")
        self.right_tag.set_text(right_text, "accent" if right_accent else "light")
        self._show_right(self._has_right)

    def set_split(self, fraction: float) -> None:
        """Put the divider at ``fraction`` (0 … 1) of the image width, without ``split_moved``."""
        fraction = float(fraction)
        if not 0.0 <= fraction <= 1.0:
            raise ValueError(f"split fraction must lie in [0, 1], got {fraction}")
        self._fraction = fraction
        if not self._has_right:
            return
        rect = self._image_rect()
        self._silent = True
        try:
            self.divider.setValue(rect.left() + fraction * rect.width())
        finally:
            self._silent = False
        self._update_clip()

    def split(self) -> float:
        """The divider position as a fraction of the image width."""
        return self._fraction

    def clip_rect(self) -> QRectF:
        """The part of the view (axis units) where the right image is shown."""
        return self._clip.rect()

    def _on_divider_moved(self, *_args) -> None:
        if not self._has_right:
            return
        rect = self._image_rect()
        if rect.width() > 0:
            x = float(self.divider.value())
            self._fraction = min(max((x - rect.left()) / rect.width(), 0.0), 1.0)
        self._update_clip()
        if not self._silent:
            self.split_moved.emit(self._fraction)

    def _update_clip(self) -> None:
        rect = self._image_rect()
        x = float(self.divider.value())
        self._clip.setRect(QRectF(x, rect.top(), max(rect.right() - x, 0.0), rect.height()))
        self._place_screen_items()

    def _place_screen_items(self, *_args) -> None:
        """Handle, captions and hint in screen pixels of the view box."""
        if not self._has_right:
            return
        view_box = self.view.plot.vb
        x = view_box.mapFromView(QPointF(float(self.divider.value()), 0.0)).x()
        radius = SplitHandle.RADIUS_PX
        y = self.MARGIN_PX + radius
        self.handle.setPos(x, y)
        offset = radius + self.GAP_PX
        left = self.left_tag.boundingRect()
        self.left_tag.setPos(x - offset - left.width(), y - left.height() / 2)
        right = self.right_tag.boundingRect()
        self.right_tag.setPos(x + offset, y - right.height() / 2)
        if self.hint_item is not None:
            hint = self.hint_item.boundingRect()
            self.hint_item.setPos(self.MARGIN_PX,
                                  float(view_box.height()) - self.MARGIN_PX - hint.height())
