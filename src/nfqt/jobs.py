"""Background work for GUIs: one long job with progress and cancel, and a latest-only runner.

``Job`` runs one long operation (open a stack, average N frames, build programs, export) in a
``QThread``. The operation gets a cancel token and a progress callback with the same signature as
the cores (``offaxisholo.progress`` / ``nanofactorysystem.progress``: ``progress(fraction,
message)``, cancel = ``threading.Event``), so core functions can be passed through unchanged.

``LatestOnly`` runs interactive recomputations (drag a sideband, move a slider) in one background
thread: while a request runs, only the newest pending request is kept; older pending requests are
dropped, never queued.

Adapted from Albameasure ``gui.Worker`` / ``runner.py``, IQprep ``Worker`` and
``fourier_panel.refresh`` (colleague, used with permission): signals instead of polling, the
newest request wins, tracebacks go to ``logging``.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable, Hashable
from typing import Any

from PySide6.QtCore import QObject, QThread, Signal

__all__ = ["Cancelled", "Job", "LatestOnly"]

log = logging.getLogger(__name__)

ProgressCallback = Callable[[float, str], None]


class Cancelled(Exception):
    """Raised by an operation (or by the progress callback) when the job was cancelled."""


def _is_cancellation(exc: BaseException) -> bool:
    """True for ``Cancelled`` and for the cores' ``OperationCancelled`` (matched by name)."""
    return isinstance(exc, Cancelled) or type(exc).__name__ == "OperationCancelled"


class Job(QThread):
    """Run ``operation(cancel, progress)`` in a background thread.

    Parameters
    ----------
    operation : callable
        ``operation(cancel: threading.Event, progress: callable) -> result``. ``progress(fraction,
        message="")`` reports 0..1; it raises ``Cancelled`` once the job was cancelled, so an
        operation that reports progress stops at its next report. The operation may also check
        ``cancel.is_set()`` itself or pass ``cancel`` to a core function.
    parent : QObject, optional

    Signals
    -------
    progress(float, str)
        Fraction 0..1 and a message.
    succeeded(object)
        The result.
    failed(str)
        A short message; the traceback is logged with ``logging.exception``.
    cancelled()
        The operation stopped because of :meth:`cancel`.
    """

    progress = Signal(float, str)
    succeeded = Signal(object)
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self, operation: Callable[[threading.Event, ProgressCallback], Any],
                 parent: QObject | None = None):
        super().__init__(parent)
        self._operation = operation
        self._cancel = threading.Event()

    @property
    def cancel_token(self) -> threading.Event:
        """The event the operation receives; set by :meth:`cancel`."""
        return self._cancel

    def cancel(self) -> None:
        """Ask the operation to stop at its next progress report or cancel check."""
        self._cancel.set()

    def _report(self, fraction: float, message: str = "") -> None:
        if self._cancel.is_set():
            raise Cancelled("cancelled by the user")
        self.progress.emit(float(fraction), str(message))

    def run(self) -> None:  # noqa: D401 - QThread entry point
        """Thread body: run the operation and emit exactly one final signal."""
        try:
            result = self._operation(self._cancel, self._report)
        except BaseException as exc:  # noqa: BLE001 - every outcome becomes a signal
            if _is_cancellation(exc) or (self._cancel.is_set() and isinstance(exc, Exception)):
                self.cancelled.emit()
                return
            log.exception("Job failed")
            self.failed.emit(f"{type(exc).__name__}: {exc}")
            return
        if self._cancel.is_set():
            self.cancelled.emit()
        else:
            self.succeeded.emit(result)


class LatestOnly(QObject):
    """Run ``fn(*args)`` in one background thread; while busy keep only the newest request.

    Signals
    -------
    result(object, object)
        ``(key, value)`` of a finished request (delivered in the thread of this object).
    error(object, str)
        ``(key, message)``; the traceback is logged.
    busy(bool)
        True while a request runs.

    Notes
    -----
    A request submitted while another one runs replaces any request that is still waiting. The
    running request is never interrupted (the core functions are not interruptible mid-call), but
    its result is still delivered, tagged with its key, so a view can ignore a stale key.
    """

    result = Signal(object, object)
    error = Signal(object, str)
    busy = Signal(bool)

    def __init__(self, parent: QObject | None = None, *, name: str = "LatestOnly"):
        super().__init__(parent)
        self._condition = threading.Condition()
        self._pending: tuple[Hashable, Callable, tuple] | None = None
        self._running = False
        self._stopped = False
        self.dropped = 0
        self._thread = threading.Thread(target=self._loop, name=name, daemon=True)
        self._thread.start()

    def submit(self, key: Hashable, fn: Callable, *args: Any) -> None:
        """Queue ``fn(*args)``; a request still waiting is replaced (and counted in ``dropped``)."""
        with self._condition:
            if self._stopped:
                raise RuntimeError("LatestOnly was shut down")
            if self._pending is not None:
                self.dropped += 1
            self._pending = (key, fn, args)
            self._condition.notify()

    def is_idle(self) -> bool:
        """True when nothing runs and nothing waits."""
        with self._condition:
            return self._pending is None and not self._running

    def shutdown(self, timeout_s: float | None = 5.0) -> None:
        """Drop the waiting request, let a running one finish and stop the thread."""
        with self._condition:
            self._stopped = True
            self._pending = None
            self._condition.notify()
        self._thread.join(timeout_s)

    def _loop(self) -> None:
        while True:
            with self._condition:
                while self._pending is None and not self._stopped:
                    self._condition.wait()
                if self._stopped:
                    return
                key, fn, args = self._pending
                self._pending = None
                self._running = True
            self.busy.emit(True)
            try:
                value = fn(*args)
            except Exception as exc:  # noqa: BLE001 - reported as a signal
                log.exception("LatestOnly request %r failed", key)
                self.error.emit(key, f"{type(exc).__name__}: {exc}")
            else:
                self.result.emit(key, value)
            finally:
                with self._condition:
                    self._running = False
                    idle = self._pending is None
                if idle:
                    self.busy.emit(False)
