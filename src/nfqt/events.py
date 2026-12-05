"""Bridge core events (called in a worker thread) to a Qt signal in the GUI thread.

The nanofactorysystem ``EventBus`` (T97, GUI_READINESS §4) calls its subscribers in the runner's
worker thread and requires them to return at once. ``QtEventBridge.deliver`` only emits a signal;
Qt queues it to the bridge's thread (the GUI thread), where views update.
"""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import QObject, Signal

__all__ = ["QtEventBridge"]


class QtEventBridge(QObject):
    """Re-emit events from any thread as ``event`` in the thread that owns the bridge.

    Signals
    -------
    event(object)
        The event object, unchanged.
    """

    event = Signal(object)

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self._unsubscribe: Any = None

    def deliver(self, event: Any) -> None:
        """Callback for the core: emit and return at once."""
        self.event.emit(event)

    def attach(self, bus: Any) -> None:
        """Subscribe :meth:`deliver` to ``bus.subscribe``; keeps a returned unsubscribe handle."""
        self._unsubscribe = bus.subscribe(self.deliver)

    def detach(self, bus: Any = None) -> None:
        """Undo :meth:`attach` (calls the handle, or ``bus.unsubscribe(deliver)``)."""
        if callable(self._unsubscribe):
            self._unsubscribe()
        elif bus is not None and hasattr(bus, "unsubscribe"):
            bus.unsubscribe(self.deliver)
        self._unsubscribe = None
