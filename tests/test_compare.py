"""Split view and filmstrip (Q15)."""

import numpy as np
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")
pytest.importorskip("pyqtgraph")

import pyqtgraph as pg  # noqa: E402
from PySide6.QtCore import QPoint, QPointF, Qt  # noqa: E402

from nfqt.compare import SplitImageView  # noqa: E402
from nfqt.filmstrip import Filmstrip, FilmItem  # noqa: E402
from nfqt.theme import teal_colormap  # noqa: E402
from nfqt.tokens import LIGHT, parse_hex  # noqa: E402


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


def _split(qtbot, **kwargs):
    split = SplitImageView(**kwargs)
    qtbot.addWidget(split)
    split.resize(500, 400)
    split.show()
    qtbot.waitExposed(split)
    return split


# --------------------------------------------------------------------------------- split view
def test_split_shows_the_right_image_right_of_the_divider(qtbot):
    split = _split(qtbot)
    left, right = np.zeros((20, 40)), np.ones((20, 40))
    split.set_images(left, right, pixel_um=(0.5, 0.5), unit="rad", levels=(0.0, 1.0))
    assert split.split() == pytest.approx(0.5)
    rect = split.view.image_item.mapRectToParent(split.view.image_item.boundingRect())
    assert split.divider.value() == pytest.approx(rect.center().x())
    clip = split.clip_rect()
    assert clip.left() == pytest.approx(split.divider.value())
    assert clip.right() == pytest.approx(rect.right())
    right_rect = split.right_item.mapRectToScene(split.right_item.boundingRect())
    left_rect = split.view.image_item.mapRectToScene(split.view.image_item.boundingRect())
    assert right_rect == left_rect  # same geometry
    assert split.right_item.getLevels() == pytest.approx((0.0, 1.0))
    split.set_split(0.25)
    assert split.split() == pytest.approx(0.25)
    assert split.clip_rect().left() == pytest.approx(rect.left() + 0.25 * rect.width())
    with pytest.raises(ValueError):
        split.set_images(left, np.ones((10, 40)))
    with pytest.raises(ValueError):
        split.set_split(1.5)


def test_dragging_the_handle_moves_the_divider_and_emits(qtbot):
    split = _split(qtbot)
    split.set_images(np.zeros((20, 40)), np.ones((20, 40)))  # x from -0.5 to 39.5
    moved = []
    split.split_moved.connect(moved.append)
    vb = split.view.plot.vb
    split.set_split(0.5)
    assert moved == []  # set_split is silent
    event = _Drag(vb, (19.5, 10.0), (9.5, 10.0), finish=False)
    split.handle.mouseDragEvent(event)
    assert event.accepted and split.split() == pytest.approx(0.25, abs=0.01)
    split.handle.mouseDragEvent(_Drag(vb, (19.5, 10.0), (100.0, 10.0), finish=True))
    assert split.split() == pytest.approx(1.0)  # kept inside the image
    assert moved[0] == pytest.approx(0.25, abs=0.01) and moved[-1] == pytest.approx(1.0)
    split.divider.setValue(29.5)  # a drag of the line itself
    assert moved[-1] == pytest.approx(0.75)


def test_labels_handle_and_single_image(qtbot):
    split = _split(qtbot, tokens=LIGHT)
    split.set_images(np.zeros((20, 40)), np.ones((20, 40)))
    split.set_labels("Before 18.4 µm", "Now 27.6 µm")
    left_tag, right_tag = split.left_tag, split.right_tag
    assert left_tag.text == "Before 18.4 µm" and right_tag.text == "Now 27.6 µm"
    assert right_tag.style == "accent" and left_tag.style == "light"
    assert left_tag.isVisible() and right_tag.isVisible() and split.handle.isVisible()
    handle_x = split.handle.pos().x()
    assert left_tag.pos().x() + left_tag.boundingRect().width() < handle_x
    assert right_tag.pos().x() > handle_x
    split.set_labels("Raw", "Unwrapped", right_accent=False)
    assert split.right_tag.style == "light"
    split.set_split(0.75)
    assert split.handle.pos().x() > handle_x  # follows the divider
    split.set_images(np.zeros((20, 40)), None)
    for item in (split.divider, split.handle, split.left_tag, split.right_tag, split.right_item):
        assert not item.isVisible()
    split.set_images(np.zeros((20, 40)), np.ones((20, 40)))
    assert split.divider.isVisible() and split.handle.isVisible()


def test_right_image_follows_the_colour_map_and_levels(qtbot):
    split = _split(qtbot, colorbar="slim")
    teal = teal_colormap()
    split.set_images(np.zeros((8, 8)), np.ones((8, 8)), cmap=teal, levels=(0.0, 2.0))
    assert np.array_equal(split.right_item.lut, teal.getLookupTable(nPts=512))
    split.view.set_levels(-1.0, 1.0)
    assert split.right_item.getLevels() == pytest.approx((-1.0, 1.0))
    hist = _split(qtbot)
    hist.set_images(np.zeros((8, 8)), np.ones((8, 8)), cmap=teal)
    lut = hist.right_item.lut
    assert tuple(lut[0][:3]) == parse_hex("#0a1b21") and tuple(lut[-1][:3]) == parse_hex("#f4f1cb")


def test_split_hint_is_optional(qtbot):
    split = _split(qtbot, hint="")
    split.set_images(np.zeros((8, 8)), np.ones((8, 8)))
    assert split.hint_item is None
    default = _split(qtbot)
    default.set_images(np.zeros((8, 8)), np.ones((8, 8)))
    assert default.hint_item.text == "Drag the divider" and default.hint_item.isVisible()


# ---------------------------------------------------------------------------------- filmstrip
def _items():
    return [FilmItem(key=z, image=np.full((10, 20), z), caption=f"{z:g}", selected=(z == 25))
            for z in (10, 15, 20, 25, 30)]


def _strip(qtbot, width=1000, height=120):
    strip = Filmstrip()
    qtbot.addWidget(strip)
    strip.resize(width, height)
    strip.show()
    qtbot.waitExposed(strip)
    return strip


def test_filmstrip_aligns_thumbnails_with_the_ruler_and_reports_clicks(qtbot):
    strip = _strip(qtbot)
    strip.set_items(_items())
    assert [item.key for item in strip.items()] == [10, 15, 20, 25, 30]
    evenly = [strip.item_rect(z).center().x() for z in (10, 15, 20, 25, 30)]
    assert evenly == pytest.approx([100, 300, 500, 700, 900], abs=1.5)
    strip.set_positions([10, 15, 20, 25, 30], (-5.0, 45.0))
    centres = [strip.item_rect(z).center().x() for z in (10, 15, 20, 25, 30)]
    assert centres == pytest.approx([300, 400, 500, 600, 700], abs=1.5)
    rect = strip.item_rect(20)
    assert rect.width() == pytest.approx(2 * rect.height(), abs=2)  # aspect of a 10 × 20 image
    strip.set_positions([10, 15, 20, 25, 30], (-5.0, 45.0), margins_px=(100, 100))
    assert strip.item_rect(20).center().x() == pytest.approx(500, abs=1.5)
    assert strip.item_rect(10).center().x() == pytest.approx(100 + 800 * 15 / 50, abs=1.5)
    rects = [strip.item_rect(z) for z in (10, 15, 20, 25, 30)]
    assert not any(r.intersects(s) for r, s in zip(rects, rects[1:]))  # never overlap
    assert len({(r.width(), r.height()) for r in rects}) == 1  # one size for all
    clicked = []
    strip.clicked.connect(clicked.append)
    qtbot.mouseClick(strip, Qt.LeftButton, pos=strip.item_rect(15).center())
    qtbot.mouseClick(strip, Qt.LeftButton, pos=QPoint(2, 2))  # nothing there
    assert clicked == [15]
    with pytest.raises(ValueError):
        strip.set_positions([1, 2], (0.0, 10.0))  # one per item
    with pytest.raises(ValueError):
        strip.set_positions([1, 2, 3, 4, 5], (10.0, 10.0))


def test_filmstrip_marks_the_selected_thumbnail_and_uses_the_colour_map(qtbot):
    strip = _strip(qtbot)
    strip.set_cmap(teal_colormap())
    strip.set_items(_items())
    assert strip.levels == (10.0, 30.0)  # common to all thumbnails
    image = strip.grab().toImage()
    rect = strip.item_rect(25)
    frame = image.pixelColor(rect.left() - 1, rect.center().y())
    assert (frame.red(), frame.green(), frame.blue()) == parse_hex(LIGHT.accent)
    inside = image.pixelColor(strip.item_rect(10).center())
    assert (inside.red(), inside.green(), inside.blue()) == parse_hex("#0a1b21")  # lowest level
    inside = image.pixelColor(strip.item_rect(30).center())
    assert (inside.red(), inside.green(), inside.blue()) == parse_hex("#f4f1cb")


def test_filmstrip_keyboard_and_rgb_items(qtbot):
    strip = _strip(qtbot)
    strip.set_items([FilmItem("a", np.zeros((4, 4, 3), dtype=np.uint8)),
                     FilmItem("b", np.exp(1j * np.ones((4, 4)))), FilmItem("c", np.ones((4, 4)))])
    clicked = []
    strip.clicked.connect(clicked.append)
    strip.setFocus()
    qtbot.keyClick(strip, Qt.Key_Right)
    qtbot.keyClick(strip, Qt.Key_Return)
    qtbot.keyClick(strip, Qt.Key_Right)
    qtbot.keyClick(strip, Qt.Key_Space)
    assert clicked == ["b", "c"]
    assert strip.focusPolicy() == Qt.StrongFocus
    strip.set_items([])
    assert strip.items() == [] and strip.levels is None
    with pytest.raises(KeyError):
        strip.item_rect("a")
    with pytest.raises(ValueError):
        strip.set_items([FilmItem("x", np.zeros(5))])
    assert isinstance(teal_colormap(), pg.ColorMap)


_KEPT = []  # widgets found in a cycle, never collected


def _freed_without_the_cycle_collector(make) -> bool:
    """True when the widget made by ``make`` is freed by reference counting alone (see
    test_image_ext: a cycle through a live widget corrupts the heap when it is collected)."""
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


def test_split_view_and_filmstrip_are_not_held_in_reference_cycles(qtbot):
    def make_split():
        split = SplitImageView(colorbar="slim")
        split.resize(300, 200)
        split.show()
        split.set_images(np.zeros((8, 8)), np.ones((8, 8)))
        split.set_labels("Before", "Now")
        qtbot.waitExposed(split)
        return split

    def make_strip():
        strip = Filmstrip()
        strip.resize(300, 100)
        strip.show()
        strip.set_items(_items())
        strip.set_positions([10, 15, 20, 25, 30], (0.0, 40.0))
        qtbot.waitExposed(strip)
        return strip

    assert _freed_without_the_cycle_collector(make_split)
    assert _freed_without_the_cycle_collector(make_strip)
