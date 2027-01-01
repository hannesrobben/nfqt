"""Command palette: find a parameter, change it in place or open its dialog (mockup 3).

:class:`CommandPalette` covers its parent window with the scrim and shows a panel with a search
line, one row per match and two hints at the bottom. What matches and what an entry shows come
from a :class:`PaletteProvider` (the GUI's parameter registry: translated label, English source
label, synonyms), so the palette holds no domain knowledge:

- a row shows the title with the matched part highlighted, the stage and section below it, the
  value, a pin button and "Open dialog";
- the current row (white) also shows the inline editor of its entry, if it has one;
- Up / Down select a row, Enter opens the dialog of the current row (``open_requested``), Esc
  closes; a click on the scrim or the × closes as well.
"""

from __future__ import annotations

import html
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

from PySide6.QtCore import QCoreApplication, QEvent, QObject, QSize, Qt, Signal
from PySide6.QtGui import QFont, QPainter
from PySide6.QtWidgets import (QApplication, QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QPushButton, QScrollArea, QVBoxLayout, QWidget)
from shiboken6 import isValid

from .controls import MIN_TARGET_PX, IconButton, PinButton, paint_glyph, qcolor
from .theme import set_kind
from .tokens import LIGHT, Tokens

__all__ = ["PaletteEntry", "PaletteProvider", "CommandPalette", "PaletteRow", "highlight_html"]


@dataclass(frozen=True)
class PaletteEntry:
    """One search result.

    Attributes
    ----------
    key : object
        Passed back in ``open_requested`` and to :meth:`PaletteProvider.set_pinned`.
    title : str
        Shown label (already translated).
    subtitle : str
        Where the entry lives, e.g. "Spectrum, window shape Tukey".
    value_text : str
        The current value as text ("0,18").
    pinned : bool
        State of the pin button.
    editor_factory : callable, optional
        ``() -> QWidget``: builds the inline editor shown while the entry is the current row
        (the palette owns and deletes it).
    match_ranges : tuple of (start, length)
        Parts of ``title`` to highlight; empty: every case-insensitive occurrence of the query.
    """

    key: Any
    title: str
    subtitle: str
    value_text: str
    pinned: bool
    editor_factory: Callable[[], QWidget] | None = None
    match_ranges: tuple[tuple[int, int], ...] = ()


@runtime_checkable
class PaletteProvider(Protocol):
    """What the palette asks of the GUI."""

    def search(self, text: str) -> Sequence[PaletteEntry]:
        """Entries matching ``text`` in the order to show (``""``: what to show at first)."""

    def set_pinned(self, key: Any, pinned: bool) -> None:
        """Pin or unpin the entry ``key``."""


def highlight_html(title: str, query: str, match_ranges: Sequence[tuple[int, int]],
                   color: str) -> str:
    """``title`` as escaped HTML with the matched parts on a ``color`` background.

    ``match_ranges`` are ``(start, length)`` in ``title``; when empty, every case-insensitive
    occurrence of ``query`` is highlighted.
    """
    ranges = [(int(s), int(n)) for s, n in match_ranges if n > 0]
    if not ranges and query:
        lower, needle = title.lower(), query.lower()
        start = lower.find(needle)
        while start >= 0:
            ranges.append((start, len(needle)))
            start = lower.find(needle, start + len(needle))
    marked = [False] * len(title)
    for start, length in ranges:
        for i in range(max(0, start), min(len(title), start + length)):
            marked[i] = True
    parts, i = [], 0
    while i < len(title):
        j = i
        while j < len(title) and marked[j] == marked[i]:
            j += 1
        text = html.escape(title[i:j], quote=False)
        parts.append(f'<span style="background-color:{color};">{text}</span>' if marked[i]
                     else text)
        i = j
    return "".join(parts)


class _Divider(QWidget):
    def __init__(self, tokens: Tokens, parent: QWidget | None = None):
        super().__init__(parent)
        self.tokens = tokens
        self.setFixedHeight(1)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt API
        painter = QPainter(self)
        painter.fillRect(self.rect(), qcolor("line", self.tokens))
        painter.end()


class _SearchGlyph(QWidget):
    def __init__(self, tokens: Tokens, parent: QWidget | None = None):
        super().__init__(parent)
        self.tokens = tokens
        self.setFixedSize(MIN_TARGET_PX, MIN_TARGET_PX)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt API
        painter = QPainter(self)
        paint_glyph(painter, self.rect().toRectF(), "search", qcolor("ink", self.tokens), 1.8)
        painter.end()


class PaletteRow(QFrame):
    """One result row: title, subtitle, value, pin, "Open dialog" and the inline editor slot.

    The row keeps no Python reference to its palette (rule 7); it reports through signals that
    the palette connects.

    Signals
    -------
    pin_toggled(object, bool)
        ``(key, pinned)`` when the pin button was toggled.
    open_clicked(object)
        Key of the entry when "Open dialog" was clicked.
    pressed(object)
        Key of the entry when the row was clicked.
    """

    pin_toggled = Signal(object, bool)
    open_clicked = Signal(object)
    pressed = Signal(object)

    def __init__(self, palette: CommandPalette, entry: PaletteEntry, query: str):
        super().__init__(palette.results)
        self.entry = entry
        self.tokens = palette.tokens
        self.current = False
        self.editor: QWidget | None = None
        t = self.tokens
        grid = QGridLayout(self)
        grid.setContentsMargins(28, 10, 28, 10)
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(2)
        self.title_label = QLabel(self)
        self.title_label.setTextFormat(Qt.TextFormat.RichText)
        self.title_label.setText(highlight_html(entry.title, query, entry.match_ranges,
                                                t.accent_highlight))
        font = QFont(self.title_label.font())
        font.setPointSizeF(t.font_title_pt - 1)
        font.setWeight(QFont.Weight.Medium)
        self.title_label.setFont(font)
        self.title_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.subtitle_label = QLabel(entry.subtitle, self)
        set_kind(self.subtitle_label, "muted")
        self.subtitle_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.value_label = QLabel(entry.value_text, self)
        self.value_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.pin_button = PinButton(tokens=t, parent=self)
        self.pin_button.setChecked(entry.pinned)
        self.pin_button.toggled.connect(self._on_pin_toggled)
        self.open_button = QPushButton(
            QCoreApplication.translate("CommandPalette", "Open dialog"), self)
        set_kind(self.open_button, "secondary")
        self.open_button.setMinimumHeight(MIN_TARGET_PX + 8)
        self.open_button.clicked.connect(self._on_open_clicked)
        grid.addWidget(self.title_label, 0, 0)
        grid.addWidget(self.subtitle_label, 1, 0)
        grid.addWidget(self.value_label, 0, 1, 2, 1)
        grid.addWidget(self.pin_button, 0, 2, 2, 1, Qt.AlignmentFlag.AlignVCenter)
        grid.addWidget(self.open_button, 0, 3, 2, 1, Qt.AlignmentFlag.AlignVCenter)
        grid.setColumnStretch(0, 1)
        self._grid = grid
        self.setAccessibleName(entry.title)
        self.set_value_text(entry.value_text)

    def _on_pin_toggled(self, pinned: bool) -> None:
        self.pin_toggled.emit(self.entry.key, bool(pinned))

    def _on_open_clicked(self) -> None:
        self.open_clicked.emit(self.entry.key)

    def set_value_text(self, text: str) -> None:
        """Show ``text`` as the value (and in the accessible description)."""
        self.value_label.setText(text)
        self.setAccessibleDescription(f"{self.entry.subtitle}, {text}")

    def set_current(self, current: bool) -> None:
        """Mark the row current and show (or delete) its inline editor."""
        self.current = bool(current)
        if self.current and self.editor is None and self.entry.editor_factory is not None:
            self.editor = self.entry.editor_factory()
            self.editor.setParent(self)
            self._grid.addWidget(self.editor, 2, 0, 1, 4)
            self.editor.show()
        elif not self.current and self.editor is not None:
            self._grid.removeWidget(self.editor)
            self.editor.hide()
            self.editor.deleteLater()
            self.editor = None
        self.update()

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt API
        if event.button() == Qt.MouseButton.LeftButton:
            self.pressed.emit(self.entry.key)
            event.accept()
            return
        super().mousePressEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt API
        painter = QPainter(self)
        painter.fillRect(self.rect(), qcolor("white" if self.current else "surface",
                                             self.tokens))
        painter.end()


class _Panel(QFrame):
    def __init__(self, tokens: Tokens, parent: QWidget):
        super().__init__(parent)
        self.tokens = tokens

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt API
        painter = QPainter(self)
        painter.fillRect(self.rect(), qcolor("surface", self.tokens))
        painter.end()

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt API
        event.accept()  # a click inside the panel never reaches the scrim


class CommandPalette(QWidget):
    """The command palette over ``parent`` (mockup 3).

    Parameters
    ----------
    provider : PaletteProvider
    parent : QWidget
        The window (or its central widget) the palette covers; required.
    width_px : int
        Width of the panel (mockup: 720 px), never wider than the parent minus 48 px.
    top_px : int
        Distance of the panel from the top of the parent (mockup: 96 px).

    Signals
    -------
    open_requested(object)
        Key of the entry whose dialog to open (Enter or "Open dialog"); the palette closes
        first.
    closed
        The palette was closed (Esc, ×, a click on the scrim, or before ``open_requested``).

    Notes
    -----
    The palette searches on every change of the text (the provider must answer fast). Enter in
    an inline editor stays with the editor; Tab cycles inside the palette.
    """

    open_requested = Signal(object)
    closed = Signal()

    def __init__(self, provider: PaletteProvider, parent: QWidget | None, *,
                 width_px: int = 720, top_px: int = 96, tokens: Tokens = LIGHT):
        if parent is None:
            raise ValueError("the command palette needs a parent window to cover")
        super().__init__(parent)
        self.provider = provider
        self.tokens = tokens
        self.width_px = int(width_px)
        self.top_px = int(top_px)
        self._rows: dict[Any, PaletteRow] = {}
        self._current: Any = None
        self._query = ""
        self._focus_before: QWidget | None = None
        self.hide()
        t = tokens

        self.panel = _Panel(tokens, self)
        outer = QVBoxLayout(self.panel)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self._search_row = QWidget(self.panel)
        search = QHBoxLayout(self._search_row)
        search.setContentsMargins(28, 14, 28, 14)
        search.setSpacing(14)
        search.addWidget(_SearchGlyph(tokens, self._search_row))
        self.search_edit = QLineEdit(self._search_row)
        self.search_edit.setPlaceholderText(
            QCoreApplication.translate("CommandPalette", "Find parameter"))
        self.search_edit.setAccessibleName(
            QCoreApplication.translate("CommandPalette", "Find parameter"))
        self.search_edit.setStyleSheet(f"QLineEdit {{ border: none; background: transparent; "
                                       f"padding: 0px; color: {t.ink}; }}")
        font = QFont(self.search_edit.font())
        font.setPointSizeF(t.font_title_pt + 2)
        self.search_edit.setFont(font)
        self.search_edit.textChanged.connect(self._on_text_changed)
        search.addWidget(self.search_edit, 1)
        self.close_button = IconButton("close", tokens=tokens, parent=self._search_row)
        self.close_button.setAccessibleName(QCoreApplication.translate("CommandPalette", "Close"))
        self.close_button.setToolTip(QCoreApplication.translate("CommandPalette", "Close"))
        self.close_button.clicked.connect(self.dismiss)
        search.addWidget(self.close_button)
        outer.addWidget(self._search_row)
        outer.addWidget(_Divider(tokens, self.panel))

        self.scroll_area = QScrollArea(self.panel)
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll_area.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        self.scroll_area.viewport().setAutoFillBackground(False)
        self.results = QWidget()
        self._results_layout = QVBoxLayout(self.results)
        self._results_layout.setContentsMargins(0, 8, 0, 8)
        self._results_layout.setSpacing(0)
        self.empty_label = QLabel(QCoreApplication.translate("CommandPalette", "No matches"),
                                  self.results)
        set_kind(self.empty_label, "muted")
        self.empty_label.setContentsMargins(28, 10, 28, 10)
        self.empty_label.hide()
        self._results_layout.addWidget(self.empty_label)
        self._results_layout.addStretch(1)
        self.scroll_area.setWidget(self.results)
        self.results.setAutoFillBackground(False)  # setWidget turned it on
        outer.addWidget(self.scroll_area, 1)
        outer.addWidget(_Divider(tokens, self.panel))

        self._footer = QWidget(self.panel)
        footer = QHBoxLayout(self._footer)
        footer.setContentsMargins(28, 12, 28, 14)
        self.hint_left = QLabel(
            QCoreApplication.translate("CommandPalette", "Values can be changed here directly"),
            self._footer)
        self.hint_right = QLabel(
            QCoreApplication.translate("CommandPalette", "Enter opens the dialog"), self._footer)
        for hint in (self.hint_left, self.hint_right):
            set_kind(hint, "muted")
        footer.addWidget(self.hint_left)
        footer.addStretch(1)
        footer.addWidget(self.hint_right)
        outer.addWidget(self._footer)

        parent.installEventFilter(self)

    # API ------------------------------------------------------------------------------
    def open_with(self, text: str = "") -> None:
        """Show the palette over its parent with ``text`` in the search line.

        The widget that had the focus gets it back when the palette closes.
        """
        if not self.isVisible():
            focus = QApplication.focusWidget()
            self._focus_before = (focus if focus is not None and not self.isAncestorOf(focus)
                                  else None)
        self.setGeometry(self.parentWidget().rect())
        self.show()
        self.raise_()
        if self.search_edit.text() == text:
            self._search(text)
        else:
            self.search_edit.setText(text)
        self.search_edit.setFocus(Qt.FocusReason.OtherFocusReason)
        self.search_edit.end(False)

    def dismiss(self) -> None:
        """Close the palette (emits ``closed`` when it was open)."""
        if not self.isVisible():
            return
        self.hide()
        self._clear_rows()
        focus, self._focus_before = self._focus_before, None
        if focus is not None and isValid(focus) and focus.isVisible():
            focus.setFocus(Qt.FocusReason.PopupFocusReason)
        self.closed.emit()

    def refresh(self) -> None:
        """Search again with the current text, keeping the current row.

        The rows (and an open inline editor) are built anew; to show a changed value while the
        user works in an inline editor use :meth:`set_value_text`.
        """
        self._search(self.search_edit.text(), keep=self._current)

    def search_text(self) -> str:
        """Text of the search line."""
        return self.search_edit.text()

    def set_value_text(self, key: Any, text: str) -> None:
        """Show ``text`` as the value of the row ``key`` without rebuilding it.

        For a host that applies an inline edit: the editor keeps its state and the focus.
        ``KeyError`` when the row is not shown.
        """
        self._rows[key].set_value_text(text)

    def keys(self) -> list:
        """Keys of the shown rows, in order."""
        return list(self._rows)

    def row(self, key: Any) -> PaletteRow:
        """The row of ``key`` (``KeyError`` when it is not shown)."""
        return self._rows[key]

    def current(self) -> Any:
        """Key of the current row, None without results."""
        return self._current

    def set_current(self, key: Any) -> None:
        """Make the row of ``key`` current (its inline editor appears)."""
        if key not in self._rows:
            raise KeyError(key)
        self._current = key
        for k, row in self._rows.items():
            row.set_current(k == key)
        self._layout_panel()
        self.scroll_area.ensureWidgetVisible(self._rows[key])

    def footer_hints(self) -> tuple[str, str]:
        """The two hints at the bottom (left, right)."""
        return self.hint_left.text(), self.hint_right.text()

    # internals ------------------------------------------------------------------------
    def _clear_rows(self) -> None:
        for row in self._rows.values():
            self._results_layout.removeWidget(row)
            row.hide()
            row.deleteLater()
        self._rows = {}
        self._current = None

    def _search(self, text: str, keep: Any = None) -> None:
        self._query = text
        entries = list(self.provider.search(text))
        self._clear_rows()
        for entry in entries:
            if entry.key in self._rows:
                raise ValueError(f"the provider returned the key {entry.key!r} twice")
            row = PaletteRow(self, entry, text)
            row.pin_toggled.connect(self._on_pin_toggled)
            row.open_clicked.connect(self._open)
            row.pressed.connect(self.set_current)
            self._results_layout.insertWidget(self._results_layout.count() - 1, row)
            row.show()  # the layout would only show it from the event loop
            self._rows[entry.key] = row
        self.empty_label.setVisible(not entries)
        if entries:
            self.set_current(keep if keep in self._rows else entries[0].key)
        else:
            self._layout_panel()

    def _move(self, delta: int) -> None:
        keys = self.keys()
        if not keys:
            return
        index = keys.index(self._current) if self._current in keys else 0
        self.set_current(keys[min(len(keys) - 1, max(0, index + delta))])

    def _on_text_changed(self, text: str) -> None:
        self._search(text)

    def _on_pin_toggled(self, key: Any, pinned: bool) -> None:
        self.provider.set_pinned(key, pinned)

    def _open(self, key: Any) -> None:
        self.dismiss()
        self.open_requested.emit(key)

    def _layout_panel(self) -> None:
        parent = self.parentWidget()
        if parent is None:
            return
        width = max(0, min(self.width_px, parent.width() - 48))
        content = sum(row.sizeHint().height() for row in self._rows.values())
        if not self._rows:
            content = self.empty_label.sizeHint().height()
        margins = self._results_layout.contentsMargins()
        height = (self._search_row.sizeHint().height() + 1 + content + margins.top()
                  + margins.bottom() + 1 + self._footer.sizeHint().height())
        top = min(self.top_px, max(0, parent.height() // 10))
        height = max(0, min(height, parent.height() - top - 24))
        self.panel.setGeometry((self.width() - width) // 2, top, width, height)

    def _in_editor(self) -> bool:
        row = self._rows.get(self._current)
        focus = QApplication.focusWidget()
        return (row is not None and row.editor is not None and focus is not None
                and (focus is row.editor or row.editor.isAncestorOf(focus)))

    # events ---------------------------------------------------------------------------
    def keyPressEvent(self, event) -> None:  # noqa: N802 - Qt API
        key = event.key()
        if key == Qt.Key.Key_Escape:
            self.dismiss()
        elif key in (Qt.Key.Key_Up, Qt.Key.Key_Down, Qt.Key.Key_Return, Qt.Key.Key_Enter) \
                and self._in_editor():
            pass  # the editor did not use the key; it never moves the row or opens
        elif key == Qt.Key.Key_Up:
            self._move(-1)
        elif key == Qt.Key.Key_Down:
            self._move(1)
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if self._current is not None:
                self._open(self._current)
        else:
            super().keyPressEvent(event)
            return
        event.accept()

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt API
        if not self.panel.geometry().contains(event.position().toPoint()):
            self.dismiss()
        event.accept()

    def wheelEvent(self, event) -> None:  # noqa: N802 - Qt API
        event.accept()  # the window below does not scroll while the palette is open

    def focusNextPrevChild(self, next: bool) -> bool:  # noqa: N802, A002 - Qt API
        """Tab cycles inside the palette."""
        moved = super().focusNextPrevChild(next)
        focus = QApplication.focusWidget()
        if focus is None or not self.isAncestorOf(focus):
            self.search_edit.setFocus(Qt.FocusReason.TabFocusReason)
            return True
        return moved

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:  # noqa: N802 - Qt API
        if obj is self.parentWidget() and event.type() == QEvent.Type.Resize:
            self.setGeometry(self.parentWidget().rect())
        return False

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt API
        self._layout_panel()
        super().resizeEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt API
        painter = QPainter(self)
        painter.fillRect(self.rect(), qcolor("scrim", self.tokens))
        painter.end()

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt API
        parent = self.parentWidget()
        return parent.size() if parent is not None else QSize(self.width_px, 400)

