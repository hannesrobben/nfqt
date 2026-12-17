"""Generic main window of the GUIs: docks, log, operator, session, jobs, recent files.

Used by ``mira.gui`` (and available to ``offaxisholo.gui`` / ``nanofactorysystem.gui``): a central
area, named floatable docks whose layout lives in ``QSettings``, a log dock on a given logger, a
status bar with progress / cancel and an editable operator name, a session file for the domain
state (``nfqt.session``: atomic, ``.corrupt`` handling, never device actions), recent files and
``run_job`` (one ``nfqt.jobs.Job`` per area). All visible text goes through ``tr()``.
"""

from __future__ import annotations

import getpass
import logging
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from PySide6.QtCore import QSettings, QStandardPaths, Qt, Signal
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (QDockWidget, QLabel, QLineEdit, QMainWindow, QProgressBar,
                               QPushButton, QWidget)

from .docks import LogDock, fit_to_screen, make_dock
from .jobs import Job
from .session import Session, restore_window_state, save_window_state

__all__ = ["AppWindow", "default_operator", "default_session_path"]

log = logging.getLogger(__name__)
_MAX_RECENT = 10


def default_operator() -> str:
    """The OS account name, else ``"unknown"``."""
    try:
        return getpass.getuser() or "unknown"
    except Exception:  # noqa: BLE001 - no login information
        return "unknown"


def default_session_path(app_name: str) -> Path:
    """``<user config dir>/<app_name>/session.json``."""
    base = QStandardPaths.writableLocation(QStandardPaths.AppConfigLocation) or str(Path.home())
    return Path(base) / app_name / "session.json"


class AppWindow(QMainWindow):
    """Main-window frame of a GUI.

    Parameters
    ----------
    app_name : str
        Used for the default session path and ``QSettings``.
    title : str
    logger : str
        Name of the logger shown in the log dock (e.g. ``"mira"``).
    session_version : int
    session_path, settings : optional
        For tests.
    placeholder : str, optional
        Text of the central placeholder before a panel is set.
    object_name : str, optional
        Object name of the window (key of the stored layout); default ``<app_name>_main_window``.

    Attributes
    ----------
    state : dict or object
        Domain state stored in the session (``operator``, ``recent_files`` and whatever the GUI
        adds). A GUI with a typed state overrides :meth:`state_from_session`,
        :meth:`state_to_session`, :meth:`state_value` and :meth:`set_state_value` (Q4).

    Signals
    -------
    operator_changed(str), recent_requested(str)
    """

    operator_changed = Signal(str)
    recent_requested = Signal(str)

    def __init__(self, app_name: str, title: str, *, logger: str = "", session_version: int = 1,
                 session_path: str | Path | None = None, settings: QSettings | None = None,
                 placeholder: str | None = None, object_name: str | None = None,
                 parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName(object_name or f"{app_name}_main_window")
        self.setWindowTitle(title)
        self.settings = settings or QSettings("nanofactory", app_name)
        self.session = Session(session_path or default_session_path(app_name),
                               version=session_version,
                               defaults={"operator": default_operator(), "recent_files": []})
        self.state = self.state_from_session(self.session.load())
        if not self.state_value("operator"):
            self.set_state_value("operator", default_operator())
        self.jobs: dict[str, Job] = {}
        self.docks: dict[str, QDockWidget] = {}
        self.setCentralWidget(QLabel(placeholder or self.tr("Open a file (File ▸ Open…)."), self))
        self.centralWidget().setAlignment(Qt.AlignCenter)
        self.log_dock = LogDock(self, logger=logging.getLogger(logger) if logger else None,
                                title=self.tr("Log"))
        self.addDockWidget(Qt.BottomDockWidgetArea, self.log_dock)
        self.docks["log"] = self.log_dock
        self._build_status_bar()
        self._build_menus()
        self._layout_restored = restore_window_state(self.settings, self)
        self._fitted = False
        if self.session.last_problem:
            logging.getLogger(logger or __name__).warning(self.session.last_problem)

    # -- state hooks (Q4) -------------------------------------------------------------------
    def state_from_session(self, data: dict) -> Any:
        """Domain state from the session file (default: the dict itself)."""
        return data

    def state_to_session(self, state: Any) -> dict:
        """JSON form of the domain state for the session file."""
        return state

    def state_value(self, name: str) -> Any:
        """One value of the domain state (``operator``, ``recent_files``)."""
        return self.state.get(name)

    def set_state_value(self, name: str, value: Any) -> None:
        """Set one value of the domain state."""
        self.state[name] = value

    # -- construction --------------------------------------------------------------------
    def _build_menus(self) -> None:
        bar = self.menuBar()
        self.file_menu = bar.addMenu(self.tr("&File"))
        self.view_menu = bar.addMenu(self.tr("&View"))
        self.tools_menu = bar.addMenu(self.tr("&Tools"))
        self.help_menu = bar.addMenu(self.tr("&Help"))
        self.recent_menu = self.file_menu.addMenu(self.tr("Recent files"))
        self._fill_recent_menu()
        self.file_menu.addSeparator()
        quit_action = QAction(self.tr("&Quit"), self)
        quit_action.setShortcut(QKeySequence.Quit)
        quit_action.triggered.connect(self.close)
        self.file_menu.addAction(quit_action)
        self.view_menu.addAction(self.log_dock.toggleViewAction())

    def _build_status_bar(self) -> None:
        status = self.statusBar()
        self.status_text = QLabel(self)
        status.addWidget(self.status_text, 1)
        self.progress = QProgressBar(self)
        self.progress.setRange(0, 1000)
        self.progress.setMaximumWidth(160)
        self.progress.hide()
        status.addPermanentWidget(self.progress)
        self.cancel_button = QPushButton(self.tr("Cancel"), self)
        self.cancel_button.hide()
        self.cancel_button.clicked.connect(self.cancel_jobs)
        status.addPermanentWidget(self.cancel_button)
        status.addPermanentWidget(QLabel(self.tr("Operator:"), self))
        self.operator_edit = QLineEdit(self.state_value("operator"), self)
        self.operator_edit.setMaximumWidth(140)
        self.operator_edit.editingFinished.connect(self._on_operator_edited)
        status.addPermanentWidget(self.operator_edit)

    def _fill_recent_menu(self) -> None:
        self.recent_menu.clear()
        recent = self.state_value("recent_files") or []
        for path in recent:
            action = QAction(path, self)
            action.setData(path)
            action.triggered.connect(lambda _=False, p=path: self.open_recent(p))
            self.recent_menu.addAction(action)
        self.recent_menu.setEnabled(bool(recent))

    # -- API for panels --------------------------------------------------------------------
    @property
    def operator(self) -> str:
        """The operator name."""
        return self.state_value("operator")

    def set_operator(self, name: str) -> None:
        """Change the operator (empty input keeps the old name)."""
        name = name.strip()
        if name and name != self.state_value("operator"):
            self.set_state_value("operator", name)
            self.operator_edit.setText(name)
            self.operator_changed.emit(name)

    def _on_operator_edited(self) -> None:
        if not self.operator_edit.text().strip():
            self.operator_edit.setText(self.state_value("operator"))
            return
        self.set_operator(self.operator_edit.text())

    def add_recent(self, path: str | Path) -> None:
        """Record an opened file (most recent first, at most 10)."""
        path = str(path)
        recent = [path] + [p for p in (self.state_value("recent_files") or []) if p != path]
        self.set_state_value("recent_files", recent[:_MAX_RECENT])
        self._fill_recent_menu()

    def open_recent(self, path: str) -> None:
        """A recent file was chosen: emit ``recent_requested`` (the GUI opens it)."""
        self.recent_requested.emit(path)

    def set_central(self, widget: QWidget) -> None:
        """Replace the central widget."""
        self.setCentralWidget(widget)

    def add_dock(self, widget: QWidget, title: str, name: str,
                 area: Qt.DockWidgetArea = Qt.RightDockWidgetArea, *,
                 scroll: bool = False) -> QDockWidget:
        """Add a named, floatable dock and its toggle to the View menu.

        ``scroll=True`` puts the widget into a scroll area (see :func:`nfqt.docks.make_dock`).
        """
        dock = make_dock(self, widget, title, f"{name}_dock", area, scroll=scroll)
        self.docks[name] = dock
        self.view_menu.addAction(dock.toggleViewAction())
        return dock

    def show_status(self, text: str) -> None:
        """Show a status message."""
        self.status_text.setText(text)

    def run_job(self, area: str, operation: Callable[[threading.Event, Any], Any], *,
                on_success: Callable[[Any], None] | None = None,
                description: str = "") -> Job | None:
        """Run ``operation(cancel, progress)`` in a background job (one per ``area``).

        ``description`` is shown while the job runs. When it succeeds and the status line still
        shows the job's own text (``description`` or its last progress message), that text is
        replaced by "Done: <description>", so a finished job never looks busy; a message set by
        ``on_success`` is kept.
        """
        running = self.jobs.get(area)
        if running is not None and running.isRunning():
            self.show_status(self.tr("Busy: wait for the running job or cancel it."))
            return None
        job = Job(operation, self)
        self.jobs[area] = job
        self.progress.setValue(0)
        self.progress.show()
        self.cancel_button.show()
        if description:
            self.show_status(description)
        busy_texts = {description} if description else set()

        def on_progress(fraction, message):
            self.progress.setValue(int(fraction * 1000))
            if message:
                busy_texts.add(message)
                self.status_text.setText(message)

        def on_done(_result):
            if busy_texts and self.status_text.text() in busy_texts:
                name = (description or "").rstrip("…. ")
                self.show_status(self.tr("Done: ") + name if name else self.tr("Done."))

        job.progress.connect(on_progress)
        if on_success is not None:
            job.succeeded.connect(on_success)
        job.succeeded.connect(on_done)
        job.failed.connect(lambda msg: self.show_status(self.tr("Failed: ") + msg))
        job.cancelled.connect(lambda: self.show_status(self.tr("Cancelled.")))
        job.finished.connect(self._job_finished)
        job.start()
        return job

    def _job_finished(self) -> None:
        if not any(j.isRunning() for j in self.jobs.values()):
            self.progress.hide()
            self.cancel_button.hide()

    def cancel_jobs(self) -> None:
        """Ask every running job to stop."""
        for job in self.jobs.values():
            if job.isRunning():
                job.cancel()

    def save_session(self) -> None:
        """Store the domain state and the window layout."""
        self.session.save(self.state_to_session(self.state))
        save_window_state(self.settings, self)

    def showEvent(self, event) -> None:  # noqa: N802 - Qt API
        """On the first show keep the window on the screen (Q5): a restored layout is
        clamped to the available area, a first start gets 85 % of it, centred, and the log
        dock gets :attr:`LogDock.START_LINES` lines (Q8; a stored layout keeps its size)."""
        super().showEvent(event)
        if not self._fitted:
            self._fitted = True
            fit_to_screen(self, center=not self._layout_restored)
            if not self._layout_restored:
                self.size_log_dock()

    def size_log_dock(self, n_lines: int | None = None) -> None:
        """Give the docked log at least ``n_lines`` text lines (default ``LogDock.START_LINES``).

        Only enlarges: a dock that already shows more lines keeps its height. The central widget
        gives up the height down to its minimum size; a GUI whose workspaces need much height
        puts them into scroll areas so that the log is not squeezed on small screens.
        """
        if self.log_dock.isFloating() or not self.log_dock.isVisible():
            return
        wanted = self.log_dock.start_height(n_lines)
        if self.log_dock.height() < wanted:
            self.resizeDocks([self.log_dock], [wanted], Qt.Vertical)

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt API
        """Cancel jobs, call ``shutdown`` hooks, save the session."""
        self.cancel_jobs()
        for hook in getattr(self, "shutdown_hooks", []):
            hook()
        for job in self.jobs.values():
            job.wait(3000)
        try:
            self.save_session()
        except OSError as exc:
            log.error("Session not saved: %s", exc)
        self.log_dock.detach()
        super().closeEvent(event)
