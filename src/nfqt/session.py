"""GUI session files: atomic JSON writes, safe loading, never any device action.

A session stores the *domain state* of a GUI (last files, parameter working copies, selected
items) as JSON. Window geometry and dock layout belong to ``QSettings``
(:func:`save_window_state`, :func:`restore_window_state`).

Rules (blueprint B7, colleague practice C6):

- writes are atomic: temporary file in the same folder → ``fsync`` → ``os.replace``;
- every file carries ``version``; a file of another version or that does not parse is renamed to
  ``<name>.corrupt`` (``.corrupt.1`` …) and never overwritten in place; loading then returns the
  defaults with a warning;
- a session is data only: restoring it never connects to or moves hardware — the GUI decides what
  to do with the values.

Adapted from Albameasure ``session.py`` (colleague, used with permission).
"""

from __future__ import annotations

import json
import logging
import os
import tempfile
from collections.abc import Mapping
from pathlib import Path
from typing import Any

__all__ = ["atomic_write_text", "atomic_write_json", "Session", "save_window_state",
           "restore_window_state"]

log = logging.getLogger(__name__)


def atomic_write_text(path: str | os.PathLike, text: str, encoding: str = "utf-8") -> Path:
    """Write ``text`` to ``path`` atomically (temporary file, fsync, replace)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding=encoding, newline="\n") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass
        raise
    return path


def atomic_write_json(path: str | os.PathLike, data: Any) -> Path:
    """Write ``data`` as indented JSON atomically."""
    return atomic_write_text(path, json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True))


def _corrupt_name(path: Path) -> Path:
    candidate = path.with_name(path.name + ".corrupt")
    n = 1
    while candidate.exists():
        candidate = path.with_name(f"{path.name}.corrupt.{n}")
        n += 1
    return candidate


class Session:
    """One session file of a GUI.

    Parameters
    ----------
    path : path-like
        The JSON file (e.g. ``<config dir>/offaxisholo-gui/session.json``).
    version : int
        Format version of the GUI's state; a file with another version is set aside.
    defaults : mapping, optional
        Returned (copied) when there is no usable file.
    """

    def __init__(self, path: str | os.PathLike, version: int = 1,
                 defaults: Mapping[str, Any] | None = None):
        self.path = Path(path)
        self.version = int(version)
        self.defaults = dict(defaults or {})
        self.last_problem: str | None = None

    def load(self) -> dict:
        """Return the stored state, or a copy of the defaults (missing or unusable file)."""
        self.last_problem = None
        if not self.path.exists():
            return json.loads(json.dumps(self.defaults))
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(payload, dict) or "state" not in payload:
                raise ValueError("no 'state' object")
            if payload.get("version") != self.version:
                raise ValueError(f"version {payload.get('version')!r}, expected {self.version}")
            state = payload["state"]
            if not isinstance(state, dict):
                raise ValueError("'state' is not an object")
        except (ValueError, OSError) as exc:
            target = _corrupt_name(self.path)
            os.replace(self.path, target)
            self.last_problem = (f"Session file {self.path.name} could not be used ({exc}); "
                                 f"it was renamed to {target.name} and the defaults are used.")
            log.warning(self.last_problem)
            return json.loads(json.dumps(self.defaults))
        merged = json.loads(json.dumps(self.defaults))
        merged.update(state)
        return merged

    def save(self, state: Mapping[str, Any]) -> Path:
        """Store ``state`` (JSON-serialisable) atomically with the version."""
        return atomic_write_json(self.path, {"version": self.version, "state": dict(state)})


def save_window_state(settings: Any, window: Any, prefix: str = "main_window") -> None:
    """Store geometry and dock state of a ``QMainWindow`` in a ``QSettings`` object."""
    settings.setValue(f"{prefix}/geometry", window.saveGeometry())
    settings.setValue(f"{prefix}/state", window.saveState())


def restore_window_state(settings: Any, window: Any, prefix: str = "main_window") -> bool:
    """Restore what :func:`save_window_state` stored; returns False when nothing was stored."""
    geometry = settings.value(f"{prefix}/geometry")
    state = settings.value(f"{prefix}/state")
    if geometry is None and state is None:
        return False
    if geometry is not None:
        window.restoreGeometry(geometry)
    if state is not None:
        window.restoreState(state)
    return True
