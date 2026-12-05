"""Job, LatestOnly, FramePump and QtEventBridge with pytest-qt (offscreen)."""

import logging
import threading
import time
from dataclasses import dataclass, field

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from nfqt.events import QtEventBridge  # noqa: E402
from nfqt.jobs import Cancelled, Job, LatestOnly  # noqa: E402
from nfqt.live import FramePump, stale_limit_s  # noqa: E402


# --------------------------------------------------------------------------------------- Job
def test_job_reports_progress_and_result(qtbot):
    def op(cancel, progress):
        for i in range(3):
            progress((i + 1) / 3, f"step {i}")
        return 42

    job = Job(op)
    seen = []
    job.progress.connect(lambda f, m: seen.append((round(f, 3), m)))
    with qtbot.waitSignal(job.succeeded, timeout=3000) as blocker:
        job.start()
    assert blocker.args == [42]
    qtbot.waitUntil(lambda: len(seen) == 3)
    assert seen[-1] == (1.0, "step 2")
    job.wait()


def test_job_cancel_stops_at_next_progress(qtbot):
    started = threading.Event()

    def op(cancel, progress):
        started.set()
        while True:
            progress(0.5)
            time.sleep(0.005)

    job = Job(op)
    with qtbot.waitSignal(job.cancelled, timeout=3000):
        job.start()
        started.wait(2)
        job.cancel()
    job.wait()


def test_job_cancel_with_core_style_exception(qtbot):
    class OperationCancelled(Exception):
        pass

    def op(cancel, progress):
        raise OperationCancelled()

    job = Job(op)
    with qtbot.waitSignal(job.cancelled, timeout=3000):
        job.start()
    job.wait()


def test_job_failure_logs_traceback(qtbot, caplog):
    def op(cancel, progress):
        raise ValueError("bad input")

    job = Job(op)
    with caplog.at_level(logging.ERROR, logger="nfqt.jobs"):
        with qtbot.waitSignal(job.failed, timeout=3000) as blocker:
            job.start()
        job.wait()
    assert blocker.args == ["ValueError: bad input"]
    assert any(r.exc_info for r in caplog.records)


# ------------------------------------------------------------------------------ LatestOnly
def test_latest_only_keeps_only_newest_pending(qtbot):
    runner = LatestOnly()
    gate = threading.Event()
    results = []
    runner.result.connect(lambda k, v: results.append((k, v)))

    def slow(x):
        gate.wait(2)
        return x * 10

    runner.submit("a", slow, 1)
    qtbot.waitUntil(lambda: not runner.is_idle() and runner._pending is None, timeout=2000)
    runner.submit("b", slow, 2)
    runner.submit("c", slow, 3)
    gate.set()
    qtbot.waitUntil(lambda: len(results) == 2 and runner.is_idle(), timeout=3000)
    assert results == [("a", 10), ("c", 30)]
    assert runner.dropped == 1
    runner.shutdown()


def test_latest_only_reports_errors(qtbot):
    runner = LatestOnly()
    with qtbot.waitSignal(runner.error, timeout=3000) as blocker:
        runner.submit("k", lambda: 1 / 0)
    assert blocker.args[0] == "k" and "ZeroDivisionError" in blocker.args[1]
    runner.shutdown()
    with pytest.raises(RuntimeError):
        runner.submit("x", print)


# ------------------------------------------------------------------------------- FramePump
@dataclass
class Frame:
    index: int
    monotonic_s: float
    exposure_us: float | None = None
    meta: dict = field(default_factory=dict)


class LatestSub:
    def __init__(self):
        self.frame = None
        self.closed = False

    def latest(self):
        return self.frame

    def close(self):
        self.closed = True


class QueueSub:
    """Like nanofactorysystem's Subscription: get(timeout) pops the oldest frame."""

    def __init__(self, frames):
        self.frames = list(frames)

    def get(self, timeout=None):
        return self.frames.pop(0) if self.frames else None


def test_frame_pump_emits_new_frames_once_and_flags_stale(qtbot):
    sub = LatestSub()
    pump = FramePump(sub, max_fps=50, stale_s=2.0)
    frames, stale, fresh = [], [], []
    pump.frame.connect(frames.append)
    pump.stale.connect(stale.append)
    pump.fresh.connect(lambda: fresh.append(True))
    sub.frame = Frame(1, monotonic_s=100.0)
    pump.poll(now_s=100.1)
    pump.poll(now_s=100.2)  # same frame: not emitted again
    assert [f.index for f in frames] == [1]
    pump.poll(now_s=101.9)
    assert stale == []
    pump.poll(now_s=102.5)
    pump.poll(now_s=103.0)  # stale emitted once
    assert len(stale) == 1 and stale[0] == pytest.approx(2.5)
    assert pump.is_stale
    sub.frame = Frame(2, monotonic_s=103.0)
    pump.poll(now_s=103.0)
    assert fresh == [True] and not pump.is_stale and pump.frames_shown == 2


def test_frame_pump_drains_queue_subscription_and_keeps_newest(qtbot):
    sub = QueueSub([Frame(1, 0.0), Frame(2, 0.1), Frame(3, 0.2)])
    pump = FramePump(sub)
    frames = []
    pump.frame.connect(frames.append)
    pump.poll(now_s=0.3)
    assert [f.index for f in frames] == [3]


def test_stale_limit_uses_exposure():
    assert stale_limit_s(Frame(1, 0.0, exposure_us=3e6)) == pytest.approx(4.0)
    assert stale_limit_s(Frame(1, 0.0, meta={"exposure_us": 1e5})) == 2.0


def test_frame_pump_timer_runs(qtbot):
    sub = LatestSub()
    sub.frame = Frame(7, time.monotonic())
    pump = FramePump(sub, max_fps=100)
    with qtbot.waitSignal(pump.frame, timeout=2000):
        pump.start()
    pump.stop(close_subscription=True)
    assert sub.closed


# ------------------------------------------------------------------------------ events
class Bus:
    def __init__(self):
        self.callbacks = []

    def subscribe(self, cb):
        self.callbacks.append(cb)
        return lambda: self.callbacks.remove(cb)

    def emit_from_thread(self, event):
        t = threading.Thread(target=lambda: [cb(event) for cb in list(self.callbacks)])
        t.start()
        t.join()


def test_event_bridge_delivers_worker_events_in_gui_thread(qtbot):
    from PySide6.QtCore import QThread

    bus, bridge = Bus(), QtEventBridge()
    bridge.attach(bus)
    threads = []
    bridge.event.connect(lambda e: threads.append((e, QThread.currentThread() is bridge.thread())))
    bus.emit_from_thread({"kind": "layer_started"})
    qtbot.waitUntil(lambda: bool(threads), timeout=2000)
    assert threads == [({"kind": "layer_started"}, True)]
    bridge.detach()
    assert bus.callbacks == []


def test_cancelled_is_exception():
    assert issubclass(Cancelled, Exception)
