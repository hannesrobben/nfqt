"""Show live frames in the GUI thread: latest frame only, stale detection.

``FramePump`` polls a frame subscription of a core (nanofactorysystem ``CameraService``,
DHMConnect live socket, an offaxisholo ``ImageSource``) with a ``QTimer`` in the GUI thread at
most ``max_fps`` times per second and emits only frames it has not shown yet. When the newest
frame is older than ``max(stale_s, exposure + 1 s)`` it emits ``stale`` once, so a view can grey
out and hide its overlays.

Two subscription styles are accepted (duck typing, no core is imported):

- ``latest() -> frame | None`` (newest frame, non-destructive), or
- ``get(timeout) -> frame | None`` (queue; the pump drains it and keeps the newest).

A frame needs ``index`` (increasing int); ``monotonic_s`` (``time.monotonic()`` of the grab) and
the exposure (``exposure_us`` attribute or ``meta["exposure_us"]``) are used when present.

Adapted from Albameasure ``camera.py`` (mailbox + 20 Hz timer; colleague, used with permission).
"""

from __future__ import annotations

import time
from typing import Any, Protocol

from PySide6.QtCore import QObject, QTimer, Signal

__all__ = ["FrameSubscription", "FramePump", "frame_age_s", "stale_limit_s"]


class FrameSubscription(Protocol):
    """What :class:`FramePump` needs: ``latest()`` or ``get(timeout)``, and ``close()``."""

    def close(self) -> None: ...


def _exposure_s(frame: Any) -> float:
    exposure_us = getattr(frame, "exposure_us", None)
    if exposure_us is None:
        meta = getattr(frame, "meta", None) or {}
        exposure_us = meta.get("exposure_us") if hasattr(meta, "get") else None
    return float(exposure_us) * 1e-6 if exposure_us else 0.0


def stale_limit_s(frame: Any, stale_s: float = 2.0) -> float:
    """Age above which ``frame`` counts as stale: ``max(stale_s, exposure + 1 s)``."""
    return max(float(stale_s), _exposure_s(frame) + 1.0)


def frame_age_s(frame: Any, received_monotonic_s: float, now_s: float | None = None) -> float:
    """Age of a frame in seconds, from its grab time if known, else from its arrival."""
    now_s = time.monotonic() if now_s is None else now_s
    grabbed = getattr(frame, "monotonic_s", None)
    return now_s - (float(grabbed) if grabbed is not None else received_monotonic_s)


class FramePump(QObject):
    """Poll a subscription in the GUI thread and emit new frames.

    Parameters
    ----------
    subscription : object
        See the module docstring.
    max_fps : float
        Polling rate (default 20).
    stale_s : float
        Lower bound of the stale limit (default 2 s).
    parent : QObject, optional

    Signals
    -------
    frame(object)
        A frame not emitted before (newest one at the poll time).
    stale(float)
        The age in seconds, emitted once when the newest frame becomes stale.
    fresh()
        Emitted when a new frame arrives after a stale period.
    """

    frame = Signal(object)
    stale = Signal(float)
    fresh = Signal()

    def __init__(self, subscription: Any, max_fps: float = 20.0, stale_s: float = 2.0,
                 parent: QObject | None = None):
        super().__init__(parent)
        if not max_fps > 0:
            raise ValueError("max_fps must be positive")
        self._sub = subscription
        self._stale_s = float(stale_s)
        self._last_index: int | None = None
        self._last_frame: Any = None
        self._received_s = 0.0
        self._is_stale = False
        self.frames_shown = 0
        self._timer = QTimer(self)
        self._timer.setInterval(max(1, int(round(1000.0 / max_fps))))
        self._timer.timeout.connect(self.poll)

    @property
    def is_stale(self) -> bool:
        """True while the newest frame is stale."""
        return self._is_stale

    @property
    def last_frame(self) -> Any:
        """The newest frame emitted (or None)."""
        return self._last_frame

    def start(self) -> None:
        """Start polling."""
        self._timer.start()

    def stop(self, close_subscription: bool = False) -> None:
        """Stop polling; optionally close the subscription."""
        self._timer.stop()
        if close_subscription and hasattr(self._sub, "close"):
            self._sub.close()

    def _newest(self) -> Any:
        if hasattr(self._sub, "latest"):
            return self._sub.latest()
        newest = None
        while True:
            item = self._sub.get(timeout=0)
            if item is None:
                return newest
            newest = item

    def poll(self, now_s: float | None = None) -> None:
        """One poll step (called by the timer; public for tests)."""
        now_s = time.monotonic() if now_s is None else now_s
        frame = self._newest()
        if frame is not None and frame.index != self._last_index:
            self._last_index = frame.index
            self._last_frame = frame
            self._received_s = now_s
            self.frames_shown += 1
            if self._is_stale:
                self._is_stale = False
                self.fresh.emit()
            self.frame.emit(frame)
            return
        if self._last_frame is None or self._is_stale:
            return
        age = frame_age_s(self._last_frame, self._received_s, now_s)
        if age > stale_limit_s(self._last_frame, self._stale_s):
            self._is_stale = True
            self.stale.emit(age)
