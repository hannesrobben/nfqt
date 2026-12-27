"""Undo history with descriptions and merging of consecutive edits (no Qt needed)."""

import pytest

from nfqt.history import History, HistoryEntry


def test_empty_history_has_nothing_to_undo_or_redo():
    history = History[int]()
    assert len(history) == 0
    assert history.limit == 200
    assert not history.can_undo and not history.can_redo
    assert history.undo_text == "" and history.redo_text == ""
    assert history.undo() is None
    assert history.redo() is None
    assert history.entries == ()
    assert history.position == 0


def test_undo_returns_before_and_redo_returns_after():
    history = History[int]()
    history.push("a = 2", 1, 2)
    history.push("a = 3", 2, 3)
    assert len(history) == 2
    assert history.undo_text == "a = 3"
    assert history.undo() == 2
    assert history.undo_text == "a = 2" and history.redo_text == "a = 3"
    assert history.undo() == 1
    assert not history.can_undo and history.can_redo
    assert history.undo() is None
    assert history.redo() == 2
    assert history.redo() == 3
    assert not history.can_redo
    assert history.redo() is None
    assert history.undo_text == "a = 3"


def test_push_after_undo_drops_the_redo_branch():
    history = History[str]()
    history.push("first", "a", "b")
    history.push("second", "b", "c")
    assert history.undo() == "b"
    history.push("third", "b", "d")
    assert not history.can_redo
    assert [e.description for e in history.entries] == ["first", "third"]
    assert history.undo() == "b"
    assert history.undo() == "a"


def test_consecutive_pushes_with_one_key_merge_keeping_the_first_before():
    history = History[float]()
    history.push("z = 1", 0.0, 1.0, merge_key="z")
    history.push("z = 2", 1.0, 2.0, merge_key="z")
    history.push("z = 3", 2.0, 3.0, merge_key="z")
    assert len(history) == 1
    entry = history.entries[0]
    assert entry == HistoryEntry("z = 3", 0.0, 3.0, "z")
    assert history.undo_text == "z = 3"
    assert history.undo() == 0.0
    assert history.redo() == 3.0


def test_another_key_or_no_key_ends_the_merge():
    history = History[int]()
    history.push("z", 0, 1, merge_key="z")
    history.push("n", 1, 2, merge_key="n")
    history.push("z again", 2, 3, merge_key="z")
    history.push("plain", 3, 4)
    history.push("plain", 4, 5)
    assert [e.description for e in history.entries] == ["z", "n", "z again", "plain", "plain"]
    assert [e.before for e in history.entries] == [0, 1, 2, 3, 4]


def test_undo_or_redo_ends_the_merge():
    history = History[int]()
    history.push("z", 0, 1, merge_key="z")
    history.push("z", 1, 2, merge_key="z")
    assert history.undo() == 0
    history.push("z", 0, 5, merge_key="z")
    assert len(history) == 1  # the undone entry was dropped, the new one is separate
    history.push("z", 5, 6, merge_key="z")
    assert len(history) == 1
    assert history.undo() == 0
    assert history.redo() == 6
    history.push("z", 6, 7, merge_key="z")
    assert len(history) == 2
    assert history.undo() == 6


def test_clear_ends_the_merge_and_empties():
    history = History[int]()
    history.push("z", 0, 1, merge_key="z")
    history.clear()
    assert len(history) == 0 and not history.can_undo
    history.push("z", 1, 2, merge_key="z")
    assert history.entries == (HistoryEntry("z", 1, 2, "z"),)


def test_limit_drops_the_oldest_entries():
    history = History[int](limit=3)
    for value in range(5):
        history.push(f"v = {value + 1}", value, value + 1)
    assert len(history) == 3
    assert [e.description for e in history.entries] == ["v = 3", "v = 4", "v = 5"]
    assert history.undo() == 4
    assert history.undo() == 3
    assert history.undo() == 2
    assert history.undo() is None
    assert history.redo() == 3


def test_limit_counts_after_a_dropped_redo_branch():
    history = History[int](limit=2)
    history.push("a", 0, 1)
    history.push("b", 1, 2)
    history.undo()
    history.push("c", 1, 3)
    assert [e.description for e in history.entries] == ["a", "c"]
    assert history.position == 2


def test_interleaved_undo_redo_and_position():
    history = History[int]()
    for value in range(4):
        history.push(str(value), value, value + 1)
    assert history.position == 4
    assert history.undo() == 3
    assert history.undo() == 2
    assert history.position == 2
    assert history.redo() == 3
    assert history.undo() == 2
    assert history.undo() == 1
    assert history.redo() == 2
    assert history.redo() == 3
    assert history.redo() == 4
    assert history.position == 4 == len(history)


@pytest.mark.parametrize("limit", [0, -1, 1.5, True, "3"])
def test_invalid_limit_is_refused(limit):
    with pytest.raises((ValueError, TypeError)):
        History(limit=limit)


@pytest.mark.parametrize("description", ["", "   ", None, 3])
def test_description_must_be_a_non_empty_string(description):
    with pytest.raises((ValueError, TypeError)):
        History().push(description, 0, 1)


def test_merge_key_must_be_a_string_or_none():
    with pytest.raises(TypeError):
        History().push("x", 0, 1, merge_key=3)
