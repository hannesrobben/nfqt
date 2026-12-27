"""ParamForm, ImageView, line profiles, BoundedLines and LogDock (offscreen)."""

import enum
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import numpy as np
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from PySide6.QtWidgets import QMainWindow, QWidget  # noqa: E402

from nfqt.docks import LogDock, make_dock  # noqa: E402
from nfqt.forms import ParamForm, field_ui  # noqa: E402
from nfqt.image import (ImageView, OverlayItem, complex_to_rgb, line_profile,  # noqa: E402
                        symmetric_levels)
from nfqt.plots import BoundedLines, DecadeAxis  # noqa: E402


def ui(**kw):
    return {"ui": kw}


class Mode(enum.Enum):
    BLOCK = "block"
    EMA = "ema"


@dataclass(frozen=True)
class Config:
    z_um: float = field(default=1.5, metadata=ui(label="Distance", unit="µm", min=-50, max=50,
                                                 decimals=2, section="Propagation", help="z"))
    n_frames: int = field(default=16, metadata=ui(min=1, max=64, section="Averaging"))
    mode: Mode = field(default=Mode.BLOCK, metadata=ui(section="Averaging"))
    method: str = field(default="fast2d", metadata=ui(choices=["fast2d", "ls"]))
    piston: bool = True
    name: str = "a"
    path: Path = Path("x")
    limit: Optional[float] = field(default=None, metadata=ui(unit="rad"))
    shape: tuple = (1, 2)
    expert: float = field(default=0.1, metadata=ui(advanced=True))

    def validate(self):
        if self.n_frames > 32 and self.mode is Mode.EMA:
            raise ValueError("EMA allows at most 32 frames")


# ------------------------------------------------------------------------------------ forms
def test_field_ui_reads_nested_and_flat_metadata():
    @dataclass
    class Flat:
        a: float = field(default=1.0, metadata={"unit": "m", "ui": {"label": "A"}})

    assert field_ui(Flat)["a"] == {"label": "A", "unit": "m"}
    assert field_ui(Config)["z_um"]["section"] == "Propagation"


def test_param_form_builds_sections_and_returns_validated_configs(qtbot):
    form = ParamForm(Config)
    qtbot.addWidget(form)
    assert "expert" not in form.editors  # advanced hidden
    assert form.editors["z_um"].widget.suffix() == " µm"
    assert form.editors["shape"].kind == "readonly"
    changed, invalid = [], []
    form.changed.connect(changed.append)
    form.invalid.connect(invalid.append)
    form.editors["z_um"].widget.setValue(3.25)
    assert changed[-1].z_um == 3.25 and changed[-1].expert == 0.1
    form.editors["mode"].widget.setCurrentIndex(1)
    assert form.value().mode is Mode.EMA
    form.editors["n_frames"].widget.setValue(40)
    assert invalid and "EMA" in invalid[-1]
    assert form.value().n_frames == 16  # last valid value kept
    form.editors["n_frames"].widget.setValue(16)
    form.editors["limit"].set_box.setChecked(True)
    form.editors["limit"].widget.setValue(0.5)
    assert form.candidate().limit == 0.5
    form.editors["limit"].set_box.setChecked(False)
    assert form.candidate().limit is None


def test_param_form_set_value_advanced_exclude_and_sections(qtbot):
    form = ParamForm(Config, show_advanced=True, exclude=["name"],
                     sections={"Main": ["z_um", "expert"], "Rest": ["method", "path"]})
    qtbot.addWidget(form)
    assert set(form.editors) == {"z_um", "expert", "method", "path"}
    form.set_value(Config(z_um=-2.0, method="ls"))
    assert form.editors["z_um"].widget.value() == -2.0
    assert form.editors["method"].widget.currentData() == "ls"
    assert form.candidate().path == Path("x")


def test_param_form_refuses_non_dataclass():
    with pytest.raises(TypeError):
        ParamForm(dict)


# ------------------------------------------------------------------------------ image helpers
def test_line_profile_band_mean_and_valid_rule():
    data = np.tile(np.arange(10, dtype=float), (5, 1))  # value = x
    d, v = line_profile(data, (2, 0), (2, 9), width_px=3)
    assert d[-1] == pytest.approx(9.0)
    assert np.allclose(v, np.arange(10))
    data[1:4, 5] = np.nan  # whole band invalid at x = 5
    _, v = line_profile(data, (2, 0), (2, 9), width_px=3)
    assert np.isnan(v[5]) and np.isfinite(v[4])
    data[1, 6] = np.nan  # 2 of 3 valid → kept
    _, v = line_profile(data, (2, 0), (2, 9), width_px=3)
    assert v[6] == pytest.approx(6.0)


def test_symmetric_levels_and_complex_rgb():
    lo, hi = symmetric_levels(np.array([-3.0, 1.0, np.nan, 2.0]), quantile=1.0)
    assert (lo, hi) == (-3.0, 3.0)
    rgb = complex_to_rgb(np.array([[1 + 0j, -1 + 0j], [0j, np.nan]]))
    assert rgb.shape == (2, 2, 3) and rgb.dtype == np.uint8
    assert rgb[1, 0].sum() == 0 and rgb[1, 1].sum() == 0  # zero amplitude, invalid
    assert rgb[0, 0].max() == 255


# ------------------------------------------------------------------------------- ImageView
def test_image_view_axes_values_overlays_and_profile(qtbot):
    view = ImageView(title="phase")
    qtbot.addWidget(view)
    data = np.tile(np.arange(8, dtype=np.float32), (4, 1))
    view.set_image(data, pixel_um=(0.5, 0.25), unit="rad", symmetric=True)
    assert view.value_unit == "rad"
    assert view.value_at(0.25 * 3, 0.5 * 2) == 3.0
    assert view.value_at(100, 100) is None
    rect = view.image_item.mapRectToParent(view.image_item.boundingRect())
    assert rect.width() == pytest.approx(8 * 0.25) and rect.height() == pytest.approx(4 * 0.5)
    view.set_overlay([OverlayItem("rect", (0, 0, 1, 1)), OverlayItem("point", (0.5, 0.5)),
                      OverlayItem("polyline", ([0, 1], [0, 1])),
                      OverlayItem("mask", data > 3)])
    assert len(view.overlay_items) == 4
    view.set_overlay([])
    assert view.overlay_items == []
    with pytest.raises(ValueError):
        view.set_overlay([OverlayItem("circle", None)])
    profiles = []
    view.profile_changed.connect(profiles.append)
    view.add_line_profile((0.0, 1.0), (1.75, 1.0), width=0.25)
    distance, values = view.profile_values()
    assert distance[-1] == pytest.approx(1.75)
    assert values[0] == pytest.approx(0.0) and values[-1] == pytest.approx(7.0)
    assert profiles


def test_image_view_complex_and_linking(qtbot):
    a, b = ImageView(), ImageView()
    qtbot.addWidget(a)
    qtbot.addWidget(b)
    a.set_image(np.exp(1j * np.linspace(0, 3, 12)).reshape(3, 4))
    assert a.data.shape == (3, 4, 3)
    a.link(b)
    a.plot.setXRange(0, 2, padding=0)
    assert b.plot.viewRange()[0] == pytest.approx([0, 2], abs=1e-6)


# --------------------------------------------------------------------------- BoundedLines
def test_bounded_lines_never_cross(qtbot):
    import pyqtgraph as pg

    widget = pg.PlotWidget()
    qtbot.addWidget(widget)
    lines = BoundedLines(widget.getPlotItem(), [1.0, 2.0, 3.0], bounds=(0.0, 10.0), gap=0.1)
    lines.lines[1].setValue(5.0)  # beyond its right neighbour
    assert lines.positions()[1] == pytest.approx(2.9)
    lines.lines[0].setValue(-1.0)
    assert lines.positions()[0] == pytest.approx(0.0)
    lines.set_positions([4.0, 5.0, 6.0])
    assert lines.positions() == (4.0, 5.0, 6.0)
    with pytest.raises(ValueError):
        lines.set_positions([1.0, 1.0, 2.0])
    with pytest.raises(ValueError):
        BoundedLines(widget.getPlotItem(), [2.0, 1.0])


# --------------------------------------------------------------------------------- docks
def test_log_dock_shows_records_from_threads(qtbot):
    import threading

    window = QMainWindow()
    qtbot.addWidget(window)
    logger = logging.getLogger("nfqt.test.logdock")
    dock = LogDock(window, logger=logger)
    logger.info("hello")
    t = threading.Thread(target=lambda: logger.error("from worker"))
    t.start()
    t.join()
    qtbot.waitUntil(lambda: len(dock.lines()) == 2, timeout=2000)
    assert "hello" in dock.lines()[0] and dock.lines()[1].startswith("⚠")
    dock.detach()
    logger.info("after detach")
    assert len(dock.lines()) == 2


def test_log_dock_filters_by_level_and_copies(qtbot):
    from PySide6.QtGui import QGuiApplication

    window = QMainWindow()
    qtbot.addWidget(window)
    logger = logging.getLogger("nfqt.test.logdock.filter")
    dock = LogDock(window, logger=logger)
    logger.info("info line")
    logger.warning("warning line")
    logger.error("error line")
    assert len(dock.lines()) == 3
    dock.set_filter_level(logging.WARNING)
    assert [("warning" in l, "error" in l) for l in dock.lines()] == [(True, False), (False, True)]
    assert dock.filter_box.currentIndex() == 1
    logger.info("hidden while filtered")
    logger.error("second error")
    assert len(dock.lines()) == 3
    dock.filter_box.setCurrentIndex(2)  # errors only
    assert len(dock.lines()) == 2 and all(l.startswith("⚠") for l in dock.lines())
    assert dock.copy_all() == QGuiApplication.clipboard().text() == "\n".join(dock.lines())
    dock.filter_box.setCurrentIndex(0)
    assert len(dock.lines()) == 5  # nothing was lost while filtered
    dock.detach()


def test_log_dock_has_a_minimum_height_of_some_lines(qtbot):
    window = QMainWindow()
    qtbot.addWidget(window)
    dock = LogDock(window, logger="nfqt.test.logdock.height")
    line = dock.text.fontMetrics().lineSpacing()
    assert dock.text.minimumHeight() >= LogDock.MIN_LINES * line
    assert dock.start_height() >= LogDock.START_LINES * line
    assert dock.start_height(12) - dock.start_height(8) == 4 * line
    dock.detach()


def test_make_dock_names_the_dock(qtbot):
    window = QMainWindow()
    qtbot.addWidget(window)
    dock = make_dock(window, QWidget(), "Parameters", "params_dock")
    assert dock.objectName() == "params_dock" and window.findChild(type(dock), "params_dock")


# ------------------------------------------------------------------------------- Q2 interaction
class _Drag:
    """Minimal stand-in for a pyqtgraph MouseDragEvent in scene coordinates."""

    def __init__(self, vb, start_xy, end_xy, finish, button=None):
        from PySide6.QtCore import QPointF, Qt

        self._start = vb.mapViewToScene(QPointF(*start_xy))
        self._end = vb.mapViewToScene(QPointF(*end_xy))
        self._finish = finish
        self._button = Qt.LeftButton if button is None else button
        self.accepted = False

    def button(self):
        return self._button

    def buttonDownScenePos(self):  # noqa: N802
        return self._start

    def scenePos(self):  # noqa: N802
        return self._end

    def isFinish(self):  # noqa: N802
        return self._finish

    def isStart(self):  # noqa: N802
        return not self._finish

    def accept(self):
        self.accepted = True


def test_hover_text_from_a_callback(qtbot):
    from nfqt.image import ImageView

    view = ImageView()
    qtbot.addWidget(view)
    view.set_image(np.arange(16.0).reshape(4, 4), pixel_um=(2.0, 2.0))
    assert view.hover_text(0.0, 0.0) is None  # no callback
    view.set_hover(lambda x, y, value: f"cell {value:g}" if value is not None and value > 4 else None)
    assert view.hover_text(2.0, 2.0) == "cell 5"  # row 1, column 1
    assert view.hover_text(0.0, 0.0) is None and view.hover_text(100.0, 0.0) is None
    view.set_hover(None)
    assert view.hover_text(2.0, 2.0) is None


def test_rectangle_selection_emits_the_axis_rectangle(qtbot, monkeypatch):
    from nfqt.image import ImageView

    view = ImageView()
    qtbot.addWidget(view)
    view.resize(400, 400)
    view.show()
    view.set_image(np.zeros((50, 50)), pixel_um=(1.0, 1.0))
    selected = []
    view.rect_selected.connect(selected.append)
    vb = view.plot.vb
    assert not view.rect_selection
    view.set_rect_selection(True)
    vb.mouseDragEvent(_Drag(vb, (30.0, 25.0), (10.0, 5.0), finish=False))
    assert vb.band.isVisible() and selected == []
    event = _Drag(vb, (30.0, 25.0), (10.0, 5.0), finish=True)
    vb.mouseDragEvent(event)
    assert event.accepted and not vb.band.isVisible()
    x, y, w, h = selected[0]
    assert (x, y, w, h) == pytest.approx((10.0, 5.0, 20.0, 20.0), abs=0.2)  # corners sorted
    view.set_rect_selection(False)
    import pyqtgraph as pg

    handled = []
    monkeypatch.setattr(pg.ViewBox, "mouseDragEvent", lambda self, ev, axis=None: handled.append(ev))
    vb.mouseDragEvent(_Drag(vb, (30.0, 25.0), (10.0, 5.0), finish=True))  # normal pan / zoom again
    assert len(selected) == 1 and len(handled) == 1


# ------------------------------------------------------------------------------- Q5 screen fit
def test_scroll_dock_can_be_smaller_than_its_panel(qtbot):
    from PySide6.QtWidgets import QScrollArea

    window = QMainWindow()
    qtbot.addWidget(window)
    panel = QWidget()
    panel.setMinimumSize(900, 900)
    dock = make_dock(window, panel, "Big", "big_dock", scroll=True)
    assert isinstance(dock.widget(), QScrollArea) and dock.widget().widget() is panel
    assert dock.minimumSizeHint().height() < 300
    plain = make_dock(window, QWidget(), "Plain", "plain_dock")
    assert not isinstance(plain.widget(), QScrollArea)


def test_fit_to_screen_clamps_and_centres(qtbot):
    from PySide6.QtGui import QGuiApplication

    from nfqt.docks import fit_to_screen

    avail = QGuiApplication.primaryScreen().availableGeometry()
    window = QMainWindow()
    qtbot.addWidget(window)
    window.resize(avail.width() + 500, avail.height() + 500)
    window.move(avail.x() + 300, avail.y() + 400)
    window.show()
    fit_to_screen(window)
    frame = window.frameGeometry()
    assert avail.contains(frame.topLeft()) and avail.contains(frame.bottomRight())
    fit_to_screen(window, center=True, fraction=0.5)
    assert abs(window.width() - avail.width() * 0.5) <= 2
    assert avail.contains(window.frameGeometry())


def test_app_window_restored_too_large_fits_the_screen(qtbot, tmp_path):
    from PySide6.QtCore import QSettings
    from PySide6.QtGui import QGuiApplication

    from nfqt.app import AppWindow

    avail = QGuiApplication.primaryScreen().availableGeometry()
    settings = QSettings(str(tmp_path / "s.ini"), QSettings.IniFormat)
    first = AppWindow("q5test", "Q5", session_path=tmp_path / "s.json", settings=settings)
    qtbot.addWidget(first)
    first.resize(avail.width() + 400, avail.height() + 400)
    first.save_session()
    second = AppWindow("q5test", "Q5", session_path=tmp_path / "s.json", settings=settings)
    qtbot.addWidget(second)
    second.show()
    assert avail.contains(second.frameGeometry())


def test_image_view_reads_plainly_and_shows_a_placeholder(qtbot):
    """Q7: no "(x0.001)" axis scaling, a placeholder instead of empty axes, a slim colour bar."""
    from nfqt.plots import plain_axes

    view = ImageView(title="Hologram", placeholder="Open a hologram")
    qtbot.addWidget(view)
    assert view.placeholder_item.isVisible() and view.placeholder_item.toPlainText() == "Open a hologram"
    assert not view.histogram.isVisible()
    assert view.plot.getAxis("left").isVisible()  # axes stay: toggling them shifts linked views
    view.set_image(np.full((4, 4), 0.3), pixel_um=(0.1, 0.1), unit="rad", cmap="viridis")
    assert not any(tick.isVisible() for tick in view.histogram.gradient.ticks)
    assert not view.placeholder_item.isVisible() and view.histogram.isVisible()
    assert view.plot.getAxis("left").isVisible()
    for axis in (view.plot.getAxis("left"), view.plot.getAxis("bottom"), view.histogram.axis):
        assert axis.autoSIPrefix is False
    assert view.histogram.vb.maximumWidth() <= 40
    view.clear_image()
    assert view.placeholder_item.isVisible() and view.data is None

    import pyqtgraph as pg

    plot = pg.PlotWidget()
    qtbot.addWidget(plot)
    plain_axes(plot)
    assert all(plot.getPlotItem().getAxis(n).autoSIPrefix is False for n in ("left", "bottom"))


def test_decade_axis_labels_only_1_2_and_5(qtbot):
    """The minor ticks of a log axis stay unlabelled, so labels do not overlap (Q9)."""
    axis = DecadeAxis("bottom")
    values = np.log10([0.05, 0.06, 0.07, 0.08, 0.09, 0.1, 0.2, 0.5, 1, 5])
    texts = axis.logTickStrings(values, 1.0, None)
    assert texts == ["0.05", "", "", "", "", "0.1", "0.2", "0.5", "1", "5"]
