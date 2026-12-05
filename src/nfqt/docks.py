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

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QDockWidget, QMainWindow, QPlainTextEdit, QWidget

__all__ = ["QtLogHandler", "LogDock", "make_dock", "add_full_screen_action"]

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

    Parameters
    ----------
    logger : logging.Logger or str or None
        Logger to attach to (default: the root logger).
    level : int
        Minimum level shown.
    max_lines : int
        Older lines are dropped above this count.
    """

    def __init__(self, parent: QWidget | None = None, *, logger: logging.Logger | str | None = None,
                 level: int = logging.INFO, max_lines: int = 5000, title: str = "Log"):
        super().__init__(title, parent)
        self.setObjectName("log_dock")
        self.text = QPlainTextEdit(self)
        self.text.setReadOnly(True)
        self.text.setMaximumBlockCount(int(max_lines))
        self.setWidget(self.text)
        self.handler = QtLogHandler(level)
        self.handler.emitter.record.connect(self._append)
        self._logger = logger if isinstance(logger, logging.Logger) else logging.getLogger(logger)
        self._logger.addHandler(self.handler)
        if self._logger.level == logging.NOTSET or self._logger.level > level:
            self._logger.setLevel(level)

    def _append(self, text: str, levelno: int) -> None:
        if levelno >= logging.ERROR:
            text = f"⚠ {text}"
        self.text.appendPlainText(text)

    def lines(self) -> list[str]:
        """The shown lines (for tests)."""
        return self.text.toPlainText().splitlines()

    def detach(self) -> None:
        """Remove the handler from the logger (call before deleting the dock)."""
        self._logger.removeHandler(self.handler)


def make_dock(window: QMainWindow, widget: QWidget, title: str, object_name: str,
              area: Qt.DockWidgetArea = Qt.RightDockWidgetArea, *, floatable: bool = True
              ) -> QDockWidget:
    """Put ``widget`` into a named dock of ``window`` (the name makes ``saveState`` work)."""
    dock = QDockWidget(title, window)
    dock.setObjectName(object_name)
    dock.setWidget(widget)
    features = QDockWidget.DockWidgetMovable | QDockWidget.DockWidgetClosable
    if floatable:
        features |= QDockWidget.DockWidgetFloatable
    dock.setFeatures(features)
    window.addDockWidget(area, dock)
    return dock


def add_full_screen_action(widget: QWidget, shortcut: str = "F11") -> QAction:
    """Add a context-menu / shortcut action that toggles full screen of ``widget``'s window."""
    action = QAction("Full screen", widget)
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
