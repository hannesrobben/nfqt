"""Dock helpers: a log dock fed by ``logging``, and floating / full-screen docks.

:class:`LogDock` shows log records of the Python ``logging`` system in a read-only text pane. The
handler only emits a Qt signal, so records logged in worker threads are appended in the GUI
thread. Tracebacks are shown in full in the log; message boxes show only the short text (colleague
weakness W3: never lose a traceback).

Adapted from Albameasure (log field, detachable camera window) and ConfocalStudio ("detach")
(colleague, used with permission).
"""

from __future__ import annotations

import logging
from collections import deque

from PySide6.QtCore import QT_TRANSLATE_NOOP, QCoreApplication, QObject, Qt, Signal
from PySide6.QtGui import QAction, QGuiApplication, QTextCursor
from PySide6.QtWidgets import (QComboBox, QDockWidget, QFrame, QHBoxLayout, QMainWindow,
                               QPlainTextEdit, QPushButton, QScrollArea, QStyle, QVBoxLayout,
                               QWidget)

__all__ = ["QtLogHandler", "LogDock", "make_dock", "add_full_screen_action", "fit_to_screen"]

_FORMAT = "%(asctime)s %(levelname)-7s %(name)s: %(message)s"


class _Emitter(QObject):
    record = Signal(str, int)


class QtLogHandler(logging.Handler):
    """``logging.Handler`` that re-emits formatted records as a Qt signal (thread-safe)."""

    def __init__(self, level: int = logging.INFO):
        super().__init__(level)
        self.emitter = _Emitter()
        self.setFormatter(logging.Formatter(_FORMAT, "%H:%M:%S"))

    def emit(self, record: logging.LogRecord) -> None:  # noqa: D401 - logging API
        """Format the record and emit it."""
        try:
            self.emitter.record.emit(self.format(record), record.levelno)
        except Exception:  # noqa: BLE001 - logging must never raise
            self.handleError(record)


class LogDock(QDockWidget):
    """Read-only log pane in a dock, attached to a logger.

    A row above the pane offers a level filter (all records the handler receives, warnings and
    errors, errors only) and "Copy all" (the shown lines to the clipboard). The pane never gets
    smaller than :attr:`MIN_LINES` text lines; :meth:`start_height` is the height of
    :attr:`START_LINES` lines, which :class:`nfqt.app.AppWindow` gives the dock on a first start
    (Q8: a bottom dock without a minimum was squeezed to two lines by the central widget).

    Parameters
    ----------
    logger : logging.Logger or str or None
        Logger to attach to (default: the root logger).
    level : int
        Minimum level the handler receives.
    max_lines : int
        Older records are dropped above this count.
    title : str, optional
        Dock title (default: "Log", translated).
    """

    # The pane never gets smaller than this many text lines.
    MIN_LINES = 5
    # Height in text lines on a first start (no stored layout).
    START_LINES = 8
    # Entries of the level filter: (label, minimum level shown). The labels are English source
    # texts, marked for lupdate and translated in the context "LogDock" when shown (Q11).
    FILTERS = ((QT_TRANSLATE_NOOP("LogDock", "All"), logging.NOTSET),
               (QT_TRANSLATE_NOOP("LogDock", "Warnings and errors"), logging.WARNING),
               (QT_TRANSLATE_NOOP("LogDock", "Errors"), logging.ERROR))

    def __init__(self, parent: QWidget | None = None, *, logger: logging.Logger | str | None = None,
                 level: int = logging.INFO, max_lines: int = 5000, title: str | None = None):
        super().__init__(QCoreApplication.translate("LogDock", "Log") if title is None else title,
                         parent)
        self.setObjectName("log_dock")
        self._records: deque[tuple[str, int]] = deque(maxlen=int(max_lines))
        self._shown_level = logging.NOTSET
        body = QWidget(self)
        self.filter_box = QComboBox(body)
        for label, _level in self.FILTERS:
            self.filter_box.addItem(QCoreApplication.translate("LogDock", label))
        self.filter_box.setToolTip(self.tr("Which records the log shows"))
        self.copy_button = QPushButton(self.tr("Copy all"), body)
        self.copy_button.setToolTip(self.tr("Copy the shown lines to the clipboard"))
        self.text = QPlainTextEdit(body)
        self.text.setReadOnly(True)
        self.text.setMaximumBlockCount(int(max_lines))
        self.text.setMinimumHeight(self._lines_height(self.MIN_LINES))
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.filter_box)
        row.addStretch(1)
        row.addWidget(self.copy_button)
        layout = QVBoxLayout(body)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.setSpacing(2)
        layout.addLayout(row)
        layout.addWidget(self.text, 1)
        self.setWidget(body)
        self.filter_box.currentIndexChanged.connect(self._filter_changed)
        self.copy_button.clicked.connect(self.copy_all)
        self.handler = QtLogHandler(level)
        self.handler.emitter.record.connect(self._append)
        self._logger = logger if isinstance(logger, logging.Logger) else logging.getLogger(logger)
        self._logger.addHandler(self.handler)
        if self._logger.level == logging.NOTSET or self._logger.level > level:
            self._logger.setLevel(level)

    def _lines_height(self, n_lines: int) -> int:
        """Height in px of the text pane showing ``n_lines`` lines (font metrics, frame)."""
        metrics = self.text.fontMetrics()
        frame = 2 * self.text.frameWidth() + int(2 * self.text.document().documentMargin())
        return n_lines * metrics.lineSpacing() + frame

    def start_height(self, n_lines: int | None = None) -> int:
        """Height in px of the whole dock showing ``n_lines`` lines (default :attr:`START_LINES`).

        Title bar and filter row are measured on the shown dock; before it is shown they are
        estimated from the style and the size hints.
        """
        lines = self.START_LINES if n_lines is None else int(n_lines)
        if self.isVisible() and self.text.height() > 0:
            chrome = self.height() - self.text.height()
        else:
            row = self.filter_box.sizeHint().height()
            title = self.style().pixelMetric(QStyle.PM_TitleBarHeight)
            chrome = row + title + 8
        return self._lines_height(lines) + max(chrome, 0)

    def _append(self, text: str, levelno: int) -> None:
        if levelno >= logging.ERROR:
            text = f"⚠ {text}"
        self._records.append((text, levelno))
        if levelno >= self._shown_level:
            self.text.appendPlainText(text)

    def _filter_changed(self, index: int) -> None:
        self.set_filter_level(self.FILTERS[index][1])

    def set_filter_level(self, level: int) -> None:
        """Show only records of at least ``level`` (``logging.NOTSET``: all)."""
        self._shown_level = int(level)
        levels = [lv for _label, lv in self.FILTERS]
        if self._shown_level in levels and self.filter_box.currentIndex() != levels.index(level):
            self.filter_box.setCurrentIndex(levels.index(level))
        self.text.setPlainText("\n".join(t for t, lv in self._records if lv >= self._shown_level))
        self.text.moveCursor(QTextCursor.End)

    def copy_all(self) -> str:
        """Copy the shown lines to the clipboard and return them."""
        text = self.text.toPlainText()
        QGuiApplication.clipboard().setText(text)
        return text

    def lines(self) -> list[str]:
        """The shown lines (for tests)."""
        return self.text.toPlainText().splitlines()

    def detach(self) -> None:
        """Remove the handler from the logger (call before deleting the dock)."""
        self._logger.removeHandler(self.handler)


def make_dock(window: QMainWindow, widget: QWidget, title: str, object_name: str,
              area: Qt.DockWidgetArea = Qt.RightDockWidgetArea, *, floatable: bool = True,
              scroll: bool = False) -> QDockWidget:
    """Put ``widget`` into a named dock of ``window`` (the name makes ``saveState`` work).

    With ``scroll=True`` the widget sits in a frameless, resizable ``QScrollArea``: the dock
    can then be made smaller than the widget's minimum size (scroll bars appear), so a panel
    with many controls never forces the window to grow beyond the screen (Q5). The panel
    itself stays reachable as ``dock.widget().widget()``.
    """
    dock = QDockWidget(title, window)
    dock.setObjectName(object_name)
    if scroll:
        area_widget = QScrollArea(dock)
        area_widget.setObjectName(f"{object_name}_scroll")
        area_widget.setWidgetResizable(True)
        area_widget.setFrameShape(QFrame.NoFrame)
        area_widget.setWidget(widget)
        dock.setWidget(area_widget)
    else:
        dock.setWidget(widget)
    features = QDockWidget.DockWidgetMovable | QDockWidget.DockWidgetClosable
    if floatable:
        features |= QDockWidget.DockWidgetFloatable
    dock.setFeatures(features)
    window.addDockWidget(area, dock)
    return dock


def add_full_screen_action(widget: QWidget, shortcut: str = "F11") -> QAction:
    """Add a context-menu / shortcut action that toggles full screen of ``widget``'s window."""
    action = QAction(QCoreApplication.translate("docks", "Full screen"), widget)
    action.setShortcut(shortcut)
    action.setCheckable(True)

    def toggle(checked: bool) -> None:
        window = widget.window()
        if checked:
            window.showFullScreen()
        else:
            window.showNormal()

    action.toggled.connect(toggle)
    widget.addAction(action)
    widget.setContextMenuPolicy(Qt.ActionsContextMenu)
    return action


def fit_to_screen(window: QWidget, *, fraction: float = 0.85, center: bool = False) -> None:
    """Keep ``window`` inside the available area of its screen (Q5).

    A geometry restored from ``QSettings`` may come from a larger or another monitor, and a
    window opened the first time may be larger than a laptop screen. The window is shrunk to
    at most the available screen size (task bar excluded) and moved so that its title bar is
    visible. Maximised and full-screen windows are left alone.

    Parameters
    ----------
    window : QWidget
        A top-level window.
    fraction : float
        Used with ``center=True``: the window gets this fraction of the available size.
    center : bool
        Resize to ``fraction`` of the screen and centre it (first start without stored layout).
    """
    if window.isMaximized() or window.isFullScreen():
        return
    screen = window.screen() or QGuiApplication.primaryScreen()
    if screen is None:
        return
    avail = screen.availableGeometry()
    frame = window.frameGeometry()
    inner = window.geometry()
    extra_w = max(frame.width() - inner.width(), 0)
    extra_h = max(frame.height() - inner.height(), 0)
    max_w, max_h = avail.width() - extra_w, avail.height() - extra_h
    if center:
        width, height = int(max_w * fraction), int(max_h * fraction)
    else:
        width, height = min(inner.width(), max_w), min(inner.height(), max_h)
    window.resize(width, height)
    if center:
        x = avail.x() + (avail.width() - width - extra_w) // 2
        y = avail.y() + (avail.height() - height - extra_h) // 2
    else:
        x = min(max(frame.x(), avail.x()), avail.right() + 1 - width - extra_w)
        y = min(max(frame.y(), avail.y()), avail.bottom() + 1 - height - extra_h)
    window.move(x, y)
