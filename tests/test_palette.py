"""CommandPalette: provider search, highlighted matches, keyboard, pins, inline editor, open and
close (offscreen)."""

import dataclasses

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QWidget  # noqa: E402

from nfqt.controls import RulerSlider  # noqa: E402
from nfqt.palette import CommandPalette, PaletteEntry, PaletteProvider  # noqa: E402
from nfqt.tokens import LIGHT  # noqa: E402


class Recorder:
    def __init__(self, signal):
        self.calls = []
        signal.connect(lambda *args: self.calls.append(args))


class FakeProvider:
    """Matches the query case-insensitively in the title; one entry has an inline editor."""

    def __init__(self):
        self.pinned = {"edge_falloff": False, "padding": True, "border": False}
        self.editors = []
        self.searches = []
        self.titles = {"edge_falloff": ("Randabfall", "Spektrum, Fensterform Tukey", "0,18"),
                       "padding": ("Rand auffüllen", "Ausbreitung", "2×"),
                       "border": ("Bildrand von der Anpassung ausnehmen", "Phase, Untergrund",
                                  "3,1 µm")}

    def _editor(self):
        slider = RulerSlider(0, 1, step=0.01, show_value=False)
        self.editors.append(slider)
        return slider

    def search(self, text):
        self.searches.append(text)
        found = []
        for key, (title, subtitle, value) in self.titles.items():
            start = title.lower().find(text.lower())
            if start < 0:
                continue
            found.append(PaletteEntry(
                key, title, subtitle, value, self.pinned[key],
                editor_factory=self._editor if key == "edge_falloff" else None,
                match_ranges=((start, len(text)),) if text else ()))
        return found

    def set_pinned(self, key, pinned):
        self.pinned[key] = pinned


def _palette(qtbot, text="rand"):
    window = QWidget()
    qtbot.addWidget(window)
    window.resize(1440, 920)
    window.show()
    qtbot.waitExposed(window)
    window.activateWindow()
    QTest.qWaitForWindowActive(window)
    provider = FakeProvider()
    palette = CommandPalette(provider, window)
    palette.open_with(text)
    return window, provider, palette


def test_entry_and_protocol():
    entry = PaletteEntry("k", "Title", "Sub", "1", False)
    assert entry.editor_factory is None and entry.match_ranges == ()
    with pytest.raises(dataclasses.FrozenInstanceError):
        entry.title = "x"
    assert isinstance(FakeProvider(), PaletteProvider)


def test_opens_over_the_window_with_the_results(qtbot):
    window, provider, palette = _palette(qtbot)
    assert palette.isVisible() and palette.geometry() == window.rect()
    assert palette.search_text() == "rand" and provider.searches[-1] == "rand"
    assert palette.keys() == ["edge_falloff", "padding", "border"]
    assert palette.current() == "edge_falloff"
    assert palette.search_edit.hasFocus()
    panel = palette.panel.geometry()
    assert panel.width() == min(palette.width_px, window.width() - 48)
    assert abs(panel.center().x() - window.rect().center().x()) <= 1
    row = palette.row("padding")
    assert row.value_label.text() == "2×" and row.subtitle_label.text() == "Ausbreitung"
    assert row.pin_button.isChecked()
    assert row.open_button.text() == "Open dialog"
    hints = palette.footer_hints()
    assert hints == ("Values can be changed here directly", "Enter opens the dialog")


def test_matches_are_highlighted(qtbot):
    _window, _, palette = _palette(qtbot)
    html = palette.row("border").title_label.text()
    assert LIGHT.accent_highlight.lower() in html.lower()
    assert ">rand</span>" in html and "Bild" in html.split("<span")[0]
    plain = palette.row("edge_falloff").title_label.text()
    assert ">Rand</span>abfall" in plain


def test_fallback_highlight_and_escaping():
    from nfqt.palette import highlight_html

    html = highlight_html("a<b> Rand", "rand", (), "#F8E1E4")
    assert "&lt;b&gt;" in html and ">Rand</span>" in html
    assert highlight_html("Edge falloff", "rand", (), "#F8E1E4") == "Edge falloff"
    explicit = highlight_html("Edge falloff", "rand", ((0, 4),), "#F8E1E4")
    assert explicit.startswith('<span') and ">Edge</span> falloff" in explicit


def test_keyboard_moves_and_enter_opens(qtbot):
    _window, _, palette = _palette(qtbot)
    opened, closed = Recorder(palette.open_requested), Recorder(palette.closed)
    edit = palette.search_edit
    qtbot.keyClick(edit, Qt.Key.Key_Up)
    assert palette.current() == "edge_falloff"
    qtbot.keyClick(edit, Qt.Key.Key_Down)
    qtbot.keyClick(edit, Qt.Key.Key_Down)
    assert palette.current() == "border"
    qtbot.keyClick(edit, Qt.Key.Key_Down)  # stays at the last row
    assert palette.current() == "border"
    qtbot.keyClick(edit, Qt.Key.Key_Return)
    assert opened.calls == [("border",)] and len(closed.calls) == 1
    assert not palette.isVisible()


def test_escape_closes_without_opening(qtbot):
    _window, _, palette = _palette(qtbot)
    opened, closed = Recorder(palette.open_requested), Recorder(palette.closed)
    qtbot.keyClick(palette.search_edit, Qt.Key.Key_Escape)
    assert opened.calls == [] and len(closed.calls) == 1 and not palette.isVisible()


def test_typing_searches_again(qtbot):
    _window, provider, palette = _palette(qtbot)
    palette.search_edit.clear()
    qtbot.keyClicks(palette.search_edit, "auf")
    assert provider.searches[-1] == "auf"
    assert palette.keys() == ["padding"] and palette.current() == "padding"
    palette.search_edit.setText("xyz")
    assert palette.keys() == [] and palette.current() is None
    assert palette.empty_label.isVisible()
    opened = Recorder(palette.open_requested)
    qtbot.keyClick(palette.search_edit, Qt.Key.Key_Return)  # nothing to open
    assert opened.calls == [] and palette.isVisible()


def test_pin_and_open_dialog_buttons(qtbot):
    _window, provider, palette = _palette(qtbot)
    opened = Recorder(palette.open_requested)
    qtbot.mouseClick(palette.row("edge_falloff").pin_button, Qt.MouseButton.LeftButton)
    assert provider.pinned["edge_falloff"] is True
    qtbot.mouseClick(palette.row("padding").pin_button, Qt.MouseButton.LeftButton)
    assert provider.pinned["padding"] is False
    qtbot.mouseClick(palette.row("padding").open_button, Qt.MouseButton.LeftButton)
    assert opened.calls == [("padding",)] and not palette.isVisible()


def test_inline_editor_only_on_the_current_row(qtbot):
    _window, provider, palette = _palette(qtbot)
    first = palette.row("edge_falloff")
    assert first.editor is provider.editors[-1] and first.editor.isVisible()
    assert palette.row("padding").editor is None
    qtbot.keyClick(palette.search_edit, Qt.Key.Key_Down)
    assert palette.row("edge_falloff").editor is None
    qtbot.keyClick(palette.search_edit, Qt.Key.Key_Up)
    assert palette.row("edge_falloff").editor is provider.editors[-1]
    assert len(provider.editors) == 2


def test_enter_in_the_inline_editor_does_not_open(qtbot):
    _window, provider, palette = _palette(qtbot)
    opened = Recorder(palette.open_requested)
    editor = palette.row("edge_falloff").editor
    editor.setFocus()
    qtbot.keyClick(editor, Qt.Key.Key_Right)
    qtbot.keyClick(editor, Qt.Key.Key_Return)
    assert opened.calls == [] and palette.isVisible() and editor.value() == pytest.approx(0.01)
    qtbot.keyClick(editor, Qt.Key.Key_Escape)  # nothing pending: closes the palette
    assert not palette.isVisible()


def test_click_on_a_row_selects_and_on_the_scrim_closes(qtbot):
    window, _, palette = _palette(qtbot)
    row = palette.row("border")
    qtbot.mouseClick(row, Qt.MouseButton.LeftButton, pos=QPoint(10, 10))
    assert palette.current() == "border"
    closed = Recorder(palette.closed)
    qtbot.mouseClick(palette, Qt.MouseButton.LeftButton, pos=QPoint(5, window.height() - 5))
    assert len(closed.calls) == 1 and not palette.isVisible()


def test_close_button_refresh_and_resize(qtbot):
    window, provider, palette = _palette(qtbot)
    provider.titles["padding"] = ("Rand auffüllen", "Ausbreitung", "4×")
    palette.set_current("padding")
    palette.refresh()
    assert palette.row("padding").value_label.text() == "4×" and palette.current() == "padding"
    window.resize(1000, 700)
    QTest.qWait(10)
    assert palette.geometry() == window.rect()
    assert palette.close_button.accessibleName() == "Close"
    closed = Recorder(palette.closed)
    qtbot.mouseClick(palette.close_button, Qt.MouseButton.LeftButton)
    assert len(closed.calls) == 1 and not palette.isVisible()
    palette.open_with()
    assert palette.isVisible() and palette.search_text() == ""
    with pytest.raises(KeyError):
        palette.set_current("nope")


def test_needs_a_parent(qtbot):
    with pytest.raises(ValueError):
        CommandPalette(FakeProvider(), None)


def test_set_value_text_keeps_the_inline_editor(qtbot):
    _window, provider, palette = _palette(qtbot)
    editor = palette.row("edge_falloff").editor
    palette.set_value_text("edge_falloff", "0,25")
    row = palette.row("edge_falloff")
    assert row.value_label.text() == "0,25" and row.editor is editor
    assert "0,25" in row.accessibleDescription()
    assert len(provider.editors) == 1
    with pytest.raises(KeyError):
        palette.set_value_text("nope", "1")


def test_closing_gives_the_focus_back(qtbot):
    window = QWidget()
    qtbot.addWidget(window)
    window.resize(1000, 700)
    from PySide6.QtWidgets import QLineEdit

    field = QLineEdit(window)
    window.show()
    qtbot.waitExposed(window)
    window.activateWindow()
    QTest.qWaitForWindowActive(window)
    field.setFocus()
    assert field.hasFocus()
    palette = CommandPalette(FakeProvider(), window)
    palette.open_with("rand")
    assert palette.search_edit.hasFocus()
    qtbot.keyClick(palette.search_edit, Qt.Key.Key_Escape)
    assert field.hasFocus()


# ---------------------------------------------------------------- reference cycles (rule 7)


_KEPT = []  # objects found in a cycle, never collected


def _freed_without_the_cycle_collector(make) -> bool:
    """True when every object made by ``make`` (a list, the owning window first) is freed by
    reference counting alone once the caller drops them (see test_image_ext: a cycle through
    a live widget corrupts the heap when it is collected)."""
    import gc
    import weakref

    gc.collect()
    gc.disable()
    try:
        objects = make()
        refs = [weakref.ref(o) for o in objects]
        del objects
        alive = [r() for r in refs if r() is not None]
        _KEPT.extend(alive)  # keep the cycle reachable: the test fails instead of crashing
        return not alive
    finally:
        gc.enable()


def test_palette_and_rows_are_not_held_in_a_reference_cycle(qtbot):
    opened = []

    def make():
        window = QWidget()
        window.resize(1200, 800)
        window.show()
        provider = FakeProvider()
        palette = CommandPalette(provider, window)
        palette.open_requested.connect(opened.append)
        palette.open_with("rand")
        palette.row("padding").open_button.click()  # closes the palette
        palette.open_with("rand")
        row = palette.row("padding")
        row.pin_button.click()
        assert provider.pinned["padding"] is False
        palette.search_edit.setText("Rand")  # searches again: new rows
        row = palette.row("padding")
        QTest.mouseClick(row, Qt.MouseButton.LeftButton, pos=QPoint(5, 5))
        assert palette.current() == "padding"
        return [window, palette, row]  # the palette stays open with its rows

    assert _freed_without_the_cycle_collector(make)
    assert opened == ["padding"]
