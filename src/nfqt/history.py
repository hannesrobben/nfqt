"""Undo / redo history of whole states, with descriptions and merging of consecutive edits.

``History[T]`` stores pairs of states (``before``, ``after``) of any type ``T``, typically a
frozen dataclass of a GUI's working state. It never applies a state itself: ``undo()`` and
``redo()`` return the state the caller has to restore, so the history works without Qt and without
knowing the state's type.

Consecutive pushes with the same non-``None`` ``merge_key`` (e.g. the steps of a slider drag or the
keystrokes of one field) merge into one entry that keeps the first ``before``; an undo, a redo,
``clear()`` or a push with another key ends the merge.

Loads no Qt (``QUndoStack`` would tie the state controller to a ``QObject`` and to the GUI thread).
"""

from __future__ import annotations

from dataclasses import dataclass

__all__ = ["HistoryEntry", "History"]


@dataclass(frozen=True)
class HistoryEntry[T]:
    """One undoable change.

    Attributes
    ----------
    description : str
        Shown as the undo / redo text, e.g. ``"z = 18.4 µm"``.
    before : T
        State before the change; ``History.undo`` returns it.
    after : T
        State after the change; ``History.redo`` returns it.
    merge_key : str or None
        Key the entry was pushed with; ``None`` for an entry that never merges.
    """

    description: str
    before: T
    after: T
    merge_key: str | None = None


class History[T]:
    """Bounded linear undo / redo history of states.

    Parameters
    ----------
    limit : int
        Most entries kept (at least 1); a push beyond the limit drops the oldest entry.

    Notes
    -----
    Entries ``entries[:position]`` can be undone (newest last), ``entries[position:]`` redone.
    A push drops the redo entries. Not thread-safe: use it from one thread (the GUI thread).
    ``undo()`` and ``redo()`` return ``None`` when there is nothing to do; when ``None`` is a valid
    state, check ``can_undo`` / ``can_redo`` first.
    """

    def __init__(self, limit: int = 200):
        if isinstance(limit, bool) or not isinstance(limit, int):
            raise TypeError(f"limit must be an int, got {type(limit).__name__}")
        if limit < 1:
            raise ValueError(f"limit must be at least 1, got {limit}")
        self._limit = limit
        self._entries: list[HistoryEntry[T]] = []
        self._position = 0
        self._open_merge_key: str | None = None

    # ----------------------------------------------------------------------------- changes
    def push(self, description: str, before: T, after: T, *, merge_key: str | None = None) -> None:
        """Record a change from ``before`` to ``after``.

        Parameters
        ----------
        description : str
            Non-empty text for the undo / redo action.
        before, after : T
            States before and after the change.
        merge_key : str, optional
            When the previous action was a push with the same key, this push replaces that entry's
            ``after`` and ``description`` and keeps its ``before``.

        Raises
        ------
        TypeError
            ``description`` is not a string or ``merge_key`` is neither a string nor ``None``.
        ValueError
            ``description`` is empty or blank.
        """
        if not isinstance(description, str):
            raise TypeError(f"description must be a str, got {type(description).__name__}")
        if not description.strip():
            raise ValueError("description must not be empty")
        if merge_key is not None and not isinstance(merge_key, str):
            raise TypeError(f"merge_key must be a str or None, got {type(merge_key).__name__}")
        del self._entries[self._position:]
        if merge_key is not None and merge_key == self._open_merge_key and self._entries:
            first = self._entries[-1]
            self._entries[-1] = HistoryEntry(description, first.before, after, merge_key)
        else:
            self._entries.append(HistoryEntry(description, before, after, merge_key))
            if len(self._entries) > self._limit:
                del self._entries[0]
        self._position = len(self._entries)
        self._open_merge_key = merge_key

    def undo(self) -> T | None:
        """Step back one entry and return its ``before`` state (``None`` if nothing to undo)."""
        self._open_merge_key = None
        if not self.can_undo:
            return None
        self._position -= 1
        return self._entries[self._position].before

    def redo(self) -> T | None:
        """Step forward one entry and return its ``after`` state (``None`` if nothing to redo)."""
        self._open_merge_key = None
        if not self.can_redo:
            return None
        self._position += 1
        return self._entries[self._position - 1].after

    def clear(self) -> None:
        """Remove all entries (e.g. after new start values were set)."""
        self._entries.clear()
        self._position = 0
        self._open_merge_key = None

    # ----------------------------------------------------------------------------- queries
    @property
    def limit(self) -> int:
        """Most entries kept."""
        return self._limit

    @property
    def can_undo(self) -> bool:
        """True when an entry can be undone."""
        return self._position > 0

    @property
    def can_redo(self) -> bool:
        """True when an undone entry can be redone."""
        return self._position < len(self._entries)

    @property
    def undo_text(self) -> str:
        """Description of the entry ``undo()`` would revert, or ``""``."""
        return self._entries[self._position - 1].description if self.can_undo else ""

    @property
    def redo_text(self) -> str:
        """Description of the entry ``redo()`` would apply again, or ``""``."""
        return self._entries[self._position].description if self.can_redo else ""

    @property
    def position(self) -> int:
        """Number of entries that are applied (``entries[:position]`` can be undone)."""
        return self._position

    @property
    def entries(self) -> tuple[HistoryEntry[T], ...]:
        """All stored entries, oldest first, applied and undone ones."""
        return tuple(self._entries)

    def __len__(self) -> int:
        """Number of stored entries (undoable plus redoable)."""
        return len(self._entries)

    def __repr__(self) -> str:
        return (f"History(limit={self._limit}, entries={len(self._entries)}, "
                f"position={self._position})")
