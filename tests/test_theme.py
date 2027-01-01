"""Theme: bundled IBM Plex Sans, fallback family, style sheet colours and contrast, palette,
pyqtgraph defaults, teal colour map and the red check box (offscreen)."""

import hashlib
import logging
import re

import numpy as np
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

import pyqtgraph as pg  # noqa: E402
from PySide6.QtGui import QColor, QFontDatabase, QPalette  # noqa: E402
from PySide6.QtWidgets import QCheckBox, QPushButton  # noqa: E402

from nfqt import theme  # noqa: E402
from nfqt.theme import (FALLBACK_FAMILY, apply_theme, configure_pyqtgraph, font_path,  # noqa: E402
                        set_kind, stylesheet, teal_colormap)
from nfqt.tokens import CONTRAST_PAIRS, LIGHT, TEAL_STOPS, contrast_ratio, parse_hex  # noqa: E402

#: SHA-256 of the files downloaded from github.com/IBM/plex (IBM Plex Sans 3.006, SIL OFL 1.1).
FONT_SHA256 = {
    "IBMPlexSans-Regular.ttf": "b47ebd72b5ce53b60f909033ff84d6fc12358cc147e2981f8c321ad3f36246b6",
    "IBMPlexSans-Medium.ttf": "a494d5a69fa094f7071a9ffbc98e86c85337d1a29f3fc1ff7c2e1c46161ddf27",
    "IBMPlexSans-SemiBold.ttf": "c51119b25f4a296da2b66edf3201b9aa1735091ed7efc1fca0313346f3851a4d",
    "OFL.txt": "7e6b2818edbd8f6a01ae80641cc8f16a51080d08fb4e532be3a0b6f74adb07da",
}
PANELS = ("chrome", "chrome_alt", "surface", "field")


@pytest.fixture
def restore_app(qapp):
    """Put the application's style, palette, font, style sheet and pyqtgraph options back."""
    saved = (qapp.style().name(), qapp.palette(), qapp.font(), qapp.styleSheet(),
             {k: pg.getConfigOption(k) for k in ("background", "foreground", "antialias")})
    yield qapp
    style_name, palette, font, sheet, options = saved
    qapp.setStyleSheet(sheet)
    qapp.setStyle(style_name)
    qapp.setPalette(palette)
    qapp.setFont(font)
    pg.setConfigOptions(**options)
    QFontDatabase.removeAllApplicationFonts()


def test_bundled_files_are_the_downloaded_ones():
    for weight, name in (("regular", "IBMPlexSans-Regular.ttf"),
                         ("medium", "IBMPlexSans-Medium.ttf"),
                         ("semibold", "IBMPlexSans-SemiBold.ttf")):
        path = font_path(weight)
        assert path.name == name
        assert hashlib.sha256(path.read_bytes()).hexdigest() == FONT_SHA256[name]
    licence = font_path("regular").with_name("OFL.txt")
    assert hashlib.sha256(licence.read_bytes()).hexdigest() == FONT_SHA256["OFL.txt"]
    assert "SIL OPEN FONT LICENSE Version 1.1" in licence.read_text(encoding="utf-8")
    with pytest.raises(ValueError):
        font_path("bold")


def test_apply_theme_uses_the_bundled_plex(restore_app):
    app = restore_app
    family = apply_theme(app)
    assert family == "IBM Plex Sans"
    assert app.font().family() == "IBM Plex Sans"
    assert app.font().pointSizeF() == LIGHT.font_base_pt
    assert {"Regular", "Medium", "SemiBold"} <= set(QFontDatabase.styles("IBM Plex Sans"))
    assert app.styleSheet() == stylesheet(LIGHT)
    assert app.palette().color(QPalette.Window) == QColor(LIGHT.chrome)
    assert app.palette().color(QPalette.Text) == QColor(LIGHT.ink)
    assert app.palette().color(QPalette.Highlight) == QColor(LIGHT.accent_soft)
    # registering twice adds no second copy
    assert apply_theme(app, font_pt=11) == "IBM Plex Sans" and app.font().pointSizeF() == 11


def _fallback_family():
    if FALLBACK_FAMILY in QFontDatabase.families():
        return FALLBACK_FAMILY
    return QFontDatabase.systemFont(QFontDatabase.SystemFont.GeneralFont).family()


def test_unknown_family_falls_back(restore_app, caplog):
    QFontDatabase.removeAllApplicationFonts()
    with caplog.at_level(logging.WARNING, logger="nfqt.theme"):
        family = apply_theme(restore_app, font_family="No Such Family 123", bundled_fonts=False)
    assert family == _fallback_family() != "No Such Family 123"
    assert restore_app.font().family() == family
    assert "No Such Family 123" in caplog.text


def test_hidden_font_files_fall_back(restore_app, monkeypatch, tmp_path, caplog):
    QFontDatabase.removeAllApplicationFonts()
    monkeypatch.setattr(theme, "FONT_DIR", tmp_path)
    with caplog.at_level(logging.WARNING, logger="nfqt.theme"):
        family = apply_theme(restore_app)
    assert family == _fallback_family() != "IBM Plex Sans"
    assert "IBMPlexSans-Regular.ttf" in caplog.text


# ------------------------------------------------------------------------------ style sheet
_COLOR = re.compile(r"#[0-9A-Fa-f]{6}\b|rgba\([^)]*\)")
_BLOCK = re.compile(r"([^{}]+)\{([^{}]*)\}")


def _blocks(qss):
    for selector, body in _BLOCK.findall(qss):
        decls = {}
        for decl in body.split(";"):
            if ":" in decl:
                key, value = decl.split(":", 1)
                decls[key.strip()] = value.strip()
        yield " ".join(selector.split()), decls


def test_stylesheet_uses_only_token_colours_and_has_the_kinds():
    qss = stylesheet(LIGHT)
    colours = {c.upper() for c in _COLOR.findall(qss)}
    tokens = {c.upper() for c in LIGHT.colors().values()}
    assert colours and colours <= tokens, colours - tokens
    assert LIGHT.accent.upper() in colours and LIGHT.accent_text.upper() in colours
    for needle in ('QPushButton[kind="primary"]', 'QPushButton[kind="secondary"]',
                   'QPushButton[kind="link"]', "QTabBar::tab:selected", "QToolTip",
                   "QScrollBar:vertical", "QStatusBar", "QLineEdit", "QComboBox", "QCheckBox",
                   'QLabel[kind="value_large"]', 'QFrame[kind="chrome_alt"]'):
        assert needle in qss, needle
    # line never draws text or a control boundary
    for selector, decls in _blocks(qss):
        if "color" in decls:
            assert decls["color"].upper() != LIGHT.line.upper(), selector


def test_every_text_colour_in_the_stylesheet_reaches_wcag():
    """Each block's text colour against its own background (or every panel when it has none)
    reaches 4.5:1 (3:1 for text of 18 pt and more) and is listed in CONTRAST_PAIRS."""
    listed = {(getattr(LIGHT, p.foreground).upper(), getattr(LIGHT, p.background).upper())
              for p in CONTRAST_PAIRS}
    checked = 0
    for selector, decls in _blocks(stylesheet(LIGHT)):
        if ":disabled" in selector or "QScrollBar" in selector or "::separator" in selector:
            continue
        pairs = [(decls.get("color", LIGHT.ink), decls.get("background-color"))]
        if "selection-color" in decls:
            pairs.append((decls["selection-color"], decls["selection-background-color"]))
        size = decls.get("font-size", f"{LIGHT.font_base_pt}pt")
        minimum = 3.0 if float(size.removesuffix("pt")) >= 18 else 4.5
        for fg, bg in pairs:
            backgrounds = ([getattr(LIGHT, p) for p in PANELS]
                           if bg in (None, "transparent") else [bg])
            for back in backgrounds:
                ratio = contrast_ratio(fg, back)
                assert ratio >= minimum, (selector, fg, back, ratio)
                assert (fg.upper(), back.upper()) in listed, (selector, fg, back)
                checked += 1
    assert checked > 60


def test_set_kind_restyles_a_button(restore_app, qtbot):
    apply_theme(restore_app)
    button = QPushButton("Export")
    qtbot.addWidget(button)
    button.resize(120, 32)
    set_kind(button, "primary")
    assert button.property("kind") == "primary"
    image = button.grab().toImage()
    centre = image.pixelColor(10, image.height() // 2)
    assert centre.name().upper() == LIGHT.ink.upper()
    set_kind(button, None)
    image = button.grab().toImage()
    assert image.pixelColor(10, image.height() // 2).name().upper() != LIGHT.ink.upper()
    with pytest.raises(ValueError):
        set_kind(button, "primry")


def test_checked_check_box_is_red_with_a_white_mark(restore_app, qtbot):
    apply_theme(restore_app)
    box = QCheckBox("Subtract tilt")
    qtbot.addWidget(box)
    box.resize(box.sizeHint())

    def colours():
        image = box.grab().toImage()
        return {image.pixelColor(x, y).name().upper()
                for x in range(image.width()) for y in range(image.height())}

    assert LIGHT.accent.upper() not in colours()
    box.setChecked(True)
    seen = colours()
    assert LIGHT.accent.upper() in seen and LIGHT.white.upper() in seen


# ------------------------------------------------------------------------- pyqtgraph, map
def test_configure_pyqtgraph(restore_app):
    configure_pyqtgraph(LIGHT)
    assert pg.getConfigOption("background") == LIGHT.chrome
    assert pg.getConfigOption("foreground") == LIGHT.ink
    assert pg.getConfigOption("antialias") is True


def test_teal_colormap_has_the_stops():
    cmap = teal_colormap()
    pos, colors = cmap.getStops(mode="byte")
    assert np.allclose(pos, np.linspace(0.0, 1.0, len(TEAL_STOPS)))
    assert [tuple(int(v) for v in c[:3]) for c in colors] == [parse_hex(s) for s in TEAL_STOPS]
    lut = cmap.getLookupTable(nPts=3, alpha=False)
    assert tuple(lut[0]) == parse_hex(TEAL_STOPS[0])
    assert tuple(lut[-1]) == parse_hex(TEAL_STOPS[-1])
