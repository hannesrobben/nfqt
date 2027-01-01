"""SideSheet and TileBar: footer signals, Esc / Ctrl+Enter, overlay, pop-out, preview badge and
the stage tiles (offscreen)."""

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QColor  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import (QGraphicsDropShadowEffect, QLineEdit, QVBoxLayout,  # noqa: E402
                               QWidget)

from nfqt.controls import MIN_TARGET_PX, Badge, RulerSlider  # noqa: E402
from nfqt.sheets import SideSheet, TileBar  # noqa: E402
from nfqt.tokens import LIGHT  # noqa: E402

CTRL = Qt.KeyboardModifier.ControlModifier
TILES = [("acquisition", "Acquisition", "632.8 nm, 40×/0.65"),
         ("spectrum", "Spectrum", "calibrated order, Tukey 0.18"),
         ("propagation", "Propagation", "angular spectrum, padding 2×"),
         ("phase", "Phase", "unwrapped, 5 terms"),
         ("height", "Height", "Δn 0.097"),
         ("measure", "Measure", "4 objects, 1 profile")]


class Recorder:
    def __init__(self, signal):
        self.calls = []
        signal.connect(lambda *args: self.calls.append(args))


def _host(qtbot, width=1100, height=700):
    host = QWidget()
    qtbot.addWidget(host)
    host.resize(width, height)
    host.show()
    qtbot.waitExposed(host)
    host.activateWindow()
    QTest.qWaitForWindowActive(host)
    return host


def _sheet(qtbot, host=None, **kwargs):
    sheet = SideSheet("Filter spectrum", **kwargs)
    qtbot.addWidget(sheet)
    field = QLineEdit()
    sheet.body_layout().addWidget(field)
    if host is not None:
        sheet.attach(host)
    return sheet, field


# ---------------------------------------------------------------- SideSheet


def test_sheet_frame_texts_and_body(qtbot):
    sheet, field = _sheet(qtbot, footer_link="Keep as variant")
    assert sheet.title() == "Filter spectrum"
    assert isinstance(sheet.body_layout(), QVBoxLayout)
    assert field.parentWidget() is not None and sheet.isAncestorOf(field)
    assert sheet.apply_button.text() == "Apply" and sheet.apply_button.property("kind") == "primary"
    assert sheet.cancel_button.text() == "Cancel"
    assert sheet.reset_button.text() == "Reset"
    assert sheet.link_button.text() == "Keep as variant"
    assert sheet.close_button.accessibleName() == "Close"
    plain, _ = _sheet(qtbot)
    assert plain.link_button is None
    sheet.set_title("Propagation")
    assert sheet.title() == "Propagation"
    for button in (sheet.apply_button, sheet.cancel_button, sheet.reset_button,
                   sheet.link_button, sheet.close_button):
        assert max(button.sizeHint().height(), button.minimumHeight()) >= MIN_TARGET_PX
    with pytest.raises(ValueError):
        SideSheet("x", width_px=0)


def test_sheet_footer_signals(qtbot):
    host = _host(qtbot)
    sheet, _ = _sheet(qtbot, host, footer_link="Save as profile")
    apply_, cancel, reset, link, closed = (Recorder(s) for s in (
        sheet.apply_requested, sheet.cancel_requested, sheet.reset_requested,
        sheet.link_requested, sheet.closed))
    qtbot.mouseClick(sheet.apply_button, Qt.MouseButton.LeftButton)
    qtbot.mouseClick(sheet.reset_button, Qt.MouseButton.LeftButton)
    qtbot.mouseClick(sheet.link_button, Qt.MouseButton.LeftButton)
    assert (len(apply_.calls), len(reset.calls), len(link.calls)) == (1, 1, 1)
    assert sheet.isVisible() and closed.calls == []  # apply leaves closing to the host
    qtbot.mouseClick(sheet.cancel_button, Qt.MouseButton.LeftButton)
    assert len(cancel.calls) == 1 and len(closed.calls) == 1 and not sheet.isVisible()


def test_sheet_close_button_cancels(qtbot):
    host = _host(qtbot)
    sheet, _ = _sheet(qtbot, host)
    cancel, closed = Recorder(sheet.cancel_requested), Recorder(sheet.closed)
    qtbot.mouseClick(sheet.close_button, Qt.MouseButton.LeftButton)
    assert len(cancel.calls) == 1 and len(closed.calls) == 1 and not sheet.isVisible()


def test_sheet_escape_cancels_and_ctrl_enter_applies(qtbot):
    host = _host(qtbot)
    sheet, field = _sheet(qtbot, host)
    apply_, cancel = Recorder(sheet.apply_requested), Recorder(sheet.cancel_requested)
    field.setFocus()
    qtbot.keyClick(field, Qt.Key.Key_Return, CTRL)
    qtbot.keyClick(field, Qt.Key.Key_Enter, CTRL)
    assert len(apply_.calls) == 2 and sheet.isVisible()
    qtbot.keyClick(field, Qt.Key.Key_Return)  # plain Enter is not Apply
    assert len(apply_.calls) == 2
    qtbot.keyClick(field, Qt.Key.Key_Escape)
    assert len(cancel.calls) == 1 and not sheet.isVisible()


def test_escape_in_a_slider_with_a_pending_drag_does_not_cancel(qtbot):
    host = _host(qtbot)
    sheet, _ = _sheet(qtbot, host)
    slider = RulerSlider(0, 10, step=1)
    sheet.body_layout().addWidget(slider)
    slider.setFocus()
    cancel = Recorder(sheet.cancel_requested)
    qtbot.keyPress(slider, Qt.Key.Key_Right)  # pending, not committed
    qtbot.keyClick(slider, Qt.Key.Key_Escape)
    assert cancel.calls == [] and slider.value() == 0
    qtbot.keyClick(slider, Qt.Key.Key_Escape)  # nothing pending: the sheet cancels
    assert len(cancel.calls) == 1


def test_sheet_attach_overlays_the_parent_with_a_shadow(qtbot):
    host = _host(qtbot)
    sheet, _ = _sheet(qtbot, host)
    margin = sheet.margin_px
    assert sheet.parentWidget() is host and sheet.isVisible() and not sheet.isWindow()
    assert sheet.geometry().x() == margin and sheet.geometry().y() == margin
    assert sheet.width() == LIGHT.sheet_px == 466
    assert sheet.height() == host.height() - 2 * margin
    assert isinstance(sheet.graphicsEffect(), QGraphicsDropShadowEffect)
    host.resize(1100, 500)
    QTest.qWait(10)
    assert sheet.height() == 500 - 2 * margin
    sheet.attach(host, side="right")
    assert sheet.geometry().right() == host.width() - margin - 1
    host.resize(400, 500)  # narrow host: the sheet never sticks out
    QTest.qWait(10)
    assert sheet.width() <= 400 - 2 * margin
    with pytest.raises(ValueError):
        sheet.attach(host, side="top")
    sheet.detach()
    assert not sheet.isVisible() and sheet.graphicsEffect() is None


def test_sheet_pops_out_and_back(qtbot):
    host = _host(qtbot)
    sheet, _ = _sheet(qtbot, host)
    sheet.popout()
    assert sheet.is_floating() and sheet.isWindow() and sheet.isVisible()
    assert sheet.windowFlags() & Qt.WindowType.Tool
    assert sheet.windowTitle() == "Filter spectrum"
    assert sheet.graphicsEffect() is None
    sheet.popin()
    assert not sheet.is_floating() and not sheet.isWindow() and sheet.parentWidget() is host
    assert sheet.isVisible()
    sheet.popout()
    cancel, closed = Recorder(sheet.cancel_requested), Recorder(sheet.closed)
    sheet.close()  # the window manager closes the floating window: cancel
    assert len(cancel.calls) == 1 and len(closed.calls) == 1
    assert not sheet.isVisible() and not sheet.is_floating()


def test_preview_badge(qtbot):
    host = _host(qtbot)
    view = QWidget(host)
    view.setGeometry(480, 0, 600, 600)
    view.show()
    sheet, _ = _sheet(qtbot, host)
    badge = sheet.badge()
    assert isinstance(badge, Badge) and badge.text() == sheet.badge_text
    assert sheet.badge_text == "Preview, not applied yet"
    sheet.set_badge_visible(True)  # not placed yet: never a window of its own
    assert not badge.isVisible() and not badge.isWindow() and sheet.badge_visible()
    sheet.place_badge(view)
    assert badge.parentWidget() is view and badge.isVisible()
    assert badge.geometry().right() == view.width() - sheet.badge_margin_px - 1
    assert badge.geometry().y() == sheet.badge_margin_px
    sheet.set_badge_visible(False)
    assert not badge.isVisible()
    sheet.set_badge_visible(True)
    sheet.cancel()
    assert not badge.isVisible() and not sheet.badge_visible()  # the preview ended


def test_sheet_renders(qtbot):
    host = _host(qtbot)
    sheet, _ = _sheet(qtbot, host, footer_link="Keep as variant")
    image = sheet.grab().toImage()
    assert image.pixelColor(image.width() // 2, image.height() // 2) == QColor(LIGHT.surface)


# ---------------------------------------------------------------- TileBar


def _bar(qtbot, width=1440):
    bar = TileBar()
    qtbot.addWidget(bar)
    bar.set_tiles(TILES)
    bar.resize(width, LIGHT.stage_bar_px)
    bar.show()
    qtbot.waitExposed(bar)
    bar.activateWindow()
    QTest.qWaitForWindowActive(bar)
    return bar


def test_tiles_share_the_width(qtbot):
    bar = _bar(qtbot)
    assert bar.keys() == [k for k, _, _ in TILES]
    widths = [bar.tile(k).width() for k in bar.keys()]
    assert max(widths) - min(widths) <= 1 and sum(widths) >= 1440 - 6
    assert bar.height() == LIGHT.stage_bar_px
    assert bar.tile("phase").title() == "Phase"
    assert bar.tile("phase").summary() == "unwrapped, 5 terms"
    assert bar.tile("phase").accessibleName() == "Phase"
    assert bar.tile("phase").accessibleDescription() == "unwrapped, 5 terms"


def test_tile_click_and_popout(qtbot):
    bar = _bar(qtbot)
    clicked, popout = Recorder(bar.tile_clicked), Recorder(bar.popout_clicked)
    tile = bar.tile("spectrum")
    qtbot.mouseClick(tile, Qt.MouseButton.LeftButton, pos=tile.rect().center())
    assert clicked.calls == [("spectrum",)] and popout.calls == []
    button = tile.popout_button
    assert button.width() >= MIN_TARGET_PX and button.height() >= MIN_TARGET_PX
    assert "Spectrum" in button.accessibleName()
    qtbot.mouseClick(button, Qt.MouseButton.LeftButton)
    assert popout.calls == [("spectrum",)] and clicked.calls == [("spectrum",)]


def test_tile_active_summary_and_keyboard(qtbot):
    bar = _bar(qtbot)
    clicked = Recorder(bar.tile_clicked)
    bar.set_active("spectrum")
    assert bar.active() == "spectrum" and bar.tile("spectrum").is_active()
    image = bar.tile("spectrum").grab().toImage()
    assert image.pixelColor(4, 4) == QColor(LIGHT.ink)
    image = bar.tile("phase").grab().toImage()
    assert image.pixelColor(4, 4) == QColor(LIGHT.chrome)
    bar.set_summary("height", "–")
    assert bar.tile("height").summary() == "–"
    with pytest.raises(KeyError):
        bar.set_summary("nope", "x")
    with pytest.raises(KeyError):
        bar.set_active("nope")
    bar.set_active(None)
    assert bar.active() is None
    first = bar.tile("acquisition")
    first.setFocus()
    qtbot.keyClick(first, Qt.Key.Key_Right)
    assert bar.tile("spectrum").hasFocus()
    qtbot.keyClick(bar.tile("spectrum"), Qt.Key.Key_Return)
    qtbot.keyClick(bar.tile("spectrum"), Qt.Key.Key_Space)
    assert clicked.calls == [("spectrum",), ("spectrum",)]
    qtbot.keyClick(bar.tile("spectrum"), Qt.Key.Key_End)
    assert bar.tile("measure").hasFocus()
    qtbot.keyClick(bar.tile("measure"), Qt.Key.Key_Right)  # no wrap
    assert bar.tile("measure").hasFocus()
    with pytest.raises(ValueError):
        bar.set_tiles([("a", "A", ""), ("a", "B", "")])


# ---------------------------------------------------------------- reference cycles (rule 7)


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


def test_tile_bar_is_not_held_in_a_reference_cycle(qtbot):
    calls = []

    def make():
        bar = TileBar(TILES)
        bar.resize(1200, LIGHT.stage_bar_px)
        bar.show()
        bar.tile_clicked.connect(calls.append)
        bar.popout_clicked.connect(calls.append)
        bar.tile("phase").click()
        bar.tile("phase").popout_button.click()
        bar.set_tiles(TILES[:3])  # replaced tiles go through deleteLater
        bar.set_active("spectrum")
        bar.grab()
        return bar

    assert _freed_without_the_cycle_collector(make)
    assert calls == ["phase", "phase"]


def test_side_sheet_is_not_held_in_a_reference_cycle(qtbot):
    def make():
        sheet = SideSheet("Filter spectrum")
        sheet.body_layout().addWidget(QLineEdit())
        sheet.show()
        return sheet

    assert _freed_without_the_cycle_collector(make)
