"""Side sheet and stage tile bar of the redesign (mockups 1, 4–8, 10, 11).

- :class:`SideSheet`: a card with title and close button, a scrolling body and the footer
  "Reset" (plus optional links) · "Cancel" · "Apply". It floats over the left (or right) part
  of a host widget with a drop shadow (:meth:`SideSheet.attach`) or as a floating tool window
  (:meth:`SideSheet.popout`, for the pop-out icon of a tile). It owns the preview badge
  "Preview, not applied yet" that the host places over its main view.
- :class:`TileBar`: one tile per stage with title, summary and a pop-out icon; the active tile
  is dark (ink with white text). The tiles share the width equally.

The sheet never applies or discards anything itself: it asks the host through signals. Cancel
(button, close button, Esc, closing the floating window) always succeeds, so the sheet emits
``cancel_requested`` and then closes (``closed``); Apply only emits ``apply_requested``, and the
host calls :meth:`SideSheet.dismiss` once the change is applied (it may refuse invalid input).
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from PySide6.QtCore import QCoreApplication, QEvent, QObject, QPoint, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import (QAbstractButton, QFrame, QGraphicsDropShadowEffect, QHBoxLayout,
                               QLabel, QPushButton, QScrollArea, QSizePolicy, QVBoxLayout,
                               QWidget)

from .controls import MIN_TARGET_PX, Badge, IconButton, LinkButton, qcolor
from .theme import set_kind
from .tokens import LIGHT, Tokens

__all__ = ["SideSheet", "TileBar", "StageTile"]

_SIDES = ("left", "right")


class SideSheet(QFrame):
    """A stage sheet: title row, scrolling body, footer Reset / links / Cancel / Apply.

    Parameters
    ----------
    title : str
        Shown in the title row and as the title of the floating window.
    footer_link : str, optional
        Text of an extra underlined link left in the footer (e.g. "Keep as variant" or "Save as
        profile"); it emits ``link_requested``. More links: :meth:`add_footer_link`.
    width_px : int
        Width of the sheet (mockups: 466 px, ``tokens.sheet_px``); narrower when the host is.
    show_reset : bool
        Show the "Reset" link (the Acquisition sheet replaces it by "Save as profile").
    tokens : Tokens
    parent : QWidget, optional

    Signals
    -------
    apply_requested, cancel_requested, reset_requested, link_requested, closed

    Notes
    -----
    Esc = Cancel and Ctrl+Enter = Apply anywhere in the sheet, unless the focused child uses
    the key (a ruler slider with an uncommitted drag undoes it with Esc first).
    """

    apply_requested = Signal()
    cancel_requested = Signal()
    reset_requested = Signal()
    link_requested = Signal()
    closed = Signal()

    #: Distance of the attached sheet from the edges of its host (mockups: 22 px of 2408).
    margin_px = 13
    #: Distance of the preview badge from the top right corner of its host.
    badge_margin_px = 12

    def __init__(self, title: str, *, footer_link: str | None = None,
                 width_px: int = LIGHT.sheet_px, show_reset: bool = True,
                 tokens: Tokens = LIGHT, parent: QWidget | None = None):
        if int(width_px) <= 0:
            raise ValueError(f"width_px must be > 0, got {width_px}")
        super().__init__(parent)
        self.tokens = tokens
        self.width_px = int(width_px)
        self._host: QWidget | None = None
        self._side = "left"
        self._home: tuple[QWidget, str] | None = None
        self._floating = False
        self._dismissing = False
        self._badge_host: QWidget | None = None
        self._badge_wanted = False
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setWindowTitle(title)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        header = QHBoxLayout()
        header.setContentsMargins(20, 12, 14, 8)
        self.title_label = QLabel(title, self)
        set_kind(self.title_label, "title")
        header.addWidget(self.title_label, 1)
        self.close_button = IconButton("close", tokens=tokens, parent=self)
        self.close_button.setAccessibleName(QCoreApplication.translate("SideSheet", "Close"))
        self.close_button.setToolTip(QCoreApplication.translate("SideSheet", "Close"))
        self.close_button.clicked.connect(self.cancel)
        header.addWidget(self.close_button)
        outer.addLayout(header)

        self.scroll_area = QScrollArea(self)
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll_area.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        self.scroll_area.viewport().setAutoFillBackground(False)
        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(20, 4, 20, 12)
        content_layout.setSpacing(0)
        body = QWidget(content)
        self._body_layout = QVBoxLayout(body)
        self._body_layout.setContentsMargins(0, 0, 0, 0)
        self._body_layout.setSpacing(12)
        content_layout.addWidget(body)
        content_layout.addStretch(1)
        self.scroll_area.setWidget(content)
        content.setAutoFillBackground(False)  # setWidget turned it on
        outer.addWidget(self.scroll_area, 1)

        self._footer = QHBoxLayout()
        self._footer.setContentsMargins(20, 12, 20, 14)
        self._footer.setSpacing(12)
        self.reset_button = LinkButton(QCoreApplication.translate("SideSheet", "Reset"), self)
        self.reset_button.clicked.connect(self.reset_requested)
        self.reset_button.setVisible(show_reset)
        self._footer.addWidget(self.reset_button)
        self.link_button: LinkButton | None = None
        if footer_link:
            self.link_button = self.add_footer_link(footer_link)
            self.link_button.clicked.connect(self.link_requested)
        self._footer.addStretch(1)
        self.cancel_button = QPushButton(QCoreApplication.translate("SideSheet", "Cancel"), self)
        set_kind(self.cancel_button, "secondary")
        self.cancel_button.clicked.connect(self.cancel)
        self._footer.addWidget(self.cancel_button)
        self.apply_button = QPushButton(QCoreApplication.translate("SideSheet", "Apply"), self)
        set_kind(self.apply_button, "primary")
        self.apply_button.clicked.connect(self.apply)
        self._footer.addWidget(self.apply_button)
        for button in (self.cancel_button, self.apply_button):
            button.setMinimumHeight(MIN_TARGET_PX + 8)
        self._footer_line = _Divider(tokens, self)
        outer.addWidget(self._footer_line)
        outer.addLayout(self._footer)

        self.badge_text = QCoreApplication.translate("SideSheet", "Preview, not applied yet")
        self._badge = Badge(self.badge_text, tokens=tokens, parent=self)
        self._badge.hide()
        self.resize(self.width_px, 600)

    # content --------------------------------------------------------------------------
    def title(self) -> str:
        return self.title_label.text()

    def set_title(self, title: str) -> None:
        self.title_label.setText(title)
        self.setWindowTitle(title)

    def body_layout(self) -> QVBoxLayout:
        """The layout of the body; add the rows of the sheet here (it scrolls vertically)."""
        return self._body_layout

    def add_footer_link(self, text: str) -> LinkButton:
        """Add an underlined link after the existing footer links; connect its ``clicked``."""
        link = LinkButton(text, self)
        index = self._footer.indexOf(self.link_button) if self.link_button is not None else \
            self._footer.indexOf(self.reset_button)
        self._footer.insertWidget(index + 1, link)
        return link

    # actions --------------------------------------------------------------------------
    def apply(self) -> None:
        """Ask the host to apply (the sheet stays open until the host calls :meth:`dismiss`)."""
        self.apply_requested.emit()

    def cancel(self) -> None:
        """Ask the host to discard the preview, then close the sheet."""
        self.cancel_requested.emit()
        self.dismiss()

    def dismiss(self) -> None:
        """Close the sheet (overlay or floating window), hide the badge, emit ``closed``."""
        was_shown = self.isVisible() or self._floating
        self._dismissing = True
        try:
            self._floating = False
            self._remove_overlay()
            self.hide()
        finally:
            self._dismissing = False
        self.set_badge_visible(False)
        if was_shown:
            self.closed.emit()

    # overlay and floating window ------------------------------------------------------
    def attach(self, parent: QWidget, side: str = "left") -> None:
        """Show the sheet over ``parent`` at its left (or right) edge with a drop shadow.

        The sheet follows the size of ``parent``: full height minus :attr:`margin_px` at top and
        bottom, :attr:`width_px` wide (less when ``parent`` is narrow).
        """
        if side not in _SIDES:
            raise ValueError(f"side must be one of {_SIDES}, got {side!r}")
        self._remove_overlay()
        self._floating = False
        if self.parentWidget() is not parent or self.isWindow():
            self.setParent(parent, Qt.WindowType.Widget)
        self._host, self._side = parent, side
        parent.installEventFilter(self)
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(28)
        shadow.setOffset(0, 6)
        color = QColor(qcolor("ink", self.tokens))
        color.setAlphaF(0.35)
        shadow.setColor(color)
        self.setGraphicsEffect(shadow)
        self._place()
        self.show()
        self.raise_()
        self.setFocus(Qt.FocusReason.OtherFocusReason)

    def detach(self) -> None:
        """Take the sheet off its host without a signal (it is hidden)."""
        self._remove_overlay()
        self.hide()

    def popout(self) -> None:
        """Show the same sheet as a floating tool window of the host's window."""
        if self._floating:
            self.raise_()
            return
        home = (self._host, self._side) if self._host is not None else None
        top_left = self.mapToGlobal(QPoint(0, 0))
        window = self._host.window() if self._host is not None else None
        self._remove_overlay()
        self._home = home
        size = self.size()
        self.setParent(window, Qt.WindowType.Tool)
        self.setWindowTitle(self.title())
        self.resize(size)
        self.move(top_left)
        self._floating = True
        self.show()
        self.raise_()
        self.activateWindow()

    def popin(self) -> None:
        """Back from the floating window onto the host it was attached to (else hidden)."""
        if not self._floating:
            return
        self._floating = False
        home, self._home = self._home, None
        if home is not None:
            self.attach(*home)
        else:
            self.hide()

    def is_floating(self) -> bool:
        return self._floating

    def is_attached(self) -> bool:
        return self._host is not None

    def _remove_overlay(self) -> None:
        if self._host is not None:
            self._host.removeEventFilter(self)
            self._host = None
        self.setGraphicsEffect(None)

    def _place(self) -> None:
        host = self._host
        if host is None:
            return
        m = self.margin_px
        width = min(self.width_px, max(0, host.width() - 2 * m))
        height = max(0, host.height() - 2 * m)
        x = m if self._side == "left" else host.width() - m - width
        self.setGeometry(x, m, width, height)

    # preview badge --------------------------------------------------------------------
    def badge(self) -> Badge:
        """The preview badge; put it over the main view with :meth:`place_badge`."""
        return self._badge

    def place_badge(self, host: QWidget) -> None:
        """Show the badge in the top right corner of ``host`` (it follows its size)."""
        if self._badge_host is not None:
            self._badge_host.removeEventFilter(self)
        self._badge_host = host
        self._badge.setParent(host)
        host.installEventFilter(self)
        self._place_badge()
        self._badge.setVisible(self._badge_wanted)
        self._badge.raise_()

    def set_badge_visible(self, visible: bool) -> None:
        """Show or hide the preview badge; before :meth:`place_badge` it is only remembered."""
        self._badge_wanted = bool(visible)
        if self._badge_host is not None:
            self._badge.setVisible(self._badge_wanted)
            if self._badge_wanted:
                self._place_badge()
                self._badge.raise_()

    def badge_visible(self) -> bool:
        """Whether the badge is wanted (shown once placed)."""
        return self._badge_wanted

    def _place_badge(self) -> None:
        host = self._badge_host
        if host is None:
            return
        self._badge.adjustSize()
        m = self.badge_margin_px
        self._badge.move(host.width() - m - self._badge.width(), m)

    # events ---------------------------------------------------------------------------
    def eventFilter(self, obj: QObject, event: QEvent) -> bool:  # noqa: N802 - Qt API
        if event.type() == QEvent.Type.Resize:
            if obj is self._host:
                self._place()
            if obj is self._badge_host:
                self._place_badge()
        return False

    def keyPressEvent(self, event) -> None:  # noqa: N802 - Qt API
        key = event.key()
        if key == Qt.Key.Key_Escape:
            self.cancel()
            event.accept()
            return
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and \
                event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.apply()
            event.accept()
            return
        super().keyPressEvent(event)

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt API
        if self._floating and not self._dismissing:
            event.ignore()
            self.cancel()
            return
        super().closeEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt API
        painter = QPainter(self)
        painter.fillRect(self.rect(), qcolor("surface", self.tokens))
        painter.end()

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt API
        return QSize(self.width_px, 600)


class _Divider(QWidget):
    """A 1 px line in the ``line`` token (decorative)."""

    def __init__(self, tokens: Tokens, parent: QWidget | None = None):
        super().__init__(parent)
        self.tokens = tokens
        self.setFixedHeight(1)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt API
        painter = QPainter(self)
        painter.fillRect(self.rect(), qcolor("line", self.tokens))
        painter.end()


# ---------------------------------------------------------------------------- tiles


class StageTile(QAbstractButton):
    """One tile of a :class:`TileBar`: title, summary and a pop-out button.

    The bar is its parent widget; the tile keeps no Python reference to it (rule 7).

    Signals
    -------
    popout_clicked(object)
        Key of this tile when its pop-out icon was clicked (the bar relays it).
    """

    popout_clicked = Signal(object)

    pad_px = 24

    def __init__(self, bar: TileBar, key: Any, title: str, summary: str):
        super().__init__(bar)
        self.key = key
        self.tokens = bar.tokens
        self._title = title
        self._summary = summary
        self._active = False
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.popout_button = IconButton("popout", tokens=self.tokens, parent=self)
        self.popout_button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.popout_button.clicked.connect(self._on_popout_clicked)
        self._describe()

    @property
    def bar(self) -> TileBar:
        """The :class:`TileBar` of this tile (its parent widget)."""
        return self.parentWidget()

    def _on_popout_clicked(self) -> None:
        self.popout_clicked.emit(self.key)

    def title(self) -> str:
        return self._title

    def summary(self) -> str:
        return self._summary

    def is_active(self) -> bool:
        return self._active

    def set_summary(self, summary: str) -> None:
        self._summary = summary
        self._describe()
        self.update()

    def set_active(self, active: bool) -> None:
        self._active = bool(active)
        self.popout_button.set_color("white" if self._active else "ink")
        self.update()

    def _describe(self) -> None:
        self.setAccessibleName(self._title)
        self.setAccessibleDescription(self._summary)
        self.setToolTip(self._summary)
        text = QCoreApplication.translate("TileBar", "Open {title} in a window").format(
            title=self._title)
        self.popout_button.setAccessibleName(text)
        self.popout_button.setToolTip(text)

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt API
        return QSize(200, self.tokens.stage_bar_px)

    def minimumSizeHint(self) -> QSize:  # noqa: N802 - Qt API
        return QSize(MIN_TARGET_PX * 3, self.tokens.stage_bar_px)

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt API
        side = self.popout_button.sizeHint().width()
        self.popout_button.setGeometry(self.width() - side - 14, (self.height() - side) // 2,
                                       side, side)
        super().resizeEvent(event)

    def keyPressEvent(self, event) -> None:  # noqa: N802 - Qt API
        key = event.key()
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.click()
            event.accept()
            return
        moves = {Qt.Key.Key_Left: -1, Qt.Key.Key_Right: 1, Qt.Key.Key_Home: -len(self.bar.keys()),
                 Qt.Key.Key_End: len(self.bar.keys())}
        if key in moves:
            self.bar._focus_neighbour(self.key, moves[key])
            event.accept()
            return
        super().keyPressEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt API
        t = self.tokens
        painter = QPainter(self)
        rect = QRectF(self.rect())
        if self._active:
            background, title_color, summary_color = t.ink, t.white, t.field
        else:
            hover = self.underMouse() and self.isEnabled()
            background = t.chrome_alt if hover else t.chrome
            title_color = t.ink if self.isEnabled() else t.tick
            summary_color = t.ink_muted if self.isEnabled() else t.tick
        painter.fillRect(rect, qcolor(background, t))
        painter.setPen(QPen(qcolor("line", t), 1))
        painter.drawLine(rect.topRight(), rect.bottomRight())
        painter.drawLine(rect.bottomLeft(), rect.bottomRight())
        text_width = max(0.0, self.popout_button.x() - self.pad_px - 8)
        title_font = QFont(self.font())
        title_font.setWeight(QFont.Weight.DemiBold)
        title_metrics = QFontMetricsF(title_font)
        metrics = QFontMetricsF(self.font())
        block = title_metrics.height() + 4 + metrics.height()
        top = (self.height() - block) / 2
        painter.setFont(title_font)
        painter.setPen(qcolor(title_color, t))
        painter.drawText(QRectF(self.pad_px, top, text_width, title_metrics.height()),
                         Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                         title_metrics.elidedText(self._title, Qt.TextElideMode.ElideRight,
                                                  text_width))
        painter.setFont(self.font())
        painter.setPen(qcolor(summary_color, t))
        painter.drawText(QRectF(self.pad_px, top + title_metrics.height() + 4, text_width,
                                metrics.height()),
                         Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                         metrics.elidedText(self._summary, Qt.TextElideMode.ElideRight,
                                            text_width))
        if self.hasFocus():
            painter.setPen(QPen(qcolor("accent", t), 2))
            painter.drawRect(rect.adjusted(1, 1, -2, -2))
        painter.end()


class TileBar(QWidget):
    """The stage bar: tiles with title, summary and pop-out icon, sharing the width equally.

    Parameters
    ----------
    tiles : sequence of (key, title, summary), optional
        As for :meth:`set_tiles`.

    Signals
    -------
    tile_clicked(object)
        Key of the tile clicked (mouse, Enter or Space).
    popout_clicked(object)
        Key of the tile whose pop-out icon was clicked.

    Notes
    -----
    Left / Right move the focus between tiles, Home / End to the first / last one; Tab also
    reaches the pop-out icon of each tile.
    """

    tile_clicked = Signal(object)
    popout_clicked = Signal(object)

    def __init__(self, tiles: Sequence[tuple[Any, str, str]] = (), *, tokens: Tokens = LIGHT,
                 parent: QWidget | None = None):
        super().__init__(parent)
        self.tokens = tokens
        self._tiles: dict[Any, StageTile] = {}
        self._active: Any = None
        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(0)
        self.setFixedHeight(tokens.stage_bar_px)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        if tiles:
            self.set_tiles(tiles)

    def set_tiles(self, tiles: Sequence[tuple[Any, str, str]]) -> None:
        """Replace the tiles; the active tile is kept when its key is still there."""
        keys = [key for key, _, _ in tiles]
        if len(set(keys)) != len(keys):
            raise ValueError(f"tile keys must be unique, got {keys}")
        for tile in self._tiles.values():
            self._layout.removeWidget(tile)
            tile.deleteLater()
        self._tiles = {}
        for key, title, summary in tiles:
            tile = StageTile(self, key, title, summary)
            tile.clicked.connect(self._on_tile_clicked)
            tile.popout_clicked.connect(self.popout_clicked)
            self._tiles[key] = tile
            self._layout.addWidget(tile, 1)
        active, self._active = self._active, None
        if active in self._tiles:
            self.set_active(active)

    def _on_tile_clicked(self) -> None:
        self.tile_clicked.emit(self.sender().key)

    def keys(self) -> list:
        return list(self._tiles)

    def tile(self, key: Any) -> StageTile:
        """The tile of ``key`` (``KeyError`` for an unknown key)."""
        return self._tiles[key]

    def set_summary(self, key: Any, summary: str) -> None:
        self._tiles[key].set_summary(summary)

    def set_active(self, key: Any) -> None:
        """Mark the tile of ``key`` active (dark); None: no tile."""
        if key is not None and key not in self._tiles:
            raise KeyError(key)
        self._active = key
        for k, tile in self._tiles.items():
            tile.set_active(k == key)

    def active(self) -> Any:
        return self._active

    def _focus_neighbour(self, key: Any, delta: int) -> None:
        keys = self.keys()
        index = min(len(keys) - 1, max(0, keys.index(key) + delta))
        self._tiles[keys[index]].setFocus(Qt.FocusReason.OtherFocusReason)
