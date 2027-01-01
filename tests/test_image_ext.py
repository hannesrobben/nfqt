"""ImageView extensions of the redesign (Q14); every default stays as in ``test_widgets.py``."""

import numpy as np
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")
pytest.importorskip("pyqtgraph")

import pyqtgraph as pg  # noqa: E402
from PySide6.QtCore import QLocale, QPointF, Qt  # noqa: E402

from nfqt.i18n import fmt, set_language  # noqa: E402
from nfqt.image import (TAG_STYLES, ImageView, OverlayItem, ScaleBar, SlimColorBar,  # noqa: E402
                        scale_bar_length)
from nfqt.theme import teal_colormap  # noqa: E402
from nfqt.tokens import LIGHT, parse_hex  # noqa: E402


@pytest.fixture
def language():
    """Switch the default locale for one test and restore it afterwards."""
    previous = QLocale()
    yield set_language
    QLocale.setDefault(previous)


class _Drag:
    """Minimal stand-in for a pyqtgraph MouseDragEvent in scene coordinates (as test_widgets)."""

    def __init__(self, vb, start_xy, end_xy, finish, button=None):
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


def _flat(points) -> list[float]:
    return [float(v) for v in np.ravel(points)]


def _rgb(color) -> tuple[int, int, int]:
    c = pg.mkColor(color)
    return c.red(), c.green(), c.blue()


def _shown(qtbot, view, size=(400, 400)):
    qtbot.addWidget(view)
    view.resize(*size)
    view.show()
    qtbot.waitExposed(view)
    return view


# ----------------------------------------------------------------------------------- defaults
def test_defaults_are_unchanged(qtbot):
    view = ImageView()
    qtbot.addWidget(view)
    assert view.colorbar_mode == "histogram" and isinstance(view.histogram, pg.HistogramLUTItem)
    assert view.colorbar is None and view.scale_bar_item is None
    assert view.plot.getAxis("left").isVisible() and view.plot.getAxis("bottom").isVisible()
    assert not view.readout.isHidden()
    assert view.placeholder_item.toPlainText() == "No image"
    assert view.tool == "pan" and not view.rect_selection
    assert view.profiles() == {} and view.profile is None
    view.add_line_profile((0, 0), (1, 0))
    assert _rgb(view.profile.pen.color()) == (0, 255, 255)  # cyan as before without tokens
    assert _rgb(view.plot.vb.band.pen().color()) == (255, 255, 0)


def test_options_hide_axes_readout_and_set_the_background(qtbot):
    view = ImageView(show_axes=False, readout=False, background=LIGHT.image_bg, colorbar="none")
    qtbot.addWidget(view)
    assert not view.plot.getAxis("left").isVisible() and not view.plot.getAxis("bottom").isVisible()
    assert view.readout.isHidden()
    assert _rgb(view.graphics.backgroundBrush().color()) == parse_hex(LIGHT.image_bg)
    assert view.histogram is None and view.colorbar is None
    view.set_image(np.arange(12.0).reshape(3, 4))
    assert view.levels() == pytest.approx((0.0, 11.0))
    with pytest.raises(ValueError):
        ImageView(colorbar="rainbow")
    with pytest.raises(ValueError):
        ImageView(colorbar_orientation="diagonal")


# --------------------------------------------------------------------------------- colour bar
def test_slim_colour_bar_shows_unit_and_three_labels_and_survives_empty(qtbot, language):
    language("de")
    view = ImageView(colorbar="slim")
    qtbot.addWidget(view)
    bar = view.colorbar
    assert isinstance(bar, SlimColorBar) and view.histogram is None
    assert not bar.isVisible()  # nothing to show yet
    view.set_image(np.linspace(-0.4, 4.6, 20).reshape(4, 5), unit="rad")
    assert bar.isVisible() and bar.unit == "rad"
    assert bar.label_texts() == [fmt(4.6, 1), fmt(2.1, 1), fmt(-0.4, 1)]  # high to low
    assert bar.label_texts()[:2] == ["4,6", "2,1"]
    view.clear_image()
    assert not bar.isVisible() and view.histogram is None
    view.set_image(np.ones((3, 3)) * np.arange(3.0), unit="µm")
    assert bar.isVisible() and bar.unit == "µm"
    view.set_levels(0.0, 50.0)
    assert bar.levels == (0.0, 50.0) and bar.label_texts() == ["50", "25", "0"]


def test_slim_colour_bar_horizontal_sits_below_the_image(qtbot):
    view = ImageView(colorbar="slim", colorbar_orientation="horizontal")
    qtbot.addWidget(view)
    layout = view.graphics.ci.layout
    item = layout.itemAt(1, 0)
    assert item is view.colorbar and view.colorbar.orientation == "horizontal"
    view.set_image(np.linspace(-0.4, 4.6, 20).reshape(4, 5), unit="rad")
    assert view.colorbar.label_texts()[0] == fmt(-0.4, 1)  # low to high, left to right


def test_colour_map_object_drives_the_lut(qtbot):
    teal = teal_colormap()
    slim = ImageView(colorbar="slim")
    qtbot.addWidget(slim)
    slim.set_image(np.arange(16.0).reshape(4, 4), cmap=teal)
    assert slim.colormap is teal and slim.colorbar.colormap is teal
    assert np.array_equal(slim.image_item.lut, teal.getLookupTable(nPts=256))
    slim.set_image(np.arange(16.0).reshape(4, 4), cmap="no-such-map")  # unknown name: kept
    assert slim.colormap is teal

    hist = ImageView()
    qtbot.addWidget(hist)
    hist.set_image(np.arange(16.0).reshape(4, 4), cmap=teal)
    assert hist.colormap is teal
    lut = hist.histogram.gradient.getLookupTable(11, alpha=False)
    assert tuple(lut[0]) == parse_hex("#0a1b21") and tuple(lut[-1]) == parse_hex("#f4f1cb")
    assert not any(tick.isVisible() for tick in hist.histogram.gradient.ticks)


# ---------------------------------------------------------------------------------- overlays
def test_circle_ellipse_text_dashed_fill_and_label_tags(qtbot):
    view = ImageView(tokens=LIGHT)
    qtbot.addWidget(view)
    view.set_image(np.zeros((40, 40)))
    view.set_overlay([
        OverlayItem("circle", (10.0, 20.0, 5.0), color="w", style="dashed", width=2.0, label="1"),
        OverlayItem("ellipse", (20.0, 20.0, 8.0, 3.0, 90.0), color="w", fill=(255, 0, 0, 40)),
        OverlayItem("text", (5.0, 5.0), label="Object 1", tag_style="accent"),
    ])
    circle, tag, ellipse, text = view.overlay_items
    rect = circle.path().boundingRect()
    box = (rect.x(), rect.y(), rect.width(), rect.height())
    assert box == pytest.approx((5, 15, 10, 10), abs=0.01)
    assert circle.pen().style() == Qt.DashLine and circle.pen().widthF() == 2.0
    assert isinstance(tag, pg.TextItem) and tag.toPlainText() == "1"
    assert _rgb(tag.fill.color()) == parse_hex(LIGHT.overlay_light)
    erect = ellipse.path().boundingRect()  # a = 8 along y after turning by 90°
    assert (erect.width(), erect.height()) == pytest.approx((6.0, 16.0), abs=0.01)
    assert ellipse.pen().style() == Qt.SolidLine and ellipse.brush().color().alpha() == 40
    assert text.toPlainText() == "Object 1" and _rgb(text.fill.color()) == parse_hex(LIGHT.accent)
    assert (text.pos().x(), text.pos().y()) == (5.0, 5.0)
    assert (tag.pos().x(), tag.pos().y()) == pytest.approx((10 + 5 / 2**0.5, 20 + 5 / 2**0.5))
    assert set(TAG_STYLES) == {"light", "accent", "dark"}
    view.set_overlay([OverlayItem("rect", (0, 0, 2, 2), label="ROI", tag_style="dark")])
    assert len(view.overlay_items) == 2
    assert _rgb(view.overlay_items[1].fill.color()) == parse_hex(LIGHT.tag_dark)
    for bad in (OverlayItem("circle", (1, 2)), OverlayItem("ellipse", None),
                OverlayItem("text", (1, 2)), OverlayItem("rect", (0, 0, 1, 1), style="dotted"),
                OverlayItem("rect", (0, 0, 1, 1), label="x", tag_style="neon")):
        with pytest.raises(ValueError):
            view.set_overlay([bad])


def test_labels_of_the_old_kinds_draw_no_tag_without_a_tag_style(qtbot):
    # Callers from before the tags (NanoFactorySystem camera panel) pass a label but no
    # tag_style: one graphic per item, as before.
    view = ImageView()
    qtbot.addWidget(view)
    view.set_image(np.zeros((20, 20)))
    view.set_overlay([OverlayItem("rect", (0, 0, 2, 2), label="cell"),
                      OverlayItem("polyline", ([0.0, 5.0], [0.0, 5.0]), label="a, b"),
                      OverlayItem("point", (3.0, 3.0), label="p"),
                      OverlayItem("mask", np.eye(20, dtype=bool), label="m")])
    assert len(view.overlay_items) == 4
    assert not any(isinstance(item, pg.TextItem) for item in view.overlay_items)
    view.set_overlay([OverlayItem("circle", (5.0, 5.0, 2.0), label="1"),
                      OverlayItem("text", (1.0, 1.0), label="t")])
    circle, tag, text = view.overlay_items
    assert _rgb(tag.fill.color()) == parse_hex(LIGHT.overlay_light)
    assert _rgb(text.fill.color()) == parse_hex(LIGHT.overlay_light)


# --------------------------------------------------------------------------------- scale bar
@pytest.mark.parametrize("limit, expected", [(0.7, 0.5), (1.0, 1.0), (2.4, 2.0), (13.0, 10.0),
                                             (27.0, 20.0), (99.0, 50.0), (0.012, 0.01)])
def test_scale_bar_length_rounds_down_to_1_2_5(limit, expected):
    assert scale_bar_length(limit) == pytest.approx(expected)


def test_scale_bar_length_refuses_non_positive_limits():
    for bad in (0.0, -1.0, float("nan"), float("inf")):
        with pytest.raises(ValueError):
            scale_bar_length(bad)


def test_scale_bar_follows_the_zoom_with_a_locale_label(qtbot, language):
    language("de")
    view = _shown(qtbot, ImageView(scale_bar=True, show_axes=False))
    bar = view.scale_bar_item
    assert isinstance(bar, ScaleBar) and not bar.isVisible()
    view.set_image(np.zeros((500, 500)), pixel_um=(0.2, 0.2))  # 100 µm wide
    qtbot.waitUntil(lambda: bar.isVisible())
    (x0, x1), _ = view.plot.vb.viewRange()
    assert bar.length == scale_bar_length(ScaleBar.FRACTION * (x1 - x0))
    assert bar.text == fmt(bar.length, 0, "µm") and bar.text.startswith("20")
    view.plot.setXRange(0, 10, padding=0)
    qtbot.waitUntil(lambda: bar.length < 5)
    assert bar.text == fmt(bar.length, 0, "µm")
    view.plot.setXRange(0, 1, padding=0)
    qtbot.waitUntil(lambda: bar.length < 0.5)
    assert bar.text == fmt(0.2, 1, "µm") and "," in bar.text
    view.clear_image()
    assert not bar.isVisible()


# ---------------------------------------------------------------------------------- profiles
def test_several_profiles_with_names_and_removal(qtbot):
    view = ImageView()
    qtbot.addWidget(view)
    view.set_image(np.tile(np.arange(10.0), (10, 1)))
    changed, moved = [], []
    view.profile_changed.connect(changed.append)
    view.profile_moved.connect(lambda name, values: moved.append(name))
    first = view.add_line_profile((0.0, 5.0), (9.0, 5.0))
    second = view.add_line_profile((0.0, 2.0), (4.0, 2.0), name="2", color="r")
    assert view.profile is first and first.name == "1" and second.name == "2"
    assert set(view.profiles()) == {"1", "2"} and len(changed) == 1  # only the default profile
    assert moved == ["1", "2"]
    distance, values = view.profile_values("2")
    assert distance[-1] == pytest.approx(4.0) and values[-1] == pytest.approx(4.0)
    assert _flat(view.profile_endpoints("2")) == pytest.approx([0.0, 2.0, 4.0, 2.0])
    view.set_profile_endpoints((1.0, 1.0), (3.0, 1.0), name="2")
    assert _flat(view.profile_endpoints("2")) == pytest.approx([1.0, 1.0, 3.0, 1.0])
    assert len(changed) == 1  # moving profile 2 leaves profile_changed alone
    replaced = view.add_line_profile((0.0, 0.0), (1.0, 0.0), name="2")
    assert view.profiles()["2"] is replaced and second.scene() is None
    view.remove_profile("2")
    assert set(view.profiles()) == {"1"}
    view.remove_profile("1")
    assert view.profile is None and view.profile_values() is None
    with pytest.raises(KeyError):
        view.remove_profile("7")


def test_profile_moved_is_live_and_throttled(qtbot):
    view = ImageView()
    qtbot.addWidget(view)
    view.set_image(np.tile(np.arange(10.0), (10, 1)))
    roi = view.add_line_profile((0.0, 5.0), (9.0, 5.0), name="A")
    moved = []
    view.profile_moved.connect(lambda name, values: moved.append((name, values[0][-1])))
    handle = roi.getHandles()[1]
    roi.movePoint(handle, QPointF(8.0, 5.0), finish=False)  # live, first one passes at once
    assert len(moved) == 1 and moved[0][1] == pytest.approx(8.0)
    roi.movePoint(handle, QPointF(7.0, 5.0), finish=False)  # within 1/30 s: held back
    roi.movePoint(handle, QPointF(6.0, 5.0), finish=False)
    assert len(moved) == 1
    qtbot.waitUntil(lambda: len(moved) == 2, timeout=1000)
    assert moved[-1][1] == pytest.approx(6.0)  # the newest position, once
    qtbot.wait(80)
    assert len(moved) == 2


def test_profile_marks_and_band_edges(qtbot):
    view = ImageView(tokens=LIGHT)
    qtbot.addWidget(view)
    view.set_image(np.zeros((20, 20)))
    roi = view.add_line_profile((0.0, 10.0), (10.0, 10.0), width=2.0, show_band=True)
    assert _rgb(roi.pen.color()) == parse_hex(LIGHT.overlay_accent)
    view.set_profile_marks("1", [2.0, 8.0])
    assert view.profile_marks("1") == (2.0, 8.0)
    xs, ys = view.profile_mark_item("1").getData()
    assert list(xs) == pytest.approx([2.0, 2.0, 8.0, 8.0])
    assert ys[0] < 10.0 < ys[1]
    lower, upper = view.profile_band_items("1")
    assert list(lower.getData()[1]) == pytest.approx([9.0, 9.0])
    assert list(upper.getData()[1]) == pytest.approx([11.0, 11.0])
    view.set_profile_endpoints((0.0, 4.0), (10.0, 4.0))
    xs, ys = view.profile_mark_item("1").getData()
    assert ys[0] < 4.0 < ys[1]  # marks follow the line
    view.set_profile_marks("1", [])
    assert view.profile_marks("1") == () and not view.profile_mark_item("1").isVisible()
    with pytest.raises(KeyError):
        view.set_profile_marks("9", [1.0])


# ------------------------------------------------------------------------------------- tools
def test_tools_switch_modes_and_draw(qtbot):
    view = _shown(qtbot, ImageView())
    view.set_image(np.zeros((50, 50)))
    tools, rects, lines = [], [], []
    view.tool_changed.connect(tools.append)
    view.rect_selected.connect(rects.append)
    view.line_drawn.connect(lines.append)
    vb = view.plot.vb
    view.set_tool("rect")
    assert view.rect_selection and view.tool == "rect"
    vb.mouseDragEvent(_Drag(vb, (30.0, 25.0), (10.0, 5.0), finish=True))
    assert rects[0] == pytest.approx((10.0, 5.0, 20.0, 20.0), abs=0.2)
    view.set_tool("line")
    assert not view.rect_selection
    vb.mouseDragEvent(_Drag(vb, (5.0, 5.0), (25.0, 5.0), finish=False))
    assert vb.line_preview.isVisible() and lines == []
    vb.mouseDragEvent(_Drag(vb, (5.0, 5.0), (25.0, 5.0), finish=True))
    assert not vb.line_preview.isVisible()
    (start, end), = lines
    assert _flat((start, end)) == pytest.approx([5.0, 5.0, 25.0, 5.0], abs=0.2)
    assert _flat(view.profile_endpoints()) == pytest.approx(_flat((start, end)))
    view.set_tool("split")
    assert view.tool == "split" and not view.rect_selection and not vb.drawing_line
    view.set_tool("split")  # no change, no signal
    view.set_tool("pan")
    assert tools == ["rect", "line", "split", "pan"]
    with pytest.raises(ValueError):
        view.set_tool("lasso")


# ------------------------------------------------------------------------------------- links
def test_link_levels_and_profiles_and_unlink(qtbot):
    a, b = ImageView(), ImageView(colorbar="slim")
    for view in (a, b):
        qtbot.addWidget(view)
        view.set_image(np.arange(100.0).reshape(10, 10))
    a.link(b, levels=True, profile=True)
    a.set_levels(10.0, 20.0)
    assert b.levels() == pytest.approx((10.0, 20.0))
    assert b.colorbar.levels == pytest.approx((10.0, 20.0))
    b.set_levels(0.0, 5.0)
    assert a.levels() == pytest.approx((0.0, 5.0))
    a.add_line_profile((0.0, 1.0), (5.0, 1.0), name="cut")
    assert "cut" in b.profiles()
    a.set_profile_endpoints((1.0, 2.0), (6.0, 2.0), name="cut")
    assert _flat(b.profile_endpoints("cut")) == pytest.approx([1.0, 2.0, 6.0, 2.0])
    b.remove_profile("cut")
    assert "cut" not in a.profiles()
    a.plot.setXRange(0, 3, padding=0)
    assert b.plot.viewRange()[0] == pytest.approx([0, 3], abs=1e-6)
    a.unlink(b)
    a.set_levels(1.0, 2.0)
    assert b.levels() == pytest.approx((0.0, 5.0))
    a.plot.setXRange(0, 7, padding=0)
    assert b.plot.viewRange()[0] == pytest.approx([0, 3], abs=1e-6)
    a.add_line_profile((0.0, 1.0), (5.0, 1.0), name="cut")
    assert "cut" not in b.profiles()


def test_link_profile_copies_existing_profiles(qtbot):
    a, b = ImageView(), ImageView()
    for view in (a, b):
        qtbot.addWidget(view)
        view.set_image(np.zeros((10, 10)))
    a.add_line_profile((0.0, 1.0), (5.0, 1.0), width=1.0)
    a.link(b, profile=True)
    assert b.profile is not None and b.profile.width == 1.0
    assert _flat(b.profile_endpoints()) == pytest.approx(_flat(a.profile_endpoints()))


# ------------------------------------------------------------------------------------ readout
def test_readout_uses_the_locale(qtbot, language):
    language("de")
    view = ImageView()
    qtbot.addWidget(view)
    view.set_image(np.full((4, 4), 3.5), pixel_um=(0.5, 0.5), unit="rad")
    text = view.readout_text(1.25, 0.5)
    assert fmt(1.25, 3, "µm") in text and fmt(0.5, 3, "µm") in text and "3,5" in text
    assert "rad" in text
    language("en")
    assert "3.5" in view.readout_text(1.25, 0.5)
    assert "value" not in view.readout_text(100.0, 100.0)  # outside the image: no value


_KEPT = []  # widgets found in a cycle, never collected


def _freed_without_the_cycle_collector(make) -> bool:
    """True when the widget made by ``make`` is freed by reference counting alone.

    A Python reference cycle through a live, Python-owned widget lets the cycle collector free
    the wrapper later, in any order; Qt then deletes children twice and corrupts the heap
    (0xc0000374 on Windows). So no widget of the library may sit in such a cycle.
    """
    import gc
    import weakref

    gc.collect()
    gc.disable()
    try:
        widget = make()
        ref = weakref.ref(widget)
        del widget
        if ref() is None:
            return True
        _KEPT.append(ref())  # keep the cycle reachable: the test fails instead of crashing
        return False
    finally:
        gc.enable()


@pytest.mark.parametrize("colorbar", ["histogram", "slim", "none"])
def test_image_view_is_not_held_in_a_reference_cycle(qtbot, colorbar):
    def make():
        view = ImageView(colorbar=colorbar, scale_bar=True)
        view.resize(300, 200)
        view.show()
        view.set_image(np.zeros((8, 8)), unit="rad")
        view.add_line_profile((1, 1), (6, 6), name="2")
        view.set_tool("line")
        qtbot.waitExposed(view)
        return view

    assert _freed_without_the_cycle_collector(make)


def test_linked_views_do_not_keep_each_other_alive(qtbot):
    keep = ImageView()
    qtbot.addWidget(keep)
    keep.set_image(np.zeros((8, 8)))
    keep.add_line_profile((1, 1), (6, 6))

    def make():
        other = ImageView()
        other.set_image(np.ones((8, 8)))
        keep.link(other, levels=True, profile=True)
        return other

    assert _freed_without_the_cycle_collector(make)
    keep.set_levels(0.0, 2.0)  # the freed partner is skipped
    keep.add_line_profile((2, 2), (5, 5), name="2")
    assert keep.levels() == pytest.approx((0.0, 2.0)) and set(keep.profiles()) == {"1", "2"}
