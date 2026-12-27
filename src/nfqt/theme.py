"""The shared light theme: style sheet, palette, bundled IBM Plex Sans, pyqtgraph defaults.

:func:`apply_theme` sets up a ``QApplication`` once at start: it registers the bundled IBM Plex
Sans (Regular, Medium, SemiBold; SIL Open Font License 1.1, ``fonts/OFL.txt``), picks the font
family (falling back to Segoe UI, then the system sans serif, with a logged warning), installs a
Fusion-based style that paints red check boxes and radio buttons, the palette and the style sheet
built from :mod:`nfqt.tokens`, and configures pyqtgraph (light plot background, ink foreground,
antialiasing). Image panels set their own dark background.

Widgets choose a look through the dynamic property ``kind`` (set it with :func:`set_kind`, which
re-polishes the widget):

- ``QPushButton``: ``"primary"`` (ink fill), ``"secondary"`` (ink outline, also the default),
  ``"link"`` (underlined text), ``"flat"`` (text without frame);
- ``QLabel``: ``"muted"``, ``"small"``, ``"title"``, ``"value_large"`` (the red value),
  ``"accent"`` (red text), ``"tag"`` / ``"tag_dark"`` (marks on images), ``"caption_image"``;
- ``QFrame``: ``"chrome"``, ``"chrome_alt"``, ``"surface"``, ``"image"`` (panel backgrounds).

Tabs (``QTabBar``) look like the "focus ruler | profile" switch of the mockups: the selected tab
is filled with ink.
"""

from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QPainter, QPainterPath, QPalette, QPen
from PySide6.QtWidgets import QApplication, QProxyStyle, QStyle, QStyleFactory, QWidget

from .tokens import LIGHT, TEAL_STOPS, Tokens, parse_hex

__all__ = ["FONT_FAMILY", "FALLBACK_FAMILY", "FONT_DIR", "FONT_FILES", "KINDS", "font_path",
           "load_bundled_fonts", "apply_theme", "stylesheet", "palette", "configure_pyqtgraph",
           "teal_colormap", "set_kind", "ThemeStyle"]

log = logging.getLogger(__name__)

#: Family of the bundled fonts.
FONT_FAMILY = "IBM Plex Sans"
#: Used when the requested family is not available (Windows system font).
FALLBACK_FAMILY = "Segoe UI"
#: Folder of the bundled font files and their licence.
FONT_DIR = Path(__file__).with_name("fonts")
#: Bundled font file per weight.
FONT_FILES = {"regular": "IBMPlexSans-Regular.ttf", "medium": "IBMPlexSans-Medium.ttf",
              "semibold": "IBMPlexSans-SemiBold.ttf"}
#: Values of the ``kind`` property the style sheet knows, per widget class.
KINDS = {
    "QPushButton": ("primary", "secondary", "link", "flat"),
    "QLabel": ("muted", "small", "title", "value_large", "accent", "tag", "tag_dark",
               "caption_image"),
    "QFrame": ("chrome", "chrome_alt", "surface", "image"),
}

_font_ids: dict[Path, int] = {}
_styles: list[QStyle] = []  # keeps the Python wrapper of the installed style alive


def font_path(weight: str) -> Path:
    """Path of the bundled font file of ``weight`` (``"regular"``, ``"medium"``, ``"semibold"``)."""
    try:
        return FONT_DIR / FONT_FILES[weight]
    except KeyError:
        raise ValueError(f"unknown weight {weight!r}; known: {sorted(FONT_FILES)}") from None


def load_bundled_fonts() -> list[str]:
    """Register the bundled fonts with ``QFontDatabase`` (once) and return their families.

    A missing or unreadable file is logged as a warning and skipped. Needs a ``QGuiApplication``.
    """
    families: set[str] = set()
    for weight in FONT_FILES:
        path = font_path(weight)
        font_id = _font_ids.get(path)
        registered = QFontDatabase.applicationFontFamilies(font_id) if font_id is not None else []
        if not registered:
            if not path.is_file():
                log.warning("Bundled font file missing: %s", path)
                continue
            font_id = QFontDatabase.addApplicationFont(str(path))
            registered = QFontDatabase.applicationFontFamilies(font_id) if font_id >= 0 else []
            if not registered:
                log.warning("Bundled font file not loadable: %s", path)
                continue
            _font_ids[path] = font_id
        families.update(registered)
    return sorted(families)


def _resolve_family(requested: str) -> str:
    available = set(QFontDatabase.families())
    for family in (requested, FALLBACK_FAMILY):
        if family in available:
            break
    else:
        family = QFontDatabase.systemFont(QFontDatabase.SystemFont.GeneralFont).family()
    if family != requested:
        log.warning("Font family %r is not available; using %r", requested, family)
    return family


def apply_theme(app: QApplication, tokens: Tokens = LIGHT, *, font_family: str = FONT_FAMILY,
                font_pt: float | None = None, bundled_fonts: bool = True) -> str:
    """Apply the theme to ``app`` and return the font family actually used.

    Parameters
    ----------
    app : QApplication
    tokens : Tokens
        Colours, type scale and sizes (default :data:`nfqt.tokens.LIGHT`).
    font_family : str
        Wanted family; when it is not available: Segoe UI, else the system sans serif (a warning
        is logged).
    font_pt : float, optional
        Application font size in points (default ``tokens.font_base_pt``, 10 pt).
    bundled_fonts : bool
        Register the bundled IBM Plex Sans first.

    Returns
    -------
    str
        The family of the application font.
    """
    if bundled_fonts:
        load_bundled_fonts()
    family = _resolve_family(font_family)
    font = QFont(family)
    font.setPointSizeF(float(tokens.font_base_pt if font_pt is None else font_pt))
    style = ThemeStyle(tokens)
    _styles[:] = [style]
    app.setStyle(style)
    app.setPalette(palette(tokens))
    app.setFont(font)
    app.setStyleSheet(stylesheet(tokens))
    configure_pyqtgraph(tokens)
    return family


def palette(tokens: Tokens = LIGHT) -> QPalette:
    """The palette of the theme (also used by widgets that paint themselves)."""
    t = tokens
    pal = QPalette()
    roles = {
        QPalette.Window: t.chrome, QPalette.WindowText: t.ink, QPalette.Base: t.field,
        QPalette.AlternateBase: t.surface, QPalette.Text: t.ink, QPalette.Button: t.chrome,
        QPalette.ButtonText: t.ink, QPalette.BrightText: t.white, QPalette.Highlight: t.accent_soft,
        QPalette.HighlightedText: t.ink, QPalette.ToolTipBase: t.ink, QPalette.ToolTipText: t.field,
        QPalette.PlaceholderText: t.ink_muted, QPalette.Link: t.ink, QPalette.LinkVisited: t.ink,
        QPalette.Light: t.white, QPalette.Midlight: t.surface, QPalette.Mid: t.line,
        QPalette.Dark: t.tick, QPalette.Shadow: t.ink, QPalette.Accent: t.accent,
    }
    for role, color in roles.items():
        pal.setColor(QPalette.All, role, QColor(color))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText,
                 QPalette.PlaceholderText):
        pal.setColor(QPalette.Disabled, role, QColor(t.tick))
    pal.setColor(QPalette.Disabled, QPalette.Base, QColor(t.chrome))
    return pal


def configure_pyqtgraph(tokens: Tokens = LIGHT) -> None:
    """pyqtgraph defaults: ``chrome`` background, ``ink`` axes and text, antialiased lines."""
    pg.setConfigOptions(background=tokens.chrome, foreground=tokens.ink, antialias=True)


def teal_colormap() -> pg.ColorMap:
    """The teal colour scale of the image views (:data:`nfqt.tokens.TEAL_STOPS`, equal steps)."""
    positions = np.linspace(0.0, 1.0, len(TEAL_STOPS))
    colors = [parse_hex(stop) for stop in TEAL_STOPS]
    return pg.ColorMap(positions, colors, name="nfqt-teal")


def set_kind(widget: QWidget, kind: str | None) -> None:
    """Set the ``kind`` property of ``widget`` (None: plain) and re-polish it.

    Raises ``ValueError`` for a kind the style sheet does not know, so a typo is not silently
    unstyled.
    """
    known = {k for kinds in KINDS.values() for k in kinds}
    if kind is not None and kind not in known:
        raise ValueError(f"unknown kind {kind!r}; known: {sorted(known)}")
    widget.setProperty("kind", kind)
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)
    widget.update()


class ThemeStyle(QProxyStyle):
    """Fusion with the check box and radio button of the mockups (red fill, white mark).

    The indicators are painted from the tokens, so the theme needs no image files.
    """

    def __init__(self, tokens: Tokens = LIGHT):
        super().__init__(QStyleFactory.create("Fusion"))
        self.tokens = tokens

    def pixelMetric(self, metric, option=None, widget=None):  # noqa: N802 - Qt API
        """Indicator size from the tokens; everything else from Fusion."""
        if metric in (QStyle.PM_IndicatorWidth, QStyle.PM_IndicatorHeight,
                      QStyle.PM_ExclusiveIndicatorWidth, QStyle.PM_ExclusiveIndicatorHeight):
            return int(self.tokens.indicator_px)
        return super().pixelMetric(metric, option, widget)

    def drawPrimitive(self, element, option, painter, widget=None):  # noqa: N802 - Qt API
        """Paint check-box and radio indicators; delegate the rest to Fusion."""
        if element in (QStyle.PE_IndicatorCheckBox, QStyle.PE_IndicatorItemViewItemCheck):
            self._draw_indicator(option, painter, radio=False)
        elif element == QStyle.PE_IndicatorRadioButton:
            self._draw_indicator(option, painter, radio=True)
        else:
            super().drawPrimitive(element, option, painter, widget)

    def _draw_indicator(self, option, painter: QPainter, *, radio: bool) -> None:
        t = self.tokens
        state = option.state
        enabled = bool(state & QStyle.State_Enabled)
        on = bool(state & QStyle.State_On)
        partial = bool(state & QStyle.State_NoChange)
        side = min(option.rect.width(), option.rect.height(), int(t.indicator_px))
        rect = QRectF(option.rect.x(), option.rect.y() + (option.rect.height() - side) / 2,
                      side, side).adjusted(0.5, 0.5, -0.5, -0.5)
        if not enabled:
            border, fill, mark = t.border_input, t.chrome, t.tick
        elif (on or partial) and not radio:
            border, fill, mark = t.accent, t.accent, t.white
        elif on:
            border, fill, mark = t.accent, t.field, t.accent
        else:
            hover = bool(state & QStyle.State_MouseOver)
            border, fill, mark = (t.ink if hover else t.tick), t.field, t.white
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setPen(QPen(QColor(border), 1.0))
        painter.setBrush(QColor(fill))
        if radio:
            painter.drawEllipse(rect)
            if on:
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor(mark))
                painter.drawEllipse(rect.center(), rect.width() * 0.25, rect.height() * 0.25)
        else:
            painter.drawRect(rect)
            pen = QPen(QColor(mark), max(1.5, rect.width() * 0.12))
            pen.setCapStyle(Qt.RoundCap)
            pen.setJoinStyle(Qt.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            x, y, w, h = rect.x(), rect.y(), rect.width(), rect.height()
            if on:
                path = QPainterPath(QPointF(x + 0.22 * w, y + 0.52 * h))
                path.lineTo(QPointF(x + 0.42 * w, y + 0.72 * h))
                path.lineTo(QPointF(x + 0.78 * w, y + 0.30 * h))
                painter.drawPath(path)
            elif partial:
                painter.drawLine(QPointF(x + 0.25 * w, y + 0.5 * h),
                                 QPointF(x + 0.75 * w, y + 0.5 * h))
        painter.restore()


def stylesheet(tokens: Tokens = LIGHT) -> str:
    """The Qt style sheet of the theme; every colour in it is a token value.

    Text / background pairs are those of :data:`nfqt.tokens.CONTRAST_PAIRS`. Boundaries of inputs,
    check boxes and scroll handles use ``tick`` (WCAG 1.4.11, 3:1), focus is shown by an
    ``accent`` border, disabled controls use ``tick`` text and ``border_input`` frames. The
    arrows of combo and spin boxes stay with Fusion: a style sheet that restyles those
    sub-controls draws no arrow at all unless it names an image file.
    """
    t = tokens
    pt = f"{t.font_small_pt:g}pt", f"{t.font_title_pt:g}pt", f"{t.font_value_large_pt:g}pt"
    small_pt, title_pt, large_pt = pt
    return f"""
QToolTip {{ color: {t.field}; background-color: {t.ink}; border: 1px solid {t.ink};
    padding: 4px 6px; }}

QPushButton, QPushButton[kind="secondary"] {{ color: {t.ink}; background-color: transparent;
    border: 1px solid {t.ink}; padding: 4px 14px; min-height: 20px; font-weight: 500; }}
QPushButton:hover {{ color: {t.ink}; background-color: {t.field}; }}
QPushButton:pressed {{ color: {t.ink}; background-color: {t.chrome_alt}; }}
QPushButton:checked {{ color: {t.white}; background-color: {t.ink}; }}
QPushButton:focus {{ border-color: {t.accent}; }}
QPushButton:disabled {{ color: {t.tick}; background-color: transparent;
    border-color: {t.border_input}; }}
QPushButton[kind="primary"] {{ color: {t.white}; background-color: {t.ink};
    border-color: {t.ink}; }}
QPushButton[kind="primary"]:hover {{ color: {t.white}; background-color: {t.tag_dark};
    border-color: {t.tag_dark}; }}
QPushButton[kind="primary"]:focus {{ border-color: {t.accent}; }}
QPushButton[kind="primary"]:disabled {{ color: {t.ink_muted}; background-color: {t.chrome_alt};
    border-color: {t.chrome_alt}; }}
QPushButton[kind="link"] {{ color: {t.ink}; background-color: transparent; border: none;
    padding: 2px 0px; text-decoration: underline; font-weight: 400; }}
QPushButton[kind="link"]:hover, QPushButton[kind="link"]:focus {{ color: {t.accent_text}; }}
QPushButton[kind="link"]:disabled {{ color: {t.tick}; }}
QPushButton[kind="flat"] {{ color: {t.ink}; background-color: transparent;
    border: 1px solid transparent; }}
QPushButton[kind="flat"]:hover {{ color: {t.ink}; background-color: {t.field}; }}
QPushButton[kind="flat"]:focus {{ border-color: {t.accent}; }}
QPushButton[kind="flat"]:disabled {{ color: {t.tick}; }}

QLineEdit, QAbstractSpinBox, QComboBox, QPlainTextEdit, QTextEdit {{ color: {t.ink};
    background-color: {t.field}; border: 1px solid {t.tick}; selection-color: {t.ink};
    selection-background-color: {t.accent_soft}; }}
QLineEdit, QAbstractSpinBox, QComboBox {{ padding: 3px 6px; min-height: 20px; }}
QLineEdit:focus, QAbstractSpinBox:focus, QComboBox:focus, QPlainTextEdit:focus,
QTextEdit:focus {{ border-color: {t.accent}; }}
QLineEdit:disabled, QAbstractSpinBox:disabled, QComboBox:disabled, QPlainTextEdit:disabled,
QTextEdit:disabled {{ color: {t.tick}; background-color: {t.chrome};
    border-color: {t.border_input}; }}
QComboBox QAbstractItemView {{ color: {t.ink}; background-color: {t.field};
    border: 1px solid {t.border_input}; selection-color: {t.ink};
    selection-background-color: {t.accent_soft}; outline: 0px; }}

QCheckBox, QRadioButton {{ color: {t.ink}; spacing: 8px; }}
QCheckBox:disabled, QRadioButton:disabled {{ color: {t.tick}; }}

QTabBar {{ qproperty-drawBase: 0; }}
QTabWidget::pane {{ border: none; border-top: 1px solid {t.line}; }}
QTabBar::tab {{ color: {t.ink}; background-color: transparent; border: none;
    padding: 5px 14px; margin-right: 2px; min-height: 18px; font-weight: 500; }}
QTabBar::tab:selected {{ color: {t.white}; background-color: {t.ink}; }}
QTabBar::tab:hover:!selected {{ color: {t.ink}; background-color: {t.field}; }}
QTabBar::tab:disabled {{ color: {t.tick}; }}

QScrollBar:vertical {{ background-color: transparent; width: 10px; margin: 0px; }}
QScrollBar:horizontal {{ background-color: transparent; height: 10px; margin: 0px; }}
QScrollBar::handle:vertical {{ background-color: {t.tick}; min-height: 24px; margin: 2px;
    border-radius: 3px; }}
QScrollBar::handle:horizontal {{ background-color: {t.tick}; min-width: 24px; margin: 2px;
    border-radius: 3px; }}
QScrollBar::handle:hover {{ background-color: {t.ink_muted}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0px; height: 0px; border: none;
    background: none; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}

QStatusBar {{ color: {t.ink_muted}; background-color: {t.chrome};
    border-top: 1px solid {t.line}; }}
QStatusBar::item {{ border: none; }}
QStatusBar QLabel {{ color: {t.ink_muted}; }}
QProgressBar {{ color: {t.ink}; background-color: {t.field}; border: 1px solid {t.tick};
    text-align: center; min-height: 14px; max-height: 18px; }}
QProgressBar::chunk {{ background-color: {t.accent_soft}; }}

QMenuBar {{ color: {t.ink}; background-color: {t.chrome}; }}
QMenuBar::item {{ background-color: transparent; padding: 4px 10px; }}
QMenuBar::item:selected {{ color: {t.ink}; background-color: {t.chrome_alt}; }}
QMenu {{ color: {t.ink}; background-color: {t.field}; border: 1px solid {t.border_input};
    padding: 4px 0px; }}
QMenu::item {{ padding: 4px 24px 4px 20px; }}
QMenu::item:selected {{ color: {t.ink}; background-color: {t.accent_soft}; }}
QMenu::item:disabled {{ color: {t.tick}; }}
QMenu::separator {{ height: 1px; background-color: {t.line}; margin: 4px 8px; }}

QGroupBox {{ border: 1px solid {t.line}; margin-top: 16px; padding: 10px 6px 6px 6px; }}
QGroupBox::title {{ color: {t.ink}; subcontrol-origin: margin; subcontrol-position: top left;
    left: 8px; padding: 0px 4px; font-weight: 600; }}
QDockWidget {{ color: {t.ink}; }}
QDockWidget::title {{ color: {t.ink}; background-color: {t.chrome_alt}; padding: 4px 6px;
    text-align: left; }}
QHeaderView::section {{ color: {t.ink}; background-color: {t.chrome_alt}; border: none;
    border-right: 1px solid {t.line}; border-bottom: 1px solid {t.line}; padding: 4px 6px;
    font-weight: 500; }}
QTableView, QListView, QTreeView {{ color: {t.ink}; background-color: {t.field};
    alternate-background-color: {t.surface}; gridline-color: {t.line};
    border: 1px solid {t.line}; selection-color: {t.ink};
    selection-background-color: {t.accent_soft}; }}

QLabel[kind="muted"] {{ color: {t.ink_muted}; }}
QLabel[kind="small"] {{ color: {t.ink_muted}; font-size: {small_pt}; }}
QLabel[kind="title"] {{ color: {t.ink}; font-size: {title_pt}; font-weight: 600; }}
QLabel[kind="value_large"] {{ color: {t.accent}; font-size: {large_pt}; }}
QLabel[kind="accent"] {{ color: {t.accent_text}; }}
QLabel[kind="tag"] {{ color: {t.white}; background-color: {t.accent}; padding: 3px 8px; }}
QLabel[kind="tag_dark"] {{ color: {t.overlay_light}; background-color: {t.tag_dark};
    padding: 3px 8px; }}
QLabel[kind="caption_image"] {{ color: {t.overlay_light}; background-color: {t.image};
    padding: 3px 10px; }}

QFrame[kind="chrome"] {{ color: {t.ink}; background-color: {t.chrome}; }}
QFrame[kind="chrome_alt"] {{ color: {t.ink}; background-color: {t.chrome_alt}; }}
QFrame[kind="surface"] {{ color: {t.ink}; background-color: {t.surface}; }}
QFrame[kind="image"] {{ color: {t.overlay_light}; background-color: {t.image_bg}; }}
"""
