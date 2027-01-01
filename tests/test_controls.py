"""Controls of the redesign: signals, keyboard with Shift fine steps, handles that never cross,
refused input, locale number text and click targets (offscreen)."""

import numpy as np
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from PySide6.QtCore import QEvent, QLocale, QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QImage, QMouseEvent, QWheelEvent  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

from nfqt.controls import (MIN_TARGET_PX, Badge, CardOption, ChoiceCards, DualRuler,  # noqa: E402
                           IconButton, LinkButton, NumberField, PinButton, RangeRuler,
                           RulerSlider, SegmentedControl, SignedBar, nice_step, qcolor)
from nfqt.tokens import LIGHT  # noqa: E402

SHIFT = Qt.KeyboardModifier.ShiftModifier
NONE = Qt.KeyboardModifier.NoModifier
NBSP = " "


@pytest.fixture
def german():
    """German default locale for the test; the previous default is restored afterwards."""
    saved = QLocale()
    QLocale.setDefault(QLocale(QLocale.Language.German, QLocale.Country.Germany))
    yield
    QLocale.setDefault(saved)


@pytest.fixture
def english():
    saved = QLocale()
    QLocale.setDefault(QLocale(QLocale.Language.English, QLocale.Country.UnitedKingdom))
    yield
    QLocale.setDefault(saved)


def _show(qtbot, widget, width=400):
    qtbot.addWidget(widget)
    widget.resize(width, max(widget.sizeHint().height(), 40))
    widget.show()
    qtbot.waitExposed(widget)
    widget.activateWindow()
    QTest.qWaitForWindowActive(widget)
    widget.setFocus()
    return widget


def _mouse(widget, kind, x, y=None, modifiers=NONE):
    """Send a mouse press, move or release with explicit buttons and modifiers."""
    kinds = {"press": QEvent.Type.MouseButtonPress, "move": QEvent.Type.MouseMove,
             "release": QEvent.Type.MouseButtonRelease}
    y = widget.height() / 2 if y is None else y
    left = Qt.MouseButton.LeftButton
    button = Qt.MouseButton.NoButton if kind == "move" else left
    buttons = Qt.MouseButton.NoButton if kind == "release" else left
    pos = QPointF(x, y)
    event = QMouseEvent(kinds[kind], pos, widget.mapToGlobal(pos), button, buttons, modifiers)
    QApplication.sendEvent(widget, event)


def _wheel(widget, notches, modifiers=NONE):
    pos = QPointF(widget.width() / 2, widget.height() / 2)
    event = QWheelEvent(pos, widget.mapToGlobal(pos), QPoint(0, 0), QPoint(0, int(120 * notches)),
                        Qt.MouseButton.NoButton, modifiers, Qt.ScrollPhase.NoScrollPhase, False)
    QApplication.sendEvent(widget, event)


class Recorder:
    def __init__(self, signal):
        self.calls = []
        signal.connect(lambda *args: self.calls.append(args))


# ---------------------------------------------------------------- helpers


def test_nice_step_and_qcolor():
    assert nice_step(50, 10) == 5
    assert nice_step(4.6, 5) == 1
    assert nice_step(0.9, 9) == pytest.approx(0.1)
    assert nice_step(13, 5) == 5
    assert qcolor("accent") == QColor(LIGHT.accent)
    assert qcolor("#23787A") == QColor("#23787A")
    scrim = qcolor("scrim")
    assert scrim.alpha() == round(0.55 * 255)
    with pytest.raises(ValueError):
        qcolor("no such colour")


# ---------------------------------------------------------------- RulerSlider


def _z_slider(qtbot, **kwargs):
    args = dict(step=0.1, fine_step=0.01, decimals=2, unit="µm", show_buttons=True,
                large_value=True)
    args.update(kwargs)
    slider = RulerSlider(-5, 45, **args)
    _show(qtbot, slider)
    slider.set_value(18.4)
    return slider


def test_ruler_slider_rejects_bad_arguments():
    with pytest.raises(ValueError):
        RulerSlider(1, 1, step=0.1)
    with pytest.raises(ValueError):
        RulerSlider(0, 1, step=0)
    with pytest.raises(ValueError):
        RulerSlider(0, 1, step=0.1, fine_step=0.2)
    with pytest.raises(ValueError):
        RulerSlider(0, 1, step=0.1, fine_step=0)


def test_ruler_slider_set_value_is_silent_unless_asked(qtbot):
    slider = _z_slider(qtbot)
    changed, committed = Recorder(slider.value_changed), Recorder(slider.value_committed)
    slider.set_value(20)
    assert slider.value() == 20 and changed.calls == [] and committed.calls == []
    slider.set_value(99)  # clamped
    assert slider.value() == 45
    slider.set_value(18.4, emit=True)
    assert changed.calls == [(18.4,)] and committed.calls == [(45.0, 18.4)]
    slider.set_value(18.4049)
    assert slider.value() == 18.4  # rounded to the decimals


def test_ruler_slider_keyboard_steps_and_shift_fine_step(qtbot):
    slider = _z_slider(qtbot)
    changed, committed = Recorder(slider.value_changed), Recorder(slider.value_committed)
    qtbot.keyClick(slider, Qt.Key.Key_Right)
    assert slider.value() == pytest.approx(18.5)
    assert changed.calls == [(pytest.approx(18.5),)]
    assert committed.calls == [(18.4, pytest.approx(18.5))]
    qtbot.keyClick(slider, Qt.Key.Key_Right, SHIFT)
    assert slider.value() == pytest.approx(18.51)
    qtbot.keyClick(slider, Qt.Key.Key_Down, SHIFT)
    assert slider.value() == pytest.approx(18.5)
    qtbot.keyClick(slider, Qt.Key.Key_PageUp)
    assert slider.value() == pytest.approx(19.5)
    qtbot.keyClick(slider, Qt.Key.Key_PageDown)
    qtbot.keyClick(slider, Qt.Key.Key_Left)
    assert slider.value() == pytest.approx(18.4)
    qtbot.keyClick(slider, Qt.Key.Key_Home)
    assert slider.value() == -5
    n = len(committed.calls)
    qtbot.keyClick(slider, Qt.Key.Key_Left)  # at the limit: no change, no commit
    assert slider.value() == -5 and len(committed.calls) == n
    qtbot.keyClick(slider, Qt.Key.Key_End)
    assert slider.value() == 45
    assert committed.calls[-1] == (-5.0, 45.0)


def test_ruler_slider_held_key_commits_once_on_release(qtbot):
    slider = _z_slider(qtbot)
    committed = Recorder(slider.value_committed)
    for _ in range(3):
        qtbot.keyPress(slider, Qt.Key.Key_Right)
    assert committed.calls == []
    qtbot.keyRelease(slider, Qt.Key.Key_Right)
    assert committed.calls == [(18.4, pytest.approx(18.7))]


def test_ruler_slider_enter_commits_and_escape_reverts_a_pending_change(qtbot):
    slider = _z_slider(qtbot)
    committed = Recorder(slider.value_committed)
    qtbot.keyPress(slider, Qt.Key.Key_Right)
    qtbot.keyClick(slider, Qt.Key.Key_Return)
    assert committed.calls == [(18.4, pytest.approx(18.5))]
    changed = Recorder(slider.value_changed)
    qtbot.keyPress(slider, Qt.Key.Key_Right)
    qtbot.keyClick(slider, Qt.Key.Key_Escape)
    assert slider.value() == pytest.approx(18.5)
    assert changed.calls[-1] == (pytest.approx(18.5),)
    assert len(committed.calls) == 1


def test_ruler_slider_drag_is_live_and_commits_once_on_release(qtbot):
    slider = _z_slider(qtbot)
    track = slider.track
    changed, committed = Recorder(slider.value_changed), Recorder(slider.value_committed)
    _mouse(track, "press", track.x_for(30.0))
    assert slider.value() == pytest.approx(30.0, abs=0.1)
    _mouse(track, "move", track.x_for(35.0))
    _mouse(track, "move", track.x_for(40.0))
    assert committed.calls == []
    assert len(changed.calls) == 3
    assert slider.value() == pytest.approx(40.0, abs=0.1)
    _mouse(track, "release", track.x_for(40.0))
    assert committed.calls == [(18.4, slider.value())]
    # dragged values sit on the step grid
    assert round(slider.value() * 10) == pytest.approx(slider.value() * 10)


def test_ruler_slider_escape_during_a_drag_reopens_the_gesture(qtbot):
    slider = _z_slider(qtbot)
    track = slider.track
    committed = Recorder(slider.value_committed)
    _mouse(track, "press", track.x_for(20.0))
    _mouse(track, "move", track.x_for(30.0))
    qtbot.keyClick(slider, Qt.Key.Key_Escape)
    assert slider.value() == 18.4
    _mouse(track, "move", track.x_for(40.0))
    _mouse(track, "release", track.x_for(40.0))
    assert slider.value() == pytest.approx(40.0, abs=0.1)
    assert committed.calls == [(18.4, slider.value())]


def test_ruler_slider_wheel_then_drag_commits_once_with_the_final_value(qtbot):
    slider = _z_slider(qtbot)
    track = slider.track
    committed = Recorder(slider.value_committed)
    slider.setFocus()
    if not slider.hasFocus():
        pytest.skip("the offscreen platform gave no focus")
    _wheel(slider, 1)
    assert slider.value() == pytest.approx(18.5)
    _mouse(track, "press", track.x_for(20.0))
    qtbot.wait(600)  # longer than the wheel commit delay, button still held
    _mouse(track, "move", track.x_for(30.0))
    _mouse(track, "release", track.x_for(30.0))
    assert slider.value() == pytest.approx(30.0, abs=0.1)
    assert committed.calls == [(18.4, slider.value())]


def test_ruler_slider_shift_drag_moves_in_fine_steps(qtbot):
    slider = _z_slider(qtbot)
    track = slider.track
    x0 = track.x_for(18.4)
    _mouse(track, "press", x0, modifiers=SHIFT)
    assert slider.value() == 18.4  # a Shift press does not jump
    _mouse(track, "move", x0 + 30, modifiers=SHIFT)
    expected = 30 * track.units_per_px() * 0.01 / 0.1
    assert slider.value() - 18.4 == pytest.approx(expected, abs=0.01)
    assert abs(slider.value() - 18.4) < 1.0
    _mouse(track, "release", x0 + 30)
    assert slider.value() != pytest.approx(track.value_at(x0 + 30), abs=0.5)


def test_ruler_slider_wheel_needs_focus_and_shift_is_fine(qtbot):
    slider = _z_slider(qtbot)
    committed = Recorder(slider.value_committed)
    slider.setFocus()
    if not slider.hasFocus():
        pytest.skip("the offscreen platform gave no focus")
    _wheel(slider, 1)
    assert slider.value() == pytest.approx(18.5)
    _wheel(slider, -1, SHIFT)
    assert slider.value() == pytest.approx(18.49)
    with qtbot.waitSignal(slider.value_committed, timeout=2000):
        pass
    assert committed.calls == [(18.4, pytest.approx(18.49))]
    slider.clearFocus()
    _wheel(slider, 1)
    assert slider.value() == pytest.approx(18.49)


def test_ruler_slider_buttons_step_and_commit(qtbot):
    slider = _z_slider(qtbot)
    committed = Recorder(slider.value_committed)
    qtbot.mouseClick(slider.plus_button, Qt.MouseButton.LeftButton)
    assert committed.calls == [(18.4, pytest.approx(18.5))]
    qtbot.mouseClick(slider.minus_button, Qt.MouseButton.LeftButton, SHIFT)
    assert committed.calls[-1] == (pytest.approx(18.5), pytest.approx(18.49))
    assert slider.minus_button.height() >= MIN_TARGET_PX
    assert slider.plus_button.width() >= MIN_TARGET_PX
    assert slider.track.height() >= MIN_TARGET_PX


def test_ruler_slider_range_marks_and_text(qtbot, english):
    slider = _z_slider(qtbot)
    assert slider.value_text() == "18.40" + NBSP + "µm"
    assert slider.value_label.text() == slider.value_text()
    slider.set_range(0, 10)
    assert slider.value() == 10 and slider.minimum() == 0 and slider.maximum() == 10
    with pytest.raises(ValueError):
        slider.set_range(5, 5)
    slider.set_marks([(4.0, "Object 1", "ink"), (7.5, "Object 2", "series_2")])
    assert [m[0] for m in slider.marks()] == [4.0, 7.5]
    with pytest.raises(ValueError):
        slider.set_marks([(4.0, "bad", "nonsense")])
    slider.setObjectName("distance_z")
    slider.setAccessibleName("Distance z")
    assert slider.objectName() == "distance_z" and slider.accessibleName() == "Distance z"
    assert slider.value_text() in slider.accessibleDescription()
    assert not slider.grab().isNull()


def test_ruler_slider_uses_the_default_locale(qtbot, german):
    slider = _z_slider(qtbot)
    assert slider.value_text() == "18,40" + NBSP + "µm"
    assert slider.value_label.text() == "18,40" + NBSP + "µm"


def test_ruler_slider_without_value_or_buttons(qtbot):
    slider = RulerSlider(0, 1, step=0.01, show_value=False)
    qtbot.addWidget(slider)
    assert slider.value_label is None and slider.minus_button is None
    assert slider.fine_step == pytest.approx(0.001) and slider.value_decimals == 3


def test_ruler_slider_shows_more_decimals_only_when_needed(qtbot, german):
    slider = _z_slider(qtbot, decimals=1)
    assert slider.value_decimals == 2
    assert slider.value_text() == "18,4" + NBSP + "µm"
    qtbot.keyClick(slider, Qt.Key.Key_Right, SHIFT)
    assert slider.value() == pytest.approx(18.41)
    assert slider.value_text() == "18,41" + NBSP + "µm"


# ---------------------------------------------------------------- RangeRuler


def _range(qtbot):
    ruler = RangeRuler(-5, 45, step=0.2, decimals=1, unit="µm")
    _show(qtbot, ruler)
    ruler.set_values(10, 36)
    return ruler


def test_range_ruler_drag_never_crosses(qtbot):
    ruler = _range(qtbot)
    changed, committed = Recorder(ruler.range_changed), Recorder(ruler.range_committed)
    _mouse(ruler, "press", ruler.x_for(10))
    _mouse(ruler, "move", ruler.x_for(40))
    assert ruler.values() == (36, 36)
    assert changed.calls[-1] == (36.0, 36.0)
    _mouse(ruler, "release", ruler.x_for(40))
    assert committed.calls == [((10.0, 36.0), (36.0, 36.0))]
    lo, hi = ruler.values()
    assert lo <= hi


def test_range_ruler_escape_during_a_drag_reopens_the_gesture(qtbot):
    ruler = _range(qtbot)
    committed = Recorder(ruler.range_committed)
    _mouse(ruler, "press", ruler.x_for(10))
    _mouse(ruler, "move", ruler.x_for(20))
    qtbot.keyClick(ruler, Qt.Key.Key_Escape)
    assert ruler.values() == (10.0, 36.0)
    _mouse(ruler, "move", ruler.x_for(25))
    _mouse(ruler, "release", ruler.x_for(25))
    assert ruler.values() == (pytest.approx(25.0, abs=0.2), 36.0)
    assert committed.calls == [((10.0, 36.0), ruler.values())]


def test_range_ruler_keyboard_moves_the_active_handle(qtbot):
    ruler = _range(qtbot)
    committed = Recorder(ruler.range_committed)
    assert ruler.active_handle() == 0
    qtbot.keyClick(ruler, Qt.Key.Key_Right)
    assert ruler.values() == (pytest.approx(10.2), 36)
    qtbot.keyClick(ruler, Qt.Key.Key_Right, SHIFT)  # fine step: step / 10
    assert ruler.values()[0] == pytest.approx(10.22)
    assert ruler.focusNextPrevChild(True) is True
    assert ruler.active_handle() == 1
    qtbot.keyClick(ruler, Qt.Key.Key_Home)  # the high handle stops at the low one
    assert ruler.values() == (pytest.approx(10.22), pytest.approx(10.22))
    assert committed.calls[-1] == ((pytest.approx(10.22), 36.0),
                                   (pytest.approx(10.22), pytest.approx(10.22)))
    assert ruler.focusNextPrevChild(True) is False  # Tab leaves after the second handle
    assert ruler.height() >= MIN_TARGET_PX


def test_range_ruler_set_values_checks_order(qtbot, english):
    ruler = _range(qtbot)
    with pytest.raises(ValueError):
        ruler.set_values(20, 10)
    changed = Recorder(ruler.range_changed)
    ruler.set_values(0, 50)  # clamped, silent
    assert ruler.values() == (0, 45) and changed.calls == []
    ruler.set_values(10, 36.4)
    assert ruler.text() == "10.0 to 36.4" + NBSP + "µm"
    assert not ruler.grab().isNull()


# ---------------------------------------------------------------- SegmentedControl


OPTIONS = [("quality", "by quality"), ("lsq", "least squares"), ("off", "off")]


def test_segmented_control_click_keys_and_disabled(qtbot):
    seg = SegmentedControl(OPTIONS, current="quality")
    _show(qtbot, seg)
    changed = Recorder(seg.changed)
    qtbot.mouseClick(seg, Qt.MouseButton.LeftButton, pos=seg.segment_rect(1).center().toPoint())
    assert seg.current() == "lsq" and changed.calls == [("lsq",)]
    qtbot.mouseClick(seg, Qt.MouseButton.LeftButton, pos=seg.segment_rect(1).center().toPoint())
    assert changed.calls == [("lsq",)]  # no signal without a change
    seg.set_enabled_key("off", False)
    qtbot.keyClick(seg, Qt.Key.Key_Right)  # "off" is disabled: stays
    assert seg.current() == "lsq"
    qtbot.mouseClick(seg, Qt.MouseButton.LeftButton, pos=seg.segment_rect(2).center().toPoint())
    assert seg.current() == "lsq"
    qtbot.keyClick(seg, Qt.Key.Key_Left)
    assert seg.current() == "quality" and changed.calls[-1] == ("quality",)
    seg.set_current("off")
    assert seg.current() == "off" and changed.calls[-1] == ("quality",)
    with pytest.raises(KeyError):
        seg.set_current("nope")
    assert seg.height() >= MIN_TARGET_PX
    assert not seg.grab().isNull()


def test_segmented_control_without_current(qtbot):
    seg = SegmentedControl(OPTIONS)
    qtbot.addWidget(seg)
    assert seg.current() is None
    with pytest.raises(ValueError):
        SegmentedControl([("a", "A"), ("a", "B")])


# ---------------------------------------------------------------- PinButton, LinkButton, Badge


def test_pin_button_toggles(qtbot):
    pin = PinButton()
    _show(qtbot, pin, width=24)
    toggled = Recorder(pin.toggled)
    qtbot.mouseClick(pin, Qt.MouseButton.LeftButton)
    assert pin.isChecked() and toggled.calls == [(True,)]
    qtbot.keyClick(pin, Qt.Key.Key_Space)
    assert not pin.isChecked() and toggled.calls[-1] == (False,)
    assert pin.width() >= MIN_TARGET_PX and pin.height() >= MIN_TARGET_PX
    assert pin.accessibleName()
    pin.setChecked(True)
    pin.resize(28, 28)
    image = pin.grab().toImage()
    centre = image.pixelColor(image.width() // 2, 2)
    assert centre == QColor(LIGHT.accent)  # red square when pinned


def test_link_button_and_badge(qtbot):
    link = LinkButton("Centre")
    qtbot.addWidget(link)
    clicks = Recorder(link.clicked)
    qtbot.mouseClick(link, Qt.MouseButton.LeftButton)
    assert clicks.calls and link.property("kind") == "link" and link.font().underline()
    assert link.minimumSizeHint().height() >= MIN_TARGET_PX or link.minimumHeight() >= 24
    badge = Badge("Preview, not applied yet")
    qtbot.addWidget(badge)
    assert badge.text() == "Preview, not applied yet"
    assert badge.sizeHint().height() >= MIN_TARGET_PX


def test_icon_button_glyphs(qtbot):
    for glyph in ("minus", "plus", "close", "popout", "search"):
        button = IconButton(glyph)
        qtbot.addWidget(button)
        assert button.sizeHint().width() >= MIN_TARGET_PX
        assert not button.grab().isNull()
    with pytest.raises(ValueError):
        IconButton("star")


# ---------------------------------------------------------------- NumberField


def _field(qtbot, **kwargs):
    args = dict(decimals=0, minimum=-512, maximum=512, step=1)
    args.update(kwargs)
    field = NumberField("x", "px", **args)
    _show(qtbot, field, width=140)
    field.set_value(262)
    return field


def _type(qtbot, field, text):
    field.selectAll()
    qtbot.keyClicks(field, text)
    qtbot.keyClick(field, Qt.Key.Key_Return)


def test_number_field_commits_valid_input(qtbot, english):
    field = _field(qtbot)
    assert field.text() == "262" and field.value() == 262
    committed = Recorder(field.committed)
    _type(qtbot, field, "300")
    assert committed.calls == [(262.0, 300.0)] and field.value() == 300 and field.is_valid()
    _type(qtbot, field, "300")
    assert len(committed.calls) == 1  # unchanged value: no commit


def test_number_field_refuses_invalid_input(qtbot, english):
    field = _field(qtbot)
    committed = Recorder(field.committed)
    _type(qtbot, field, "abc")
    assert committed.calls == [] and not field.is_valid() and field.value() == 262
    assert field.toolTip() and field.property("invalid") is True
    _type(qtbot, field, "600")
    assert committed.calls == [] and not field.is_valid() and "512" in field.toolTip()
    qtbot.keyClick(field, Qt.Key.Key_Escape)
    assert field.is_valid() and field.text() == "262" and not field.toolTip()
    _type(qtbot, field, "-246")
    assert committed.calls == [(262.0, -246.0)] and field.property("invalid") is False


def test_number_field_steps_with_keys(qtbot, english):
    field = _field(qtbot, decimals=2, step=1, fine_step=0.01)
    committed = Recorder(field.committed)
    qtbot.keyClick(field, Qt.Key.Key_Up)
    assert committed.calls == [(262.0, 263.0)]
    qtbot.keyClick(field, Qt.Key.Key_Down, SHIFT)
    assert committed.calls[-1] == (263.0, pytest.approx(262.99))
    assert field.text() == "262.99"
    field.set_value(512)
    qtbot.keyClick(field, Qt.Key.Key_Up)
    assert field.value() == 512 and committed.calls[-1][1] != 513


def test_number_field_steps_from_the_typed_text(qtbot, english):
    field = _field(qtbot, decimals=1, minimum=0, maximum=100, step=1)
    field.set_value(10)
    committed = Recorder(field.committed)
    field.selectAll()
    qtbot.keyClicks(field, "50")
    qtbot.keyClick(field, Qt.Key.Key_Up)
    assert field.value() == 51.0 and field.text() == "51.0"
    assert committed.calls == [(10.0, 51.0)]


def test_number_field_refuses_a_step_from_invalid_text(qtbot, english):
    field = _field(qtbot, decimals=1, minimum=0, maximum=100, step=1)
    field.set_value(10)
    committed = Recorder(field.committed)
    field.selectAll()
    qtbot.keyClicks(field, "abc")
    qtbot.keyClick(field, Qt.Key.Key_Up)
    assert field.text() == "abc" and not field.is_valid() and field.toolTip()
    assert field.value() == 10.0 and committed.calls == []


def test_number_field_reads_and_writes_the_default_locale(qtbot, german):
    field = _field(qtbot, decimals=2)
    assert field.text() == "262,00"
    committed = Recorder(field.committed)
    _type(qtbot, field, "12,5")
    assert committed.calls == [(262.0, 12.5)] and field.text() == "12,50"
    _type(qtbot, field, "12.5")  # a point is not the German decimal separator
    assert not field.is_valid() and len(committed.calls) == 1


def test_number_field_limits(qtbot, english):
    field = _field(qtbot)
    field.set_limits(-5, 45)
    assert field.value() == 45
    with pytest.raises(ValueError):
        field.set_limits(3, 1)
    assert field.height() >= MIN_TARGET_PX
    assert not field.grab().isNull()


# ---------------------------------------------------------------- ChoiceCards


def _cards(qtbot, **kwargs):
    rgb = np.zeros((20, 30, 3), np.uint8)
    rgb[..., 1] = 200
    options = [CardOption("hard", "Hard edge", "Pores 1.41 µm", image=rgb),
               CardOption("tukey", "Tukey", "Pores 1.27 µm",
                          image=QImage(30, 20, QImage.Format.Format_RGB32)),
               CardOption("gauss", "Gauss", "Pores 0.79 µm", image=rgb)]
    cards = ChoiceCards(options, current="tukey", **kwargs)
    _show(qtbot, cards, width=460)
    return cards


def test_choice_cards_click_keys_and_enable(qtbot):
    cards = _cards(qtbot)
    assert cards.columns() == 3
    changed = Recorder(cards.changed)
    qtbot.mouseClick(cards.card("gauss"), Qt.MouseButton.LeftButton)
    assert cards.current() == "gauss" and changed.calls == [("gauss",)]
    cards.set_card_enabled("hard", False)
    qtbot.mouseClick(cards.card("hard"), Qt.MouseButton.LeftButton)
    assert cards.current() == "gauss"
    qtbot.keyClick(cards, Qt.Key.Key_Left)
    assert cards.current() == "tukey"
    qtbot.keyClick(cards, Qt.Key.Key_Left)  # "hard" disabled
    assert cards.current() == "tukey"
    cards.set_current("hard")
    assert cards.current() == "hard" and changed.calls[-1] == ("tukey",)
    assert all(cards.card(k).height() >= MIN_TARGET_PX for k in ("hard", "tukey", "gauss"))


def test_choice_cards_content_and_curves(qtbot):
    x = np.linspace(10, 36, 50)
    options = [CardOption("gradient", "Gradient", "18.4 and 27.6 µm",
                          curves=[(x, np.exp(-(x - 18.4) ** 2), "ink"),
                                  (x, np.exp(-(x - 27.6) ** 2), "series_2")]),
               CardOption("entropy", "Entropy", "")]
    cards = ChoiceCards(options)
    _show(qtbot, cards, width=460)
    assert cards.current() is None and cards.columns() == 1
    cards.set_content("entropy", subtitle="18.4 and 27.7 µm",
                      curves=[(x, x * 0 + 1, "series_2")])
    assert cards.option("entropy").subtitle == "18.4 and 27.7 µm"
    assert cards.option("entropy").title == "Entropy"
    with pytest.raises(ValueError):
        cards.set_content("entropy", image=np.zeros((4, 4, 2), np.uint8))
    with pytest.raises(ValueError):
        cards.set_content("entropy", curves=[(x, x, "not a colour")])
    with pytest.raises(KeyError):
        cards.set_content("nope", title="x")
    assert not cards.grab().isNull()


# ---------------------------------------------------------------- SignedBar, DualRuler


def test_signed_bar_left_and_right_of_zero(qtbot):
    bar = SignedBar(1.20, 2.62)
    _show(qtbot, bar, width=250)
    centre = bar.centre_x()
    rect = bar.bar_rect()
    assert rect.left() == pytest.approx(centre) and rect.width() > 0
    bar.set_value(-0.51)
    rect = bar.bar_rect()
    assert rect.right() == pytest.approx(centre) and rect.width() > 0
    bar.set_value(-10)  # clipped to the half width
    assert bar.bar_rect().width() == pytest.approx(centre - bar.margin_px, abs=1)
    bar.set_value(float("nan"))
    assert bar.bar_rect().isEmpty()
    with pytest.raises(ValueError):
        bar.set_max_abs(0)
    assert not bar.grab().isNull()


def test_dual_ruler_scales_and_marker(qtbot, german):
    ruler = DualRuler(1.04, "rad", "µm", maximum_a=4.8)
    _show(qtbot, ruler, width=400)
    assert ruler.major_ticks("a") == [0, 1, 2, 3, 4]
    assert ruler.major_ticks("b") == [0, 1, 2, 3, 4]
    assert ruler.x_for_a(2.0) == pytest.approx(ruler.x_for_b(2.0 * 1.04))
    assert ruler.label("a", 0.5) == "0,5"
    ruler.set_marker(3.91)
    assert ruler.marker() == 3.91
    ruler.set_factor(2.0)
    assert ruler.major_ticks("b") == [0, 2, 4, 6, 8]
    with pytest.raises(ValueError):
        ruler.set_factor(0)
    ruler.set_marker(None)
    assert ruler.marker() is None
    assert not ruler.grab().isNull()


def test_everything_accepts_names(qtbot):
    widgets = [RulerSlider(0, 1, step=0.1), RangeRuler(0, 1, step=0.1),
               SegmentedControl(OPTIONS), PinButton(), NumberField(decimals=0, minimum=0,
                                                                  maximum=1, step=1),
               Badge("b"), ChoiceCards([CardOption("a", "A")]), SignedBar(0, 1),
               DualRuler(1.0, "a", "b", maximum_a=1), LinkButton("l")]
    for i, widget in enumerate(widgets):
        assert isinstance(widget, QWidget)
        qtbot.addWidget(widget)
        widget.setObjectName(f"w{i}")
        widget.setAccessibleName(f"name {i}")
        assert widget.objectName() == f"w{i}" and widget.accessibleName() == f"name {i}"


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


def _used_ruler(show_buttons):
    slider = RulerSlider(0, 10, step=1, show_buttons=show_buttons)
    slider.resize(300, 80)
    slider.show()
    slider.set_marks([(5.0, "a", "accent")])
    _mouse(slider.track, "press", slider.track.x_for(3.0))
    _mouse(slider.track, "release", slider.track.x_for(3.0))
    if show_buttons:
        slider.plus_button.click()
        slider.minus_button.click()
    slider.grab()
    return slider


def _used_cards():
    cards = ChoiceCards([CardOption("a", "A"), CardOption("b", "B", subtitle="b")])
    cards.resize(300, 200)
    cards.show()
    card = cards.card("b")
    _mouse(card, "press", 5, 5)
    _mouse(card, "release", 5, 5)
    cards.grab()
    return cards


@pytest.mark.parametrize("make", [
    lambda: _used_ruler(False), lambda: _used_ruler(True), _used_cards,
    lambda: RangeRuler(0, 10, step=1), lambda: SegmentedControl(OPTIONS),
    lambda: NumberField(decimals=1, minimum=0, maximum=10, step=1),
], ids=["ruler", "ruler_buttons", "cards", "range", "segmented", "number"])
def test_controls_are_not_held_in_a_reference_cycle(qtbot, make):
    assert _freed_without_the_cycle_collector(make)
