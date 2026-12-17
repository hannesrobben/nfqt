"""AppWindow frame and ImageView origin (offscreen)."""

import json
import time

import numpy as np
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from PySide6.QtCore import QSettings, Qt  # noqa: E402

from nfqt.app import AppWindow  # noqa: E402
from nfqt.image import ImageView  # noqa: E402


def _window(tmp_path, qtbot):
    win = AppWindow("test-app", "Test", logger="nfqt.test.app",
                    session_path=tmp_path / "session.json",
                    settings=QSettings(str(tmp_path / "s.ini"), QSettings.IniFormat))
    qtbot.addWidget(win)
    return win


def test_window_session_operator_recent_and_jobs(qtbot, tmp_path):
    win = _window(tmp_path, qtbot)
    assert [a.text() for a in win.menuBar().actions()] == ["&File", "&View", "&Tools", "&Help"]
    win.set_operator("HR")
    win.add_recent("a.h5")
    hooks = []
    win.shutdown_hooks = [lambda: hooks.append(1)]
    results = []
    job = win.run_job("x", lambda cancel, progress: 5, on_success=results.append)
    with qtbot.waitSignal(job.finished, timeout=3000):
        pass
    assert results == [5]

    def endless(cancel, progress):
        while True:
            progress(0.1)
            time.sleep(0.005)

    job = win.run_job("x", endless)
    assert win.run_job("x", endless) is None
    with qtbot.waitSignal(job.cancelled, timeout=3000):
        win.cancel_jobs()
    job.wait()
    win.close()
    assert hooks == [1]
    state = json.loads((tmp_path / "session.json").read_text(encoding="utf-8"))["state"]
    assert state["operator"] == "HR" and state["recent_files"] == ["a.h5"]
    again = _window(tmp_path, qtbot)
    assert again.operator == "HR" and again.recent_menu.isEnabled()


def test_log_dock_keeps_its_lines_and_a_stored_layout_wins(qtbot, tmp_path):
    """Q8: the log is never squeezed below MIN_LINES, size_log_dock only enlarges it to
    START_LINES, and a stored layout keeps its size."""
    from PySide6.QtWidgets import QTextEdit

    win = _window(tmp_path, qtbot)
    win.set_central(QTextEdit())
    win.resize(1600, 900)
    win.show()
    qtbot.waitExposed(win)
    dock = win.log_dock
    line = dock.text.fontMetrics().lineSpacing()

    def shows_at_least(n):
        qtbot.waitUntil(lambda: dock.text.height() // line >= n, timeout=2000)

    win.resizeDocks([dock], [10], Qt.Vertical)  # as small as the user can drag it
    qtbot.wait(100)
    assert dock.text.height() // line >= dock.MIN_LINES - 1
    assert dock.text.height() // line < dock.START_LINES - 1
    win.size_log_dock()
    shows_at_least(dock.START_LINES - 1)
    win.resizeDocks([dock], [dock.start_height(20)], Qt.Vertical)
    shows_at_least(18)
    taller = dock.height()
    win.size_log_dock()
    assert dock.height() == taller  # only enlarges
    win.close()
    again = _window(tmp_path, qtbot)
    again.set_central(QTextEdit())
    again.show()
    qtbot.waitExposed(again)
    assert abs(again.log_dock.height() - taller) <= line


def test_image_view_origin(qtbot):
    view = ImageView()
    qtbot.addWidget(view)
    view.set_image(np.arange(12.0).reshape(3, 4), pixel_um=(0.5, 0.5), origin_um=(10.0, -2.0))
    assert view.value_at(-2.0 + 0.5, 10.0) == 1.0  # row 0, column 1
    rect = view.image_item.mapRectToParent(view.image_item.boundingRect())
    assert rect.left() == pytest.approx(-2.25) and rect.top() == pytest.approx(9.75)


def test_a_finished_job_does_not_leave_its_busy_text(qtbot, tmp_path):
    """Regression (Q6): "Registering…" stayed in the status line after the job had finished."""
    win = _window(tmp_path, qtbot)
    job = win.run_job("x", lambda cancel, progress: 1, description="Registering…")
    with qtbot.waitSignal(job.finished, timeout=3000):
        pass
    assert win.status_text.text() == "Done: Registering"

    def own_message(result):
        win.show_status("3 tiles registered")

    job = win.run_job("y", lambda cancel, progress: 1, on_success=own_message,
                      description="Registering…")
    with qtbot.waitSignal(job.finished, timeout=3000):
        pass
    assert win.status_text.text() == "3 tiles registered"  # a panel's own message is kept
