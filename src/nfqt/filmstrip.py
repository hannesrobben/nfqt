"""A row of small images with captions, optionally aligned with the positions of a ruler (Q15).

:class:`Filmstrip` shows thumbnails of :class:`FilmItem` (for example images at several
distances while a value is dragged; mockup 9). Each thumbnail keeps the aspect of its image and
is drawn as stored (row 0 at the bottom, as :class:`nfqt.image.ImageView`). Real images share
one colour map and common levels (the finite minimum and maximum of all real items unless set);
complex images become hue / brightness and ``(ny, nx, 3)`` uint8 images are shown as they are.

Without positions the thumbnails are spread evenly; :meth:`Filmstrip.set_positions` centres each
one over its value on an axis drawn below (``axis_range`` mapped onto the widget width minus the
margins of that axis). Thumbnails never overlap: when the closest two centres are nearer than a
full-height thumbnail is wide, every thumbnail is drawn smaller by the same factor (aligned at
the bottom, caption right above). The selected thumbnail gets a red frame and its caption a red tag; a click
(or Enter / Space on the keyboard focus, moved with the arrow keys) emits ``clicked(key)``.
"""

from __future__ import annotations

from collections.abc import Hashable, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QFontMetricsF, QImage, QPainter, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from .image import complex_to_rgb
from .tokens import LIGHT, Tokens

__all__ = ["FilmItem", "Filmstrip"]


@dataclass(frozen=True)
class FilmItem:
    """One thumbnail: ``key`` (returned by ``clicked``), a 2-D real or complex array or an
    ``(ny, nx, 3)`` uint8 image, its caption and whether it is selected."""

    key: Hashable
    image: Any
    caption: str = ""
    selected: bool = False


class Filmstrip(QWidget):
    """Thumbnails with captions in one row; see the module notes.

    Parameters
    ----------
    parent : QWidget, optional
    tokens : Tokens
        Colours of captions, the selection frame and the focus mark.
    cmap : str or pyqtgraph.ColorMap, optional
        Colour map of real images (default grey; see :meth:`set_cmap`).

    Signals
    -------
    clicked(object)
        The key of a thumbnail that was clicked or activated with Enter / Space.
    """

    clicked = Signal(object)

    FRAME_PX = 3
    CAPTION_PAD_PX = 4
    THUMB_GAP_PX = 6

    def __init__(self, parent: QWidget | None = None, *, tokens: Tokens = LIGHT, cmap=None):
        super().__init__(parent)
        self.tokens = tokens
        self._items: list[FilmItem] = []
        self._images: list[QImage] = []
        self._positions: list[float] | None = None
        self._axis_range: tuple[float, float] | None = None
        self._margins = (0.0, 0.0)
        self._colormap = pg.ColorMap([0.0, 1.0], [(0, 0, 0), (255, 255, 255)])
        self._levels_fixed: tuple[float, float] | None = None
        self.levels: tuple[float, float] | None = None
        self._current = 0
        self.setFocusPolicy(Qt.StrongFocus)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        if cmap is not None:
            self.set_cmap(cmap)

    # -- content --------------------------------------------------------------------------
    def set_items(self, items: Sequence[FilmItem]) -> None:
        """Replace the thumbnails (positions set before are dropped)."""
        items = list(items)
        for item in items:
            ndim = np.ndim(item.image)
            shape = np.shape(item.image)
            if not (ndim == 2 or (ndim == 3 and shape[2] == 3)):
                raise ValueError(f"film item {item.key!r}: need a 2-D or (ny, nx, 3) image, got "
                                 f"shape {shape}")
        self._items = items
        self._positions = None
        self._axis_range = None
        selected = [i for i, item in enumerate(items) if item.selected]
        self._current = selected[0] if selected else 0
        self._render()

    def items(self) -> list[FilmItem]:
        """The thumbnails in their order."""
        return list(self._items)

    def set_positions(self, values: Sequence[float], axis_range: tuple[float, float], *,
                      margins_px: tuple[float, float] = (0.0, 0.0)) -> None:
        """Centre thumbnail ``i`` over ``values[i]`` on an axis spanning ``axis_range``.

        ``margins_px`` are the pixels left and right of the axis within this widget's width, so
        the thumbnails line up with a ruler of the same width drawn below.
        """
        values = [float(v) for v in values]
        if len(values) != len(self._items):
            raise ValueError(f"need one position per item ({len(self._items)}), got "
                             f"{len(values)}")
        low, high = float(axis_range[0]), float(axis_range[1])
        if not high > low:
            raise ValueError(f"axis_range needs high > low, got {axis_range!r}")
        self._positions = values
        self._axis_range = (low, high)
        self._margins = (float(margins_px[0]), float(margins_px[1]))
        self.update()

    def set_cmap(self, cmap) -> None:
        """Colour map of real images: a ``pg.ColorMap``, ``"gray"`` or a matplotlib name."""
        if isinstance(cmap, pg.ColorMap):
            self._colormap = cmap
        elif cmap == "gray":
            self._colormap = pg.ColorMap([0.0, 1.0], [(0, 0, 0), (255, 255, 255)])
        else:
            self._colormap = pg.colormap.get(cmap, source="matplotlib")
        self._render()

    def set_levels(self, levels: tuple[float, float] | None) -> None:
        """Common levels of the real images (None: their finite minimum and maximum)."""
        if levels is not None and not float(levels[1]) > float(levels[0]):
            raise ValueError(f"levels need high > low, got {levels!r}")
        self._levels_fixed = None if levels is None else (float(levels[0]), float(levels[1]))
        self._render()

    def _render(self) -> None:
        """Turn the items into images (colour map, common levels)."""
        reals = [np.asarray(item.image, dtype=float) for item in self._items
                 if np.ndim(item.image) == 2 and not np.iscomplexobj(item.image)]
        levels = self._levels_fixed
        if levels is None and reals:
            finite = np.concatenate([r[np.isfinite(r)] for r in reals])
            if finite.size:
                low, high = float(finite.min()), float(finite.max())
                levels = (low, high if high > low else low + 1.0)
        self.levels = levels
        lut = self._colormap.getLookupTable(nPts=256, alpha=False)
        self._images = [self._to_qimage(item.image, levels, lut) for item in self._items]
        self.update()

    @staticmethod
    def _to_qimage(image, levels, lut) -> QImage:
        array = np.asarray(image)
        if np.iscomplexobj(array):
            array = complex_to_rgb(array)
        if array.ndim == 2:
            low, high = levels if levels is not None else (0.0, 1.0)
            scaled = (array.astype(float) - low) / (high - low)
            index = np.clip(np.nan_to_num(scaled, nan=0.0) * 255.0 + 0.5, 0, 255).astype(np.uint8)
            array = lut[index][..., :3]
        rgb = np.ascontiguousarray(np.flipud(array.astype(np.uint8)))  # row 0 at the bottom
        ny, nx = rgb.shape[:2]
        return QImage(rgb.data, nx, ny, 3 * nx, QImage.Format_RGB888).copy()

    # -- geometry -------------------------------------------------------------------------
    def _caption_height(self) -> float:
        return QFontMetricsF(self.font()).height() + 2 * self.CAPTION_PAD_PX

    def item_rect(self, key: Hashable) -> QRect:
        """The rectangle of the thumbnail of ``key`` in widget pixels (``KeyError`` if unknown)."""
        for index, item in enumerate(self._items):
            if item.key == key:
                return self._rect(index)
        raise KeyError(f"no film item {key!r}")

    def _centres(self) -> list[float]:
        """Horizontal centre of every thumbnail in widget pixels."""
        n = len(self._items)
        if self._positions is not None and self._axis_range is not None:
            low, high = self._axis_range
            left, right = self._margins
            span = self.width() - left - right
            return [left + (v - low) / (high - low) * span for v in self._positions]
        slot = self.width() / n
        return [(i + 0.5) * slot for i in range(n)]

    def _rect(self, index: int) -> QRect:
        """Thumbnail ``index``: full height unless that would make neighbours overlap; then
        every thumbnail is narrowed to the smallest centre spacing (same scale for all, aspect
        kept, aligned at the bottom)."""
        top = self._caption_height() + self.FRAME_PX
        full = max(self.height() - top - self.FRAME_PX, 1.0)
        centres = self._centres()
        spacing = min((abs(b - a) for a, b in zip(sorted(centres), sorted(centres)[1:])),
                      default=float(self.width()))
        limit = max(spacing - self.THUMB_GAP_PX - 2 * self.FRAME_PX, 1.0)
        widest = max(image.width() / max(image.height(), 1) for image in self._images)
        scale = min(full, limit / widest)  # pixels per unit of image height
        image = self._images[index]
        height = scale
        width = scale * image.width() / max(image.height(), 1)
        return QRectF(centres[index] - width / 2, top + full - height, width, height).toRect()

    def key_at(self, x: float, y: float) -> Hashable | None:
        """The key of the topmost thumbnail at widget pixel ``(x, y)`` (None: none)."""
        for index in reversed(self._paint_order()):
            if self._rect(index).contains(int(x), int(y)):
                return self._items[index].key
        return None

    def _paint_order(self) -> list[int]:
        plain = [i for i, item in enumerate(self._items) if not item.selected]
        return plain + [i for i, item in enumerate(self._items) if item.selected]

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt API
        return QSize(400, int(self._caption_height() + 2 * self.FRAME_PX + 64))

    # -- painting and input ---------------------------------------------------------------
    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt API
        if not self._items:
            return
        painter = QPainter(self)
        metrics = QFontMetricsF(self.font())
        accent = pg.mkColor(self.tokens.accent)
        for index in self._paint_order():
            item = self._items[index]
            rect = self._rect(index)
            if item.selected:
                painter.fillRect(rect.adjusted(-self.FRAME_PX, -self.FRAME_PX, self.FRAME_PX,
                                               self.FRAME_PX), accent)
            painter.drawImage(rect, self._images[index])
            if index == self._current and self.hasFocus():
                pen = QPen(pg.mkColor(self.tokens.ink), 1, Qt.DashLine)
                painter.setPen(pen)
                painter.drawRect(rect.adjusted(-self.FRAME_PX - 1, -self.FRAME_PX - 1,
                                               self.FRAME_PX, self.FRAME_PX))
            if item.caption:
                width = metrics.horizontalAdvance(item.caption) + 4 * self.CAPTION_PAD_PX
                caption_top = rect.top() - self.FRAME_PX - self._caption_height()
                box = QRectF(rect.center().x() - width / 2, caption_top, width,
                             self._caption_height())
                if item.selected:
                    painter.fillRect(box, accent)
                    painter.setPen(pg.mkColor(self.tokens.white))
                else:
                    painter.setPen(pg.mkColor(self.tokens.ink_muted))
                painter.drawText(box, Qt.AlignCenter, item.caption)
        painter.end()

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt API
        if event.button() != Qt.LeftButton:
            super().mousePressEvent(event)
            return
        position = event.position()
        key = self.key_at(position.x(), position.y())
        if key is None:
            super().mousePressEvent(event)
            return
        self._current = next(i for i, item in enumerate(self._items) if item.key == key)
        event.accept()
        self.update()
        self.clicked.emit(key)

    def keyPressEvent(self, event) -> None:  # noqa: N802 - Qt API
        if not self._items:
            super().keyPressEvent(event)
            return
        key = event.key()
        if key in (Qt.Key_Left, Qt.Key_Right):
            step = -1 if key == Qt.Key_Left else 1
            self._current = min(max(self._current + step, 0), len(self._items) - 1)
            self.update()
        elif key in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.clicked.emit(self._items[self._current].key)
        else:
            super().keyPressEvent(event)
