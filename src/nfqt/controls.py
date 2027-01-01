"""Painted controls of the redesign: ruler slider, range ruler, segments, pin, number field, cards.

The controls reproduce the mockups of the OffAxisHolo redesign of 2026-12-27 (light chrome, one red
accent) from :mod:`nfqt.tokens`; every shape is painted with ``QPainter``, no image files:

- :class:`RulerSlider`: tick ruler with the red T handle, optional − / + buttons and a large red
  value ("18,4 µm", mockup 8). ``value_changed`` is live while dragging, ``value_committed(old,
  new)`` comes once on release, on Enter, after a key step and after a button click.
- :class:`RangeRuler`: two handles that cannot cross (search range, mockup 10).
- :class:`SegmentedControl`: "by quality | least squares | off" with the active segment in ink
  (mockups 4–7).
- :class:`PinButton`: the pin of a pinnable row, a red square when pinned (mockup 4).
- :class:`NumberField`: line edit with prefix and unit ("x 262 px", mockup 8); invalid text is
  marked and never committed.
- :class:`Badge`, :class:`LinkButton`, :class:`IconButton` (− + × pop-out search glyphs).
- :class:`ChoiceCards`: selectable cards with a thumbnail or mini curves (mockups 4, 5, 10).
- :class:`SignedBar`: a bar left or right of a centre line (term values, mockup 6).
- :class:`DualRuler`: two linked scales, e.g. rad above and µm below (mockup 7).

Keyboard (sliders): arrows = ``step``, Shift + arrow / drag / wheel = ``fine_step``, Page Up /
Page Down = 10 steps, Home / End = the limits, Enter commits, Esc undoes a change that is not
committed yet. Numbers are shown with :func:`nfqt.i18n.fmt`, so they follow the default
``QLocale`` (German: decimal comma). Every clickable part is at least :data:`MIN_TARGET_PX` high.

Colours are token names of :class:`nfqt.tokens.Tokens` (``"accent"``, ``"series_2"`` …) or
``"#RRGGBB"`` strings; :func:`qcolor` resolves both.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Any

import numpy as np
from PySide6.QtCore import QCoreApplication, QLocale, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QFont, QFontMetricsF, QImage, QPainter, QPainterPath, QPen,
                           QPolygonF)
from PySide6.QtWidgets import (QAbstractButton, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QSizePolicy, QVBoxLayout, QWidget)

from .i18n import fmt
from .numbers import parse_number
from .theme import set_kind
from .tokens import LIGHT, Tokens, parse_color

__all__ = ["MIN_TARGET_PX", "GLYPHS", "qcolor", "nice_step", "paint_glyph", "IconButton",
           "RulerSlider", "RulerTrack", "RangeRuler", "SegmentedControl", "PinButton",
           "NumberField", "Badge", "LinkButton", "CardOption", "ChoiceCards", "SignedBar",
           "DualRuler"]

#: Smallest height (and width of icon buttons) of a clickable part, in logical pixels.
MIN_TARGET_PX = 24
#: Glyphs :func:`paint_glyph` draws.
GLYPHS = ("minus", "plus", "close", "popout", "search", "pin")
#: Page Up / Page Down move this many steps.
PAGE_STEPS = 10
#: A wheel change is committed after this many milliseconds without another wheel event.
WHEEL_COMMIT_MS = 400

_SHIFT = Qt.KeyboardModifier.ShiftModifier
_NAV_KEYS = (Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up, Qt.Key.Key_Down,
             Qt.Key.Key_PageUp, Qt.Key.Key_PageDown, Qt.Key.Key_Home, Qt.Key.Key_End)
_KEEP = object()


def qcolor(color: str | QColor, tokens: Tokens = LIGHT) -> QColor:
    """``QColor`` of a token name (``"accent"``), ``"#RRGGBB"`` or ``"rgba(r,g,b,a)"``.

    Raises ``ValueError`` for anything else, so a typo does not draw black.
    """
    if isinstance(color, QColor):
        return QColor(color)
    if not isinstance(color, str):
        raise ValueError(f"not a colour: {color!r}")
    text = tokens.colors().get(color, color)
    try:
        r, g, b, alpha = parse_color(text)
    except ValueError:
        raise ValueError(f"not a token name, #RRGGBB or rgba(...) colour: {color!r}") from None
    return QColor(r, g, b, round(alpha * 255))


def nice_step(span: float, max_count: int) -> float:
    """Smallest 1-2-5 step (…, 0.1, 0.2, 0.5, 1, 2, 5, 10, …) that divides ``span`` into at most
    ``max_count`` intervals."""
    if not span > 0 or max_count < 1:
        raise ValueError(f"need span > 0 and max_count >= 1, got {span}, {max_count}")
    raw = span / max_count
    exponent = math.floor(math.log10(raw))
    for mantissa in (1, 2, 5, 10):
        step = mantissa * 10.0 ** exponent
        if step >= raw * (1 - 1e-9):
            return round(step, max(0, -exponent) + 1)
    return 10.0 ** (exponent + 1)  # pragma: no cover - the loop always returns


def _decimals_of(step: float) -> int:
    """Digits after the separator a label on a grid of ``step`` needs."""
    return max(0, -math.floor(math.log10(step) + 1e-9))


def _check_limits(minimum: float, maximum: float) -> tuple[float, float]:
    lo, hi = float(minimum), float(maximum)
    if not (math.isfinite(lo) and math.isfinite(hi) and lo < hi):
        raise ValueError(f"need finite minimum < maximum, got {minimum}, {maximum}")
    return lo, hi


def _digits(value: float, limit: int = 9) -> int:
    """Fewest decimals (up to ``limit``) that write ``value`` exactly."""
    for digits in range(limit + 1):
        if abs(round(value, digits) - value) <= 1e-9 * max(1.0, abs(value)):
            return digits
    return limit


def _check_steps(step: float, fine_step: float | None,
                 decimals: int) -> tuple[float, float, int]:
    """Validated ``(step, fine_step, value_decimals)``.

    ``fine_step`` None means ``step / 10``. Values are rounded to ``value_decimals``: the shown
    ``decimals`` or more, so that every step and fine step can be reached.
    """
    step = float(step)
    if not (math.isfinite(step) and step > 0):
        raise ValueError(f"step must be finite and > 0, got {step}")
    if decimals < 0:
        raise ValueError(f"decimals must be >= 0, got {decimals}")
    fine = step / 10.0 if fine_step is None else float(fine_step)
    if not 0 < fine <= step:
        raise ValueError(f"fine_step must be in (0, step], got {fine_step}")
    return step, fine, max(decimals, _digits(step), _digits(fine))


def _shown_decimals(value: float, decimals: int, value_decimals: int) -> int:
    """``decimals``, or more when ``value`` (on the grid of ``value_decimals``) needs them, so
    the shown text never hides a fine step ("18,4" but "18,43")."""
    return max(decimals, min(value_decimals, _digits(value, value_decimals)))


def paint_glyph(painter: QPainter, rect: QRectF, glyph: str, color: QColor,
                width: float = 1.6) -> None:
    """Draw one of :data:`GLYPHS` centred in ``rect`` with a pen of ``width`` px."""
    if glyph not in GLYPHS:
        raise ValueError(f"unknown glyph {glyph!r}; known: {GLYPHS}")
    side = min(rect.width(), rect.height())
    s = side * 0.5  # glyph box
    c = rect.center()
    x0, y0 = c.x() - s / 2, c.y() - s / 2
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    pen = QPen(color, width)
    pen.setCapStyle(Qt.PenCapStyle.SquareCap if glyph in ("minus", "plus") else
                    Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    if glyph in ("minus", "plus"):
        painter.drawLine(QPointF(x0 + s * 0.15, c.y()), QPointF(x0 + s * 0.85, c.y()))
        if glyph == "plus":
            painter.drawLine(QPointF(c.x(), y0 + s * 0.15), QPointF(c.x(), y0 + s * 0.85))
    elif glyph == "close":
        painter.drawLine(QPointF(x0, y0), QPointF(x0 + s, y0 + s))
        painter.drawLine(QPointF(x0 + s, y0), QPointF(x0, y0 + s))
    elif glyph == "popout":
        # a square open at the top right with an arrow leaving through the gap (mockup tiles)
        box = s * 0.8
        bx, by = x0, y0 + s - box
        path = QPainterPath(QPointF(bx + box * 0.45, by))
        path.lineTo(QPointF(bx, by))
        path.lineTo(QPointF(bx, by + box))
        path.lineTo(QPointF(bx + box, by + box))
        path.lineTo(QPointF(bx + box, by + box * 0.55))
        painter.drawPath(path)
        tip = QPointF(x0 + s, y0)
        painter.drawLine(QPointF(bx + box * 0.4, by + box * 0.6), tip)
        painter.drawLine(tip, QPointF(tip.x() - s * 0.42, tip.y()))
        painter.drawLine(tip, QPointF(tip.x(), tip.y() + s * 0.42))
    elif glyph == "search":
        r = s * 0.36
        centre = QPointF(x0 + r, y0 + r)
        painter.drawEllipse(centre, r, r)
        d = r / math.sqrt(2)
        painter.drawLine(QPointF(centre.x() + d, centre.y() + d), QPointF(x0 + s, y0 + s))
    else:  # pin: head, collar, needle (a push pin seen from the side)
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        painter.setPen(pen)
        head = QRectF(c.x() - s * 0.22, y0, s * 0.44, s * 0.5)
        path = QPainterPath(QPointF(head.left(), head.top()))
        path.lineTo(QPointF(head.right(), head.top()))
        path.moveTo(QPointF(head.left() + s * 0.06, head.top()))
        path.lineTo(QPointF(head.left() + s * 0.06, head.bottom()))
        path.moveTo(QPointF(head.right() - s * 0.06, head.top()))
        path.lineTo(QPointF(head.right() - s * 0.06, head.bottom()))
        path.moveTo(QPointF(c.x() - s * 0.36, head.bottom()))
        path.lineTo(QPointF(c.x() + s * 0.36, head.bottom()))
        path.moveTo(QPointF(c.x(), head.bottom()))
        path.lineTo(QPointF(c.x(), y0 + s * 1.05))
        painter.drawPath(path)
    painter.restore()


class IconButton(QAbstractButton):
    """A small button that paints one of :data:`GLYPHS` (− + × pop-out search pin).

    Parameters
    ----------
    glyph : str
    size_px : int
        Side of the square button; at least :data:`MIN_TARGET_PX`.
    color : str
        Token name or ``#RRGGBB`` of the glyph (``"white"`` on a dark tile).
    """

    def __init__(self, glyph: str, *, size_px: int = MIN_TARGET_PX, color: str = "ink",
                 tokens: Tokens = LIGHT, parent: QWidget | None = None):
        super().__init__(parent)
        if glyph not in GLYPHS:
            raise ValueError(f"unknown glyph {glyph!r}; known: {GLYPHS}")
        self.glyph = glyph
        self.tokens = tokens
        self._color = qcolor(color, tokens)
        self._side = max(int(size_px), MIN_TARGET_PX)
        #: Keyboard modifiers of the last mouse release (Shift + click = fine step).
        self.last_modifiers = Qt.KeyboardModifier.NoModifier
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setMinimumSize(self._side, self._side)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)

    def set_color(self, color: str) -> None:
        """Colour of the glyph (token name or ``#RRGGBB``)."""
        self._color = qcolor(color, self.tokens)
        self.update()

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt API
        return QSize(self._side, self._side)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 - Qt API
        self.last_modifiers = event.modifiers()
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event) -> None:  # noqa: N802 - Qt API
        self.last_modifiers = event.modifiers()
        super().keyPressEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt API
        t = self.tokens
        painter = QPainter(self)
        rect = QRectF(self.rect())
        if self.underMouse() and self.isEnabled() and self._color != qcolor("white", t):
            painter.fillRect(rect, qcolor("field" if not self.isDown() else "chrome_alt", t))
        if self.hasFocus():
            painter.setPen(QPen(qcolor("accent", t), 1))
            painter.drawRect(rect.adjusted(0.5, 0.5, -0.5, -0.5))
        color = self._color if self.isEnabled() else qcolor("tick", t)
        paint_glyph(painter, rect, self.glyph, color)
        painter.end()


# ---------------------------------------------------------------------------- ruler slider


class RulerTrack(QWidget):
    """The painted ruler of a :class:`RulerSlider`: ticks, marks and the red T handle.

    It has no focus of its own; mouse input goes to the slider, which owns the value. The
    slider is its parent widget; the track keeps no Python reference to it (rule 7).
    """

    #: Horizontal room at each end, so the handle bar fits at the limits.
    margin_px = 9
    handle_width_px = 15
    handle_height_px = 6
    stem_width_px = 3
    minor_tick_px = 7
    major_tick_px = 11
    mark_text_px = 16

    def __init__(self, slider: RulerSlider):
        super().__init__(slider)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.SizeHorCursor)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._update_height()

    @property
    def slider(self) -> RulerSlider:
        """The :class:`RulerSlider` this track belongs to (its parent widget)."""
        return self.parentWidget()

    def _update_height(self) -> None:
        texts = any(text for _, text, _ in self.slider.marks())
        self.setFixedHeight(34 + (self.mark_text_px if texts else 0))

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt API
        return QSize(240, self.height())

    def minimumSizeHint(self) -> QSize:  # noqa: N802 - Qt API
        return QSize(80, self.height())

    # geometry -------------------------------------------------------------------------
    def _usable(self) -> tuple[float, float]:
        left = float(self.margin_px)
        return left, max(1.0, self.width() - 2.0 * self.margin_px)

    def x_for(self, value: float) -> float:
        """Widget x of ``value``."""
        s = self.slider
        left, width = self._usable()
        return left + (float(value) - s.minimum()) / (s.maximum() - s.minimum()) * width

    def value_at(self, x: float) -> float:
        """Value under widget x (not clamped, not snapped)."""
        s = self.slider
        left, width = self._usable()
        return s.minimum() + (float(x) - left) / width * (s.maximum() - s.minimum())

    def units_per_px(self) -> float:
        """Value units per pixel of the ruler."""
        return (self.slider.maximum() - self.slider.minimum()) / self._usable()[1]

    def tick_step(self) -> float:
        """Distance of two ticks: a 1-2-5 step with at least 12 px between ticks."""
        s = self.slider
        span = s.maximum() - s.minimum()
        return nice_step(span, max(1, int(self._usable()[1] // 12)))

    # input ----------------------------------------------------------------------------
    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt API
        if event.button() == Qt.MouseButton.LeftButton and self.slider.isEnabled():
            self.slider._press(event.position().x(), bool(event.modifiers() & _SHIFT))
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 - Qt API
        if event.buttons() & Qt.MouseButton.LeftButton:
            self.slider._move(event.position().x(), bool(event.modifiers() & _SHIFT))
            event.accept()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 - Qt API
        if event.button() == Qt.MouseButton.LeftButton:
            self.slider._release()
            event.accept()

    # painting -------------------------------------------------------------------------
    def paintEvent(self, event) -> None:  # noqa: N802 - Qt API
        s = self.slider
        t = s.tokens
        enabled = s.isEnabled()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        tick_color = qcolor("tick" if enabled else "border_input", t)
        base_y = self.height() - 4.5
        left, width = self._usable()
        painter.setPen(QPen(tick_color, 1))
        painter.drawLine(QPointF(left, base_y), QPointF(left + width, base_y))
        step = self.tick_step()
        first = math.ceil(s.minimum() / step - 1e-9)
        last = math.floor(s.maximum() / step + 1e-9)
        for i in range(first, last + 1):
            x = round(self.x_for(i * step)) + 0.5
            length = self.major_tick_px if i % s.major_every == 0 else self.minor_tick_px
            painter.drawLine(QPointF(x, base_y), QPointF(x, base_y - length))
        top = float(self.mark_text_px if any(text for _, text, _ in s.marks()) else 0) + 3
        font = QFont(self.font())
        font.setPointSizeF(t.font_small_pt)
        painter.setFont(font)
        metrics = QFontMetricsF(font)
        for value, text, color in s.marks():
            x = round(self.x_for(value)) + 0.5
            mark_color = qcolor(color, t)
            painter.setPen(QPen(mark_color, 2))
            painter.drawLine(QPointF(x, top + 2), QPointF(x, base_y))
            if text:
                w = metrics.horizontalAdvance(text)
                tx = min(max(0.0, x - w / 2), self.width() - w)
                painter.drawText(QPointF(tx, metrics.ascent()), text)
        # the T handle
        hx = self.x_for(s.value())
        handle = qcolor("accent" if enabled else "tick", t)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(handle)
        bar = QRectF(hx - self.handle_width_px / 2, top, self.handle_width_px,
                     self.handle_height_px)
        painter.drawRect(bar)
        painter.drawRect(QRectF(hx - self.stem_width_px / 2, top, self.stem_width_px,
                                base_y - top + 0.5))
        if s.hasFocus():
            painter.setPen(QPen(qcolor("ink", t), 1))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(bar.adjusted(-2, -2, 2, 2))
        painter.end()


class RulerSlider(QWidget):
    """Tick ruler with the red T handle, optional − / + buttons and the value (mockup 8).

    Parameters
    ----------
    minimum, maximum : float
        Limits (finite, ``minimum < maximum``).
    step : float
        Arrow keys, wheel notch, buttons; dragging snaps to multiples of ``step`` from
        ``minimum``.
    fine_step : float, optional
        With Shift held (keys, wheel, buttons, drag); default ``step / 10``. A Shift drag moves
        the handle ``step / fine_step`` times slower than the pointer, from where Shift was
        pressed.
    decimals : int
        Decimals shown at least ("18,4 µm"). Values are kept on the grid of ``step`` and
        ``fine_step`` (:attr:`value_decimals`), and a value that needs more digits shows them
        ("18,43 µm"), so the text never hides a fine step.
    unit : str
        Shown after the value (no-break space).
    major_every : int
        Every n-th tick is long.
    show_value : bool
        Show the value above the ruler, right-aligned.
    large_value : bool
        Show it as the large red value ("18,4 µm").
    show_buttons : bool
        − and + buttons around the value (one step per click, Shift = fine step).
    label : str
        Optional text at the left of the value row (the host translates it).
    tokens : Tokens
    parent : QWidget, optional

    Signals
    -------
    value_changed(float)
        Every change by the user, live while dragging.
    value_committed(float, float)
        ``(old, new)`` once a change is complete: on release, Enter, a key step (a held key:
        once on release), a button click, or 400 ms after the last wheel notch. Not emitted
        when the value ended where it started.

    Notes
    -----
    The wheel acts only while the slider has the keyboard focus, so scrolling a panel does not
    move it by accident. Esc undoes a change that is not committed yet; otherwise Esc is left
    to the parent (a side sheet cancels). Moving on after Esc during a drag starts the change
    again, committed on release; a wheel change not yet committed when a drag starts becomes
    part of that drag. :meth:`set_value` and :meth:`set_range` emit nothing
    unless asked. The accessible description carries the value text.
    """

    value_changed = Signal(float)
    value_committed = Signal(float, float)

    def __init__(self, minimum: float, maximum: float, *, step: float,
                 fine_step: float | None = None, decimals: int = 2, unit: str = "",
                 major_every: int = 5, show_value: bool = True, large_value: bool = False,
                 show_buttons: bool = False, label: str = "", tokens: Tokens = LIGHT,
                 parent: QWidget | None = None):
        limits = _check_limits(minimum, maximum)
        steps = _check_steps(step, fine_step, int(decimals))
        if int(major_every) < 1:
            raise ValueError(f"major_every must be >= 1, got {major_every}")
        super().__init__(parent)
        self._min, self._max = limits
        self.decimals = int(decimals)
        self.step, self.fine_step, self.value_decimals = steps
        self.major_every = int(major_every)
        self.unit = unit
        self.tokens = tokens
        self._value = self._clamp(self._min)
        self._marks: list[tuple[float, str, str]] = []
        self._commit_from: float | None = None
        self._dragging = False
        self._anchor: tuple[float, float] | None = None
        self._wheel_rest = 0.0
        self._wheel_timer = QTimer(self)
        self._wheel_timer.setSingleShot(True)
        self._wheel_timer.setInterval(WHEEL_COMMIT_MS)
        self._wheel_timer.timeout.connect(self._commit)

        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        self.label: QLabel | None = None
        self.value_label: QLabel | None = None
        self.minus_button: IconButton | None = None
        self.plus_button: IconButton | None = None
        if show_value or show_buttons or label:
            row = QHBoxLayout()
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(4)
            if label:
                self.label = QLabel(label, self)
                row.addWidget(self.label)
            row.addStretch(1)
            if show_buttons:
                self.minus_button = self._make_button("minus", -1)
                self.minus_button.setAccessibleName(
                    QCoreApplication.translate("RulerSlider", "Decrease"))
                row.addWidget(self.minus_button)
            if show_value:
                self.value_label = QLabel(self)
                self.value_label.setAlignment(Qt.AlignmentFlag.AlignRight
                                              | Qt.AlignmentFlag.AlignVCenter)
                if large_value:
                    set_kind(self.value_label, "value_large")
                row.addWidget(self.value_label)
            if show_buttons:
                self.plus_button = self._make_button("plus", +1)
                self.plus_button.setAccessibleName(
                    QCoreApplication.translate("RulerSlider", "Increase"))
                row.addWidget(self.plus_button)
            layout.addLayout(row)
        self.track = RulerTrack(self)
        layout.addWidget(self.track)
        self._refresh()

    def _make_button(self, glyph: str, sign: int) -> IconButton:
        button = IconButton(glyph, tokens=self.tokens, parent=self)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        button.clicked.connect(self._on_plus_clicked if sign > 0 else self._on_minus_clicked)
        return button

    # public API -----------------------------------------------------------------------
    def value(self) -> float:
        """The current value."""
        return self._value

    def minimum(self) -> float:
        return self._min

    def maximum(self) -> float:
        return self._max

    def value_text(self) -> str:
        """The value as shown: decimals, unit, separators of the default ``QLocale``."""
        decimals = _shown_decimals(self._value, self.decimals, self.value_decimals)
        return fmt(self._value, decimals, self.unit)

    def set_value(self, value: float, *, emit: bool = False) -> None:
        """Set the value (clamped to the limits, rounded to ``decimals``).

        With ``emit=True`` it emits ``value_changed`` and ``value_committed(old, new)`` when the
        value changed; otherwise nothing.
        """
        old = self._value
        new = self._clamp(value)
        self._value = new
        self._refresh()
        if emit and new != old:
            self.value_changed.emit(new)
            self.value_committed.emit(old, new)

    def set_range(self, minimum: float, maximum: float) -> None:
        """New limits; the value is clamped into them without a signal."""
        self._min, self._max = _check_limits(minimum, maximum)
        self._value = self._clamp(self._value)
        self._refresh()

    def set_marks(self, marks: Sequence[tuple[float, str, str]]) -> None:
        """Coloured marks on the ruler: ``(value, text, colour)``, text drawn above the mark."""
        checked = []
        for value, text, color in marks:
            qcolor(color, self.tokens)  # raises for an unknown colour
            checked.append((float(value), str(text), color))
        self._marks = checked
        self.track._update_height()
        self.track.update()

    def marks(self) -> list[tuple[float, str, str]]:
        """The marks of :meth:`set_marks`."""
        return list(self._marks)

    # value handling -------------------------------------------------------------------
    def _clamp(self, value: float) -> float:
        value = min(max(float(value), self._min), self._max)
        return round(value, self.value_decimals) + 0.0

    def _refresh(self) -> None:
        text = self.value_text()
        if self.value_label is not None:
            self.value_label.setText(text)
        self.setAccessibleDescription(text)
        self.track.update()

    def _set(self, value: float) -> None:
        new = self._clamp(value)
        if new != self._value:
            self._value = new
            self._refresh()
            self.value_changed.emit(new)

    def _begin(self) -> None:
        if self._commit_from is None:
            self._commit_from = self._value

    def _commit(self) -> None:
        self._wheel_timer.stop()
        old, self._commit_from = self._commit_from, None
        if old is not None and old != self._value:
            self.value_committed.emit(old, self._value)

    def _step_size(self, fine: bool) -> float:
        return self.fine_step if fine else self.step

    def _on_minus_clicked(self) -> None:
        self._button_step(self.minus_button, -1)

    def _on_plus_clicked(self) -> None:
        self._button_step(self.plus_button, +1)

    def _button_step(self, button: IconButton, sign: int) -> None:
        self._begin()
        self._set(self._value + sign * self._step_size(bool(button.last_modifiers & _SHIFT)))
        self._commit()

    # mouse (from the track) -----------------------------------------------------------
    def _press(self, x: float, shift: bool) -> None:
        self.setFocus(Qt.FocusReason.MouseFocusReason)
        self._begin()
        self._wheel_timer.stop()  # a pending wheel change joins the drag, committed on release
        self._dragging = True
        if shift:
            self._anchor = (x, self._value)
        else:
            self._anchor = None
            self._set(self._snap(self.track.value_at(x)))

    def _move(self, x: float, shift: bool) -> None:
        if not self._dragging:
            return
        self._begin()  # reopens the gesture after Esc during the drag
        if shift:
            if self._anchor is None:
                self._anchor = (x, self._value)
            ax, av = self._anchor
            delta = (x - ax) * self.track.units_per_px() * self.fine_step / self.step
            self._set(av + round(delta / self.fine_step) * self.fine_step)
        else:
            self._anchor = None
            self._set(self._snap(self.track.value_at(x)))

    def _release(self) -> None:
        if self._dragging:
            self._dragging = False
            self._anchor = None
            self._commit()

    def _snap(self, value: float) -> float:
        return self._min + round((value - self._min) / self.step) * self.step

    # keyboard and wheel ---------------------------------------------------------------
    def keyPressEvent(self, event) -> None:  # noqa: N802 - Qt API
        key = event.key()
        fine = bool(event.modifiers() & _SHIFT)
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self._commit_from is not None:
            self._commit()
            event.accept()
            return
        if key == Qt.Key.Key_Escape and self._commit_from is not None:
            old, self._commit_from = self._commit_from, None
            self._wheel_timer.stop()
            self._anchor = None  # a Shift drag goes on from the restored value
            self._set(old)
            event.accept()
            return
        if key not in _NAV_KEYS:
            super().keyPressEvent(event)
            return
        step = self._step_size(fine)
        targets = {Qt.Key.Key_Right: self._value + step, Qt.Key.Key_Up: self._value + step,
                   Qt.Key.Key_Left: self._value - step, Qt.Key.Key_Down: self._value - step,
                   Qt.Key.Key_PageUp: self._value + PAGE_STEPS * self.step,
                   Qt.Key.Key_PageDown: self._value - PAGE_STEPS * self.step,
                   Qt.Key.Key_Home: self._min, Qt.Key.Key_End: self._max}
        self._begin()
        self._set(targets[key])
        event.accept()

    def keyReleaseEvent(self, event) -> None:  # noqa: N802 - Qt API
        if event.key() in _NAV_KEYS and not event.isAutoRepeat():
            self._commit()
            event.accept()
            return
        super().keyReleaseEvent(event)

    def wheelEvent(self, event) -> None:  # noqa: N802 - Qt API
        if not self.hasFocus() or not self.isEnabled():
            event.ignore()
            return
        delta = event.angleDelta()
        # Some platforms turn Shift + wheel into a horizontal scroll.
        notches = (delta.y() or delta.x()) / 120.0 + self._wheel_rest
        whole = math.trunc(notches)
        self._wheel_rest = notches - whole
        if whole:
            self._begin()
            self._set(self._value + whole * self._step_size(bool(event.modifiers() & _SHIFT)))
            self._wheel_timer.start()
        event.accept()

    def focusOutEvent(self, event) -> None:  # noqa: N802 - Qt API
        if not self._dragging:
            self._commit()
        self.track.update()
        super().focusOutEvent(event)

    def focusInEvent(self, event) -> None:  # noqa: N802 - Qt API
        self.track.update()
        super().focusInEvent(event)


# ---------------------------------------------------------------------------- range ruler


class RangeRuler(QWidget):
    """Two handles on one track that may meet but never cross (search range, mockup 10).

    Parameters
    ----------
    minimum, maximum : float
        Limits; the handles start there.
    step, fine_step, decimals, unit
        As for :class:`RulerSlider`.

    Signals
    -------
    range_changed(float, float)
        ``(low, high)`` live while dragging or with a key held.
    range_committed(object, object)
        ``((old_low, old_high), (new_low, new_high))`` on release, Enter or a key step.

    Notes
    -----
    The keys move the active handle (the low one at first, the one last dragged). Tab moves
    from the low to the high handle before leaving the control, Shift+Tab back.
    """

    range_changed = Signal(float, float)
    range_committed = Signal(object, object)

    margin_px = 8
    handle_width_px = 12
    handle_height_px = 26

    def __init__(self, minimum: float, maximum: float, *, step: float,
                 fine_step: float | None = None, decimals: int = 2, unit: str = "",
                 tokens: Tokens = LIGHT, parent: QWidget | None = None):
        limits = _check_limits(minimum, maximum)
        steps = _check_steps(step, fine_step, int(decimals))
        super().__init__(parent)
        self._min, self._max = limits
        self.decimals = int(decimals)
        self.step, self.fine_step, self.value_decimals = steps
        self.unit = unit
        self.tokens = tokens
        self._values = [self._round(self._min), self._round(self._max)]
        self._active = 0
        self._commit_from: tuple[float, float] | None = None
        self._dragging = False
        self._anchor: tuple[float, float] | None = None
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.SizeHorCursor)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(self.handle_height_px + 8)
        self._describe()

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt API
        return QSize(240, self.height())

    # API ------------------------------------------------------------------------------
    def values(self) -> tuple[float, float]:
        """``(low, high)``."""
        return self._values[0], self._values[1]

    def active_handle(self) -> int:
        """0 for the low handle, 1 for the high one."""
        return self._active

    def set_values(self, low: float, high: float, *, emit: bool = False) -> None:
        """Set both values (clamped to the limits); ``low > high`` raises ``ValueError``.

        With ``emit=True`` it emits ``range_changed`` and ``range_committed`` on a change.
        """
        if float(low) > float(high):
            raise ValueError(f"low {low} is above high {high}")
        old = self.values()
        self._values = [self._clamp(low, 0, check=False), self._clamp(high, 1, check=False)]
        self._after_change(emit=False)
        if emit and self.values() != old:
            self.range_changed.emit(*self.values())
            self.range_committed.emit(old, self.values())

    def set_limits(self, minimum: float, maximum: float) -> None:
        """New limits; the values are clamped into them without a signal."""
        self._min, self._max = _check_limits(minimum, maximum)
        low, high = self.values()
        self._values = [self._round(min(max(low, self._min), self._max)),
                        self._round(min(max(high, self._min), self._max))]
        self._after_change(emit=False)

    def text(self) -> str:
        """"10 to 36 µm" with the separators of the default locale."""
        low, high = self.values()
        return QCoreApplication.translate("RangeRuler", "{low} to {high}").format(
            low=fmt(low, _shown_decimals(low, self.decimals, self.value_decimals)),
            high=fmt(high, _shown_decimals(high, self.decimals, self.value_decimals), self.unit))

    def x_for(self, value: float) -> float:
        width = max(1.0, self.width() - 2.0 * self.margin_px)
        return self.margin_px + (float(value) - self._min) / (self._max - self._min) * width

    def value_at(self, x: float) -> float:
        width = max(1.0, self.width() - 2.0 * self.margin_px)
        return self._min + (float(x) - self.margin_px) / width * (self._max - self._min)

    # internals ------------------------------------------------------------------------
    def _round(self, value: float) -> float:
        return round(float(value), self.value_decimals) + 0.0

    def _clamp(self, value: float, handle: int, *, check: bool = True) -> float:
        lo, hi = self._min, self._max
        if check:
            if handle == 0:
                hi = self._values[1]
            else:
                lo = self._values[0]
        return self._round(min(max(float(value), lo), hi))

    def _describe(self) -> None:
        self.setAccessibleDescription(self.text())

    def _after_change(self, *, emit: bool) -> None:
        self._describe()
        self.update()
        if emit:
            self.range_changed.emit(*self.values())

    def _set_handle(self, handle: int, value: float) -> None:
        new = self._clamp(value, handle)
        if new != self._values[handle]:
            self._values[handle] = new
            self._after_change(emit=True)

    def _begin(self) -> None:
        if self._commit_from is None:
            self._commit_from = self.values()

    def _commit(self) -> None:
        old, self._commit_from = self._commit_from, None
        if old is not None and old != self.values():
            self.range_committed.emit(old, self.values())

    def _snap(self, value: float) -> float:
        return self._min + round((value - self._min) / self.step) * self.step

    # input ----------------------------------------------------------------------------
    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt API
        if event.button() != Qt.MouseButton.LeftButton:
            super().mousePressEvent(event)
            return
        x = event.position().x()
        x_lo, x_hi = self.x_for(self._values[0]), self.x_for(self._values[1])
        if abs(x - x_lo) < abs(x - x_hi):
            self._active = 0
        elif abs(x - x_lo) > abs(x - x_hi):
            self._active = 1
        else:  # handles on top of each other: the side of the click decides
            self._active = 0 if x < x_lo else 1
        self.setFocus(Qt.FocusReason.MouseFocusReason)
        self._begin()
        self._dragging = True
        if event.modifiers() & _SHIFT:
            self._anchor = (x, self._values[self._active])
        else:
            self._anchor = None
            self._set_handle(self._active, self._snap(self.value_at(x)))
        self.update()
        event.accept()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 - Qt API
        if not self._dragging:
            return
        self._begin()  # reopens the gesture after Esc during the drag
        x = event.position().x()
        if event.modifiers() & _SHIFT:
            if self._anchor is None:
                self._anchor = (x, self._values[self._active])
            ax, av = self._anchor
            upp = (self._max - self._min) / max(1.0, self.width() - 2.0 * self.margin_px)
            delta = (x - ax) * upp * self.fine_step / self.step
            self._set_handle(self._active,
                             av + round(delta / self.fine_step) * self.fine_step)
        else:
            self._anchor = None
            self._set_handle(self._active, self._snap(self.value_at(x)))
        event.accept()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 - Qt API
        if self._dragging and event.button() == Qt.MouseButton.LeftButton:
            self._dragging = False
            self._anchor = None
            self._commit()
            event.accept()

    def keyPressEvent(self, event) -> None:  # noqa: N802 - Qt API
        key = event.key()
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self._commit_from is not None:
            self._commit()
            event.accept()
            return
        if key == Qt.Key.Key_Escape and self._commit_from is not None:
            old, self._commit_from = self._commit_from, None
            self._anchor = None  # a Shift drag goes on from the restored values
            self._values = list(old)
            self._after_change(emit=True)
            event.accept()
            return
        if key not in _NAV_KEYS:
            super().keyPressEvent(event)
            return
        step = self.fine_step if event.modifiers() & _SHIFT else self.step
        v = self._values[self._active]
        targets = {Qt.Key.Key_Right: v + step, Qt.Key.Key_Up: v + step,
                   Qt.Key.Key_Left: v - step, Qt.Key.Key_Down: v - step,
                   Qt.Key.Key_PageUp: v + PAGE_STEPS * self.step,
                   Qt.Key.Key_PageDown: v - PAGE_STEPS * self.step,
                   Qt.Key.Key_Home: self._min, Qt.Key.Key_End: self._max}
        self._begin()
        self._set_handle(self._active, targets[key])
        event.accept()

    def keyReleaseEvent(self, event) -> None:  # noqa: N802 - Qt API
        if event.key() in _NAV_KEYS and not event.isAutoRepeat():
            self._commit()
            event.accept()
            return
        super().keyReleaseEvent(event)

    def focusNextPrevChild(self, next: bool) -> bool:  # noqa: N802, A002 - Qt API
        """Tab goes from the low to the high handle before it leaves the control."""
        if next and self._active == 0:
            self._commit()
            self._active = 1
            self.update()
            return True
        if not next and self._active == 1:
            self._commit()
            self._active = 0
            self.update()
            return True
        return super().focusNextPrevChild(next)

    def focusInEvent(self, event) -> None:  # noqa: N802 - Qt API
        if event.reason() == Qt.FocusReason.TabFocusReason:
            self._active = 0
        elif event.reason() == Qt.FocusReason.BacktabFocusReason:
            self._active = 1
        self.update()
        super().focusInEvent(event)

    def focusOutEvent(self, event) -> None:  # noqa: N802 - Qt API
        if not self._dragging:
            self._commit()
        self.update()
        super().focusOutEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt API
        t = self.tokens
        enabled = self.isEnabled()
        painter = QPainter(self)
        y = self.height() / 2
        left, right = self.x_for(self._min), self.x_for(self._max)
        x_lo, x_hi = self.x_for(self._values[0]), self.x_for(self._values[1])
        painter.fillRect(QRectF(left, y - 1.5, right - left, 3),
                         qcolor("tick" if enabled else "border_input", t))
        inner = qcolor("ink" if enabled else "tick", t)
        painter.fillRect(QRectF(x_lo, y - 2, x_hi - x_lo, 4), inner)
        for i, x in enumerate((x_lo, x_hi)):
            rect = QRectF(x - self.handle_width_px / 2, y - self.handle_height_px / 2,
                          self.handle_width_px, self.handle_height_px)
            painter.fillRect(rect, inner)
            if self.hasFocus() and i == self._active:
                painter.setPen(QPen(qcolor("accent", t), 2))
                painter.drawRect(rect.adjusted(-2, -2, 2, 2))
        painter.end()


# ---------------------------------------------------------------------------- segments


class SegmentedControl(QWidget):
    """One choice out of a few, as joined segments; the active one is filled with ink.

    Parameters
    ----------
    options : sequence of (key, text)
        Keys must be unique; texts are shown as given (the host translates them).
    current : key, optional
        Selected key; None selects nothing until :meth:`set_current` or a click.

    Signals
    -------
    changed(object)
        The key the user selected (click or arrow keys); never for :meth:`set_current`.
    """

    changed = Signal(object)

    padding_px = 16

    def __init__(self, options: Sequence[tuple[Any, str]], current: Any = None, *,
                 tokens: Tokens = LIGHT, parent: QWidget | None = None):
        super().__init__(parent)
        self.tokens = tokens
        self._options: list[tuple[Any, str]] = []
        self._enabled: dict[Any, bool] = {}
        self._current: Any = None
        self._hover = -1
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self.set_options(options, current)

    def set_options(self, options: Sequence[tuple[Any, str]], current: Any = None) -> None:
        """Replace the segments (no signal)."""
        keys = [key for key, _ in options]
        if len(set(keys)) != len(keys):
            raise ValueError(f"keys must be unique, got {keys}")
        if not keys:
            raise ValueError("a segmented control needs at least one option")
        self._options = [(key, str(text)) for key, text in options]
        self._enabled = {key: True for key in keys}
        self._current = None
        if current is not None:
            self.set_current(current)
        self.updateGeometry()
        self.update()

    def keys(self) -> list:
        return [key for key, _ in self._options]

    def current(self) -> Any:
        """The selected key, None when nothing is selected."""
        return self._current

    def set_current(self, key: Any) -> None:
        """Select ``key`` without a signal; ``KeyError`` for an unknown key."""
        if key not in self._enabled:
            raise KeyError(key)
        self._current = key
        self._describe()
        self.update()

    def set_enabled_key(self, key: Any, enabled: bool) -> None:
        """Enable or disable one segment (a disabled segment cannot be selected by the user)."""
        if key not in self._enabled:
            raise KeyError(key)
        self._enabled[key] = bool(enabled)
        self.update()

    def is_enabled_key(self, key: Any) -> bool:
        return self._enabled[key]

    def segment_rect(self, index: int) -> QRectF:
        """Rectangle of segment ``index`` in widget coordinates."""
        n = len(self._options)
        width = self.width() / n
        return QRectF(index * width, 0, width, self.height())

    def _describe(self) -> None:
        texts = dict(self._options)
        self.setAccessibleDescription(texts.get(self._current, ""))

    def _select(self, index: int) -> None:
        key = self._options[index][0]
        if not self._enabled[key] or key == self._current:
            return
        self._current = key
        self._describe()
        self.update()
        self.changed.emit(key)

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt API
        metrics = QFontMetricsF(self.font())
        widest = max(metrics.horizontalAdvance(text) for _, text in self._options)
        height = max(MIN_TARGET_PX + 8, round(metrics.height() + 16))
        return QSize(round(len(self._options) * (widest + 2 * self.padding_px)), height)

    def minimumSizeHint(self) -> QSize:  # noqa: N802 - Qt API
        return self.sizeHint()

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt API
        if event.button() == Qt.MouseButton.LeftButton:
            n = len(self._options)
            index = min(n - 1, max(0, int(event.position().x() / (self.width() / n))))
            self._select(index)
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 - Qt API
        n = len(self._options)
        hover = min(n - 1, max(0, int(event.position().x() / (self.width() / n))))
        if hover != self._hover:
            self._hover = hover
            self.update()

    def leaveEvent(self, event) -> None:  # noqa: N802 - Qt API
        self._hover = -1
        self.update()
        super().leaveEvent(event)

    def keyPressEvent(self, event) -> None:  # noqa: N802 - Qt API
        key = event.key()
        if key in (Qt.Key.Key_Left, Qt.Key.Key_Up, Qt.Key.Key_Right, Qt.Key.Key_Down):
            sign = -1 if key in (Qt.Key.Key_Left, Qt.Key.Key_Up) else 1
            keys = self.keys()
            start = keys.index(self._current) if self._current in keys else (
                -1 if sign > 0 else len(keys))
            index = start + sign
            while 0 <= index < len(keys) and not self._enabled[keys[index]]:
                index += sign
            if 0 <= index < len(keys):
                self._select(index)
            event.accept()
            return
        super().keyPressEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt API
        t = self.tokens
        painter = QPainter(self)
        outer = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        painter.fillRect(outer, qcolor("white" if self.isEnabled() else "chrome", t))
        for i, (key, text) in enumerate(self._options):
            rect = self.segment_rect(i)
            active = key == self._current
            usable = self.isEnabled() and self._enabled[key]
            if active:
                painter.fillRect(rect, qcolor("ink" if usable else "tick", t))
                color = qcolor("white", t)
            else:
                if usable and i == self._hover:
                    painter.fillRect(rect.adjusted(1, 1, -1, -1), qcolor("field", t))
                color = qcolor("ink" if usable else "tick", t)
            painter.setPen(color)
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)
        border = "accent" if self.hasFocus() else ("tick" if self.isEnabled() else
                                                    "border_input")
        painter.setPen(QPen(qcolor(border, t), 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(outer)
        painter.end()


# ---------------------------------------------------------------------------- small widgets


class PinButton(QAbstractButton):
    """Checkable pin of a pinnable row: outline pin, or a red square with a white pin.

    ``toggled(bool)`` is the ``QAbstractButton`` signal; Space toggles it from the keyboard.
    """

    def __init__(self, *, tokens: Tokens = LIGHT, parent: QWidget | None = None):
        super().__init__(parent)
        self.tokens = tokens
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setMinimumSize(MIN_TARGET_PX, MIN_TARGET_PX)
        self.setAccessibleName(QCoreApplication.translate("PinButton", "Pin"))
        self.toggled.connect(self._describe)
        self._describe(False)

    def _describe(self, checked: bool) -> None:
        if checked:
            self.setToolTip(QCoreApplication.translate("PinButton", "Unpin"))
        else:
            self.setToolTip(QCoreApplication.translate("PinButton", "Pin"))

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt API
        return QSize(MIN_TARGET_PX + 4, MIN_TARGET_PX + 4)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt API
        t = self.tokens
        painter = QPainter(self)
        side = min(self.width(), self.height())
        rect = QRectF((self.width() - side) / 2, (self.height() - side) / 2, side, side)
        if self.isChecked():
            painter.fillRect(rect, qcolor("accent" if self.isEnabled() else "tick", t))
            color = qcolor("white", t)
        else:
            if self.underMouse() and self.isEnabled():
                painter.fillRect(rect, qcolor("field", t))
            color = qcolor("ink_muted" if self.isEnabled() else "tick", t)
        if self.hasFocus():
            painter.setPen(QPen(qcolor("ink" if self.isChecked() else "accent", t), 1))
            painter.drawRect(rect.adjusted(0.5, 0.5, -1.5, -1.5))
        paint_glyph(painter, rect, "pin", color, width=1.5)
        painter.end()


class LinkButton(QPushButton):
    """Underlined text button (``kind="link"`` of the theme), e.g. "Centre" or "Reset"."""

    def __init__(self, text: str = "", parent: QWidget | None = None):
        super().__init__(text, parent)
        set_kind(self, "link")
        self.setFlat(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        font = QFont(self.font())
        font.setUnderline(True)
        self.setFont(font)
        self.setMinimumHeight(MIN_TARGET_PX)
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)


class Badge(QLabel):
    """A white label with ink text, e.g. "Preview, not applied yet" over the image."""

    def __init__(self, text: str = "", *, tokens: Tokens = LIGHT,
                 parent: QWidget | None = None):
        super().__init__(text, parent)
        self.tokens = tokens
        self.setStyleSheet(f"QLabel {{ color: {tokens.ink}; background-color: {tokens.white}; "
                           "padding: 4px 10px; }")
        self.setMinimumHeight(MIN_TARGET_PX)
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt API
        hint = super().sizeHint()
        return QSize(hint.width(), max(hint.height(), MIN_TARGET_PX))


# ---------------------------------------------------------------------------- number field


class NumberField(QLineEdit):
    """A number with a prefix and a unit inside the box ("x 262 px", mockup 8).

    Parameters
    ----------
    prefix, unit : str
        Drawn muted at the left and right edge; the number is right-aligned between them.
    minimum, maximum : float
        Allowed range (may be ``±inf``).
    decimals : int
        Decimals shown at least, as for :class:`RulerSlider`.
    step, fine_step : float
        Up / Down keys; with Shift ``fine_step`` (default ``step / 10``). A step starts from the
        typed number when the text was edited (one commit from the last committed value);
        invalid text refuses the step and stays.
    value : float, optional
        Start value; default 0 clamped into the range.

    Signals
    -------
    committed(float, float)
        ``(old, new)`` after Enter or leaving the field with a valid changed number, and after
        each Up / Down step.

    Notes
    -----
    Text is read with the decimal separator of the default ``QLocale`` (a German field refuses
    "12.5"). Invalid text (not a number, outside the range) is marked with a red border, the
    reason is the tool tip and the accessible description, and it is not committed; Esc puts
    the last valid value back.
    """

    committed = Signal(float, float)

    def __init__(self, prefix: str = "", unit: str = "", *, decimals: int, minimum: float,
                 maximum: float, step: float, fine_step: float | None = None,
                 value: float | None = None, tokens: Tokens = LIGHT,
                 parent: QWidget | None = None):
        steps = _check_steps(step, fine_step, int(decimals))
        limits = self._check_range(minimum, maximum)
        super().__init__(parent)
        self.prefix, self.unit = prefix, unit
        self.decimals = int(decimals)
        self.step, self.fine_step, self.value_decimals = steps
        self.tokens = tokens
        self._min, self._max = limits
        self._value = self._clamp(0.0 if value is None else value)
        self._valid = True
        self.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.setMinimumHeight(MIN_TARGET_PX + 6)
        metrics = QFontMetricsF(self.font())
        left = metrics.horizontalAdvance(prefix) + 10 if prefix else 0
        right = metrics.horizontalAdvance(unit) + 10 if unit else 0
        self.setTextMargins(round(left), 0, round(right), 0)
        self.setProperty("invalid", False)
        self.editingFinished.connect(self._finish)
        self._show_value()

    @staticmethod
    def _check_range(minimum: float, maximum: float) -> tuple[float, float]:
        lo, hi = float(minimum), float(maximum)
        if math.isnan(lo) or math.isnan(hi) or lo > hi:
            raise ValueError(f"need minimum <= maximum, got {minimum}, {maximum}")
        return lo, hi

    def _clamp(self, value: float) -> float:
        return round(min(max(float(value), self._min), self._max), self.value_decimals) + 0.0

    def value(self) -> float:
        """The last valid value (not the text while it is being edited)."""
        return self._value

    def is_valid(self) -> bool:
        """False while the text is marked invalid."""
        return self._valid

    def set_value(self, value: float, *, emit: bool = False) -> None:
        """Show ``value`` (clamped, rounded); ``emit=True`` emits ``committed`` on a change."""
        old = self._value
        self._value = self._clamp(value)
        self._show_value()
        if emit and old != self._value:
            self.committed.emit(old, self._value)

    def set_limits(self, minimum: float, maximum: float) -> None:
        """New range; the value is clamped into it without a signal."""
        self._min, self._max = self._check_range(minimum, maximum)
        self.set_value(self._value)

    def value_text(self) -> str:
        """The value as shown (without prefix and unit)."""
        return fmt(self._value, _shown_decimals(self._value, self.decimals, self.value_decimals))

    def _show_value(self) -> None:
        self.setText(self.value_text())
        self._mark(None)

    def _mark(self, reason: str | None) -> None:
        self._valid = reason is None
        self.setProperty("invalid", not self._valid)
        self.setToolTip(reason or "")
        self.setAccessibleDescription(reason or "")
        if self._valid:
            self.setStyleSheet("")
        else:
            self.setStyleSheet(f"QLineEdit {{ border: 2px solid {self.tokens.accent}; }}")

    def _parse(self) -> float | str:
        locale = QLocale()
        try:
            value = parse_number(self.text(), locale.decimalPoint(), unit=self.unit)
        except ValueError:
            return QCoreApplication.translate("NumberField", "Not a number")
        if not math.isfinite(value):
            return QCoreApplication.translate("NumberField", "Not a number")
        value = round(value, self.value_decimals) + 0.0
        if value < self._min:
            return QCoreApplication.translate("NumberField", "At least {minimum}").format(
                minimum=fmt(self._min, _shown_decimals(self._min, self.decimals,
                                                       self.value_decimals), self.unit))
        if value > self._max:
            return QCoreApplication.translate("NumberField", "At most {maximum}").format(
                maximum=fmt(self._max, _shown_decimals(self._max, self.decimals,
                                                       self.value_decimals), self.unit))
        return value

    def _finish(self) -> None:
        result = self._parse()
        if isinstance(result, str):
            self._mark(result)
            return
        self.set_value(result, emit=True)

    def keyPressEvent(self, event) -> None:  # noqa: N802 - Qt API
        key = event.key()
        if key in (Qt.Key.Key_Up, Qt.Key.Key_Down):
            base = self._value
            if not self._valid or self.text() != self.value_text():
                # Step from the typed number, as a spin box does; invalid text stays and
                # refuses the step.
                result = self._parse()
                if isinstance(result, str):
                    self._mark(result)
                    event.accept()
                    return
                base = result
            step = self.fine_step if event.modifiers() & _SHIFT else self.step
            self.set_value(base + (step if key == Qt.Key.Key_Up else -step), emit=True)
            event.accept()
            return
        if key == Qt.Key.Key_Escape and (not self._valid
                                         or self.text() != self.value_text()):
            self._show_value()
            event.accept()
            return
        super().keyPressEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt API
        super().paintEvent(event)
        if not (self.prefix or self.unit):
            return
        painter = QPainter(self)
        painter.setPen(qcolor("ink_muted" if self.isEnabled() else "tick", self.tokens))
        rect = QRectF(self.rect()).adjusted(10, 0, -10, 0)
        if self.prefix:
            painter.drawText(rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                             self.prefix)
        if self.unit:
            painter.drawText(rect, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                             self.unit)
        painter.end()


# ---------------------------------------------------------------------------- choice cards


Curve = tuple[Any, Any, str]


@dataclass(frozen=True, eq=False)
class CardOption:
    """One card of :class:`ChoiceCards`.

    Attributes
    ----------
    key : object
    title : str
    subtitle : str
        Muted text below the title; "\\n" starts a new line.
    image : QImage or numpy.ndarray, optional
        Thumbnail above the text (``uint8`` RGB ``(h, w, 3)`` or grey ``(h, w)``), cropped to
        fill the thumbnail box.
    curves : list of (x, y, colour), optional
        Mini curves at the right of a card without an image, on one common x and y range.
    """

    key: Any
    title: str
    subtitle: str = ""
    image: Any = None
    curves: Sequence[Curve] | None = None


def _to_qimage(image: Any) -> QImage | None:
    if image is None:
        return None
    if isinstance(image, QImage):
        return QImage(image)
    array = np.asarray(image)
    if array.dtype != np.uint8 or not (array.ndim == 2 or (array.ndim == 3
                                                           and array.shape[2] == 3)):
        raise ValueError("image must be a QImage or a uint8 array of shape (h, w) or (h, w, 3), "
                         f"got {array.dtype} {array.shape}")
    array = np.ascontiguousarray(array)
    h, w = array.shape[:2]
    if array.ndim == 2:
        return QImage(array.data, w, h, w, QImage.Format.Format_Grayscale8).copy()
    return QImage(array.data, w, h, 3 * w, QImage.Format.Format_RGB888).copy()


def _check_curves(curves: Sequence[Curve] | None, tokens: Tokens) -> list | None:
    if curves is None:
        return None
    checked = []
    for x, y, color in curves:
        x, y = np.asarray(x, float), np.asarray(y, float)
        if x.shape != y.shape or x.ndim != 1:
            raise ValueError(f"curve x and y must be 1-D of equal length, got {x.shape}, "
                             f"{y.shape}")
        checked.append((x, y, qcolor(color, tokens)))
    return checked


class _Card(QWidget):
    """One painted card; selection and focus live in :class:`ChoiceCards`, its parent widget
    (no Python reference back to it, rule 7)."""

    #: Height of the thumbnail box (mockup 4: 126 px at 2408 px width, i.e. 76 px).
    thumb_px = 76
    pad_px = 12

    def __init__(self, owner: ChoiceCards, option: CardOption):
        super().__init__(owner)
        self.option = option
        self.qimage = _to_qimage(option.image)
        self.curves = _check_curves(option.curves, owner.tokens)
        self.enabled_card = True
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._fit()

    @property
    def owner(self) -> ChoiceCards:
        """The :class:`ChoiceCards` of this card (its parent widget)."""
        return self.parentWidget()

    def _lines(self) -> list[str]:
        return self.option.subtitle.split("\n") if self.option.subtitle else []

    def _height(self) -> int:
        metrics = QFontMetricsF(self.font())
        text_h = (1 + len(self._lines())) * metrics.lineSpacing()
        if self.qimage is not None:
            return round(self.thumb_px + 6 + text_h + 2)
        return max(MIN_TARGET_PX + 24, round(text_h + 2 * self.pad_px + 4))

    def _fit(self) -> None:
        self.setFixedHeight(self._height())
        self.updateGeometry()

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt API
        return QSize(140 if self.qimage is not None else 300, self._height())

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt API
        if event.button() == Qt.MouseButton.LeftButton:
            self.owner._clicked(self)
            event.accept()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt API
        t = self.owner.tokens
        selected = self.owner.current() == self.option.key
        usable = self.enabled_card and self.owner.isEnabled()
        focused = self.owner.hasFocus() and self.owner._focus_key() == self.option.key
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        metrics = QFontMetricsF(self.font())
        ink = qcolor("ink" if usable else "tick", t)
        muted = qcolor("ink_muted" if usable else "tick", t)
        if self.qimage is not None:
            box = QRectF(1.5, 1.5, self.width() - 3, self.thumb_px - 3)
            painter.save()
            painter.setClipRect(box)
            if not usable:
                painter.setOpacity(0.4)
            scaled = self.qimage.size().scaled(box.size().toSize(),
                                               Qt.AspectRatioMode.KeepAspectRatioByExpanding)
            target = QRectF(0, 0, scaled.width(), scaled.height())
            target.moveCenter(box.center())
            painter.drawImage(target, self.qimage)
            painter.restore()
            frame = (qcolor("accent", t), 3.0) if selected else (qcolor("ink", t), 1.0)
            painter.setPen(QPen(*frame))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(box)
            text_top = box.bottom() + 6
            text_left = 0.0
        else:
            box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
            painter.fillRect(box, qcolor("white" if usable else "chrome", t))
            frame = (qcolor("accent", t), 3.0) if selected else (
                qcolor("tick" if usable else "border_input", t), 1.0)
            painter.setPen(QPen(*frame))
            painter.drawRect(box.adjusted(frame[1] / 2 - 0.5, frame[1] / 2 - 0.5,
                                          -(frame[1] / 2 - 0.5), -(frame[1] / 2 - 0.5)))
            # radio mark
            r = t.indicator_px / 2
            centre = QPointF(self.pad_px + r, self.height() / 2)
            painter.setPen(QPen(qcolor("accent" if selected and usable else "tick", t), 1.2))
            painter.setBrush(qcolor("field", t))
            painter.drawEllipse(centre, r - 0.5, r - 0.5)
            if selected:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(qcolor("accent" if usable else "tick", t))
                painter.drawEllipse(centre, r * 0.5, r * 0.5)
            text_left = self.pad_px + 2 * r + 10
            lines = 1 + len(self._lines())
            text_top = (self.height() - lines * metrics.lineSpacing()) / 2
            if self.curves:
                self._paint_curves(painter, QRectF(self.width() * 0.52, self.pad_px,
                                                   self.width() * 0.46 - self.pad_px,
                                                   self.height() - 2 * self.pad_px), usable)
        font = QFont(self.font())
        font.setWeight(QFont.Weight.Medium)
        painter.setFont(font)
        painter.setPen(ink)
        y = text_top + metrics.ascent()
        painter.drawText(QPointF(text_left, y), self.option.title)
        painter.setFont(self.font())
        painter.setPen(muted)
        for line in self._lines():
            y += metrics.lineSpacing()
            painter.drawText(QPointF(text_left, y), line)
        if focused:
            pen = QPen(qcolor("ink", t), 1, Qt.PenStyle.DotLine)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5))
        painter.end()

    def _paint_curves(self, painter: QPainter, rect: QRectF, usable: bool) -> None:
        finite = [(x[np.isfinite(x) & np.isfinite(y)], y[np.isfinite(x) & np.isfinite(y)], c)
                  for x, y, c in self.curves]
        finite = [(x, y, c) for x, y, c in finite if x.size >= 2]
        if not finite:
            return
        x_lo = min(float(x.min()) for x, _, _ in finite)
        x_hi = max(float(x.max()) for x, _, _ in finite)
        y_lo = min(float(y.min()) for _, y, _ in finite)
        y_hi = max(float(y.max()) for _, y, _ in finite)
        x_span = x_hi - x_lo or 1.0
        y_span = y_hi - y_lo or 1.0
        painter.setPen(QPen(qcolor("line", self.owner.tokens), 1))
        painter.drawLine(QPointF(rect.left(), rect.bottom()), QPointF(rect.right(), rect.bottom()))
        for x, y, color in finite:
            points = QPolygonF([QPointF(rect.left() + (xi - x_lo) / x_span * rect.width(),
                                        rect.bottom() - (yi - y_lo) / y_span * rect.height())
                                for xi, yi in zip(x, y)])
            painter.setPen(QPen(color if usable else qcolor("tick", self.owner.tokens), 1.4))
            painter.drawPolyline(points)


class ChoiceCards(QWidget):
    """Selectable cards with a thumbnail or mini curves (mockups 4, 5, 10).

    Parameters
    ----------
    options : sequence of CardOption
    current : key, optional
        None selects no card.
    columns : int, optional
        Cards per row; default all in one row when any card has an image, else one column.

    Signals
    -------
    changed(object)
        The key the user selected (click or arrow keys); never for :meth:`set_current`.

    Notes
    -----
    A selected card has a red frame (around the thumbnail, or around the whole card with a red
    radio mark). The arrow keys select the previous / next enabled card.
    """

    changed = Signal(object)

    def __init__(self, options: Sequence[CardOption], current: Any = None, *,
                 columns: int | None = None, tokens: Tokens = LIGHT,
                 parent: QWidget | None = None):
        super().__init__(parent)
        self.tokens = tokens
        keys = [o.key for o in options]
        if not keys or len(set(keys)) != len(keys):
            raise ValueError(f"need at least one card and unique keys, got {keys}")
        has_image = any(o.image is not None for o in options)
        self._columns = int(columns) if columns is not None else (
            len(options) if has_image else 1)
        if self._columns < 1:
            raise ValueError(f"columns must be >= 1, got {columns}")
        self._cards: dict[Any, _Card] = {}
        self._current: Any = None
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(10)
        for i, option in enumerate(options):
            card = _Card(self, option)
            self._cards[option.key] = card
            grid.addWidget(card, i // self._columns, i % self._columns)
        for column in range(self._columns):
            grid.setColumnStretch(column, 1)
        if current is not None:
            self.set_current(current)

    def columns(self) -> int:
        return self._columns

    def keys(self) -> list:
        return list(self._cards)

    def card(self, key: Any) -> QWidget:
        """The widget of one card (``KeyError`` for an unknown key)."""
        return self._cards[key]

    def option(self, key: Any) -> CardOption:
        """The current content of one card."""
        return self._cards[key].option

    def current(self) -> Any:
        return self._current

    def set_current(self, key: Any) -> None:
        """Select ``key`` without a signal (also a disabled card)."""
        if key not in self._cards:
            raise KeyError(key)
        self._current = key
        self.setAccessibleDescription(self._cards[key].option.title)
        self._repaint()

    def set_card_enabled(self, key: Any, enabled: bool) -> None:
        """A disabled card is drawn muted and cannot be selected by the user."""
        self._cards[key].enabled_card = bool(enabled)
        self._cards[key].update()

    def set_content(self, key: Any, *, title: Any = _KEEP, subtitle: Any = _KEEP,
                    image: Any = _KEEP, curves: Any = _KEEP) -> None:
        """Change the content of one card; omitted fields stay."""
        card = self._cards[key]
        changes = {name: value for name, value in (("title", title), ("subtitle", subtitle),
                                                   ("image", image), ("curves", curves))
                   if value is not _KEEP}
        new_image = _to_qimage(changes["image"]) if "image" in changes else card.qimage
        new_curves = (_check_curves(changes["curves"], self.tokens) if "curves" in changes
                      else card.curves)
        card.option = replace(card.option, **changes)
        card.qimage, card.curves = new_image, new_curves
        card._fit()
        card.update()

    def _repaint(self) -> None:
        for card in self._cards.values():
            card.update()

    def _focus_key(self) -> Any:
        return self._current if self._current is not None else next(iter(self._cards))

    def _select(self, key: Any) -> None:
        if not self._cards[key].enabled_card or key == self._current:
            return
        self.set_current(key)
        self.changed.emit(key)

    def _clicked(self, card: _Card) -> None:
        if not self.isEnabled():
            return
        self.setFocus(Qt.FocusReason.MouseFocusReason)
        self._select(card.option.key)

    def keyPressEvent(self, event) -> None:  # noqa: N802 - Qt API
        key = event.key()
        if key in (Qt.Key.Key_Left, Qt.Key.Key_Up, Qt.Key.Key_Right, Qt.Key.Key_Down):
            sign = -1 if key in (Qt.Key.Key_Left, Qt.Key.Key_Up) else 1
            keys = self.keys()
            start = keys.index(self._current) if self._current is not None else (
                -1 if sign > 0 else len(keys))
            index = start + sign
            while 0 <= index < len(keys) and not self._cards[keys[index]].enabled_card:
                index += sign
            if 0 <= index < len(keys):
                self._select(keys[index])
            event.accept()
            return
        super().keyPressEvent(event)

    def focusInEvent(self, event) -> None:  # noqa: N802 - Qt API
        self._repaint()
        super().focusInEvent(event)

    def focusOutEvent(self, event) -> None:  # noqa: N802 - Qt API
        self._repaint()
        super().focusOutEvent(event)


# ---------------------------------------------------------------------------- bars and scales


class SignedBar(QWidget):
    """A bar from a centre line to the left (negative) or right (positive) (mockup 6).

    Parameters
    ----------
    value : float
    max_abs : float
        Value that fills half the width; larger values are clipped (> 0).
    color : str
        Token name or ``#RRGGBB`` of the bar.
    """

    margin_px = 2

    def __init__(self, value: float, max_abs: float, *, color: str = "series_2",
                 tokens: Tokens = LIGHT, parent: QWidget | None = None):
        super().__init__(parent)
        self.tokens = tokens
        self._color = qcolor(color, tokens)
        self._value = float(value)
        self._max_abs = 1.0
        self.set_max_abs(max_abs)
        self.setMinimumSize(60, 20)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt API
        return QSize(160, 22)

    def value(self) -> float:
        return self._value

    def max_abs(self) -> float:
        return self._max_abs

    def set_value(self, value: float) -> None:
        self._value = float(value)
        self.update()

    def set_max_abs(self, max_abs: float) -> None:
        max_abs = float(max_abs)
        if not (math.isfinite(max_abs) and max_abs > 0):
            raise ValueError(f"max_abs must be finite and > 0, got {max_abs}")
        self._max_abs = max_abs
        self.update()

    def centre_x(self) -> float:
        return self.width() / 2

    def bar_rect(self) -> QRectF:
        """The painted bar (empty for NaN or zero)."""
        if not math.isfinite(self._value) and not math.isinf(self._value):
            return QRectF()
        half = self.centre_x() - self.margin_px
        fraction = max(-1.0, min(1.0, self._value / self._max_abs))
        length = abs(fraction) * half
        top = self.height() * 0.3
        height = self.height() * 0.7 - 1
        if fraction >= 0:
            return QRectF(self.centre_x(), top, length, height)
        return QRectF(self.centre_x() - length, top, length, height)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt API
        t = self.tokens
        painter = QPainter(self)
        base = self.height() - 0.5
        painter.setPen(QPen(qcolor("tick", t), 1))
        painter.drawLine(QPointF(self.margin_px, base), QPointF(self.width() - self.margin_px,
                                                                base))
        rect = self.bar_rect()
        if not rect.isEmpty():
            painter.fillRect(rect, self._color if self.isEnabled() else qcolor("tick", t))
        painter.setPen(QPen(qcolor("ink", t), 1))
        x = round(self.centre_x()) + 0.5
        painter.drawLine(QPointF(x, self.height() * 0.15), QPointF(x, base))
        painter.end()


class DualRuler(QWidget):
    """Two linked scales on one line: ``unit_a`` above, ``unit_b = factor · a`` below (mockup 7).

    Parameters
    ----------
    factor : float
        ``b = factor · a`` (> 0), e.g. 1.04 µm per rad.
    unit_a, unit_b : str
        Unit names drawn at the right end of each scale.
    maximum_a : float
        Upper end of scale a (the scales start at 0).
    marker : float, optional
        A red mark at this value of scale a.
    """

    margin_px = 14

    def __init__(self, factor: float, unit_a: str, unit_b: str, *, maximum_a: float,
                 marker: float | None = None, tokens: Tokens = LIGHT,
                 parent: QWidget | None = None):
        super().__init__(parent)
        self.tokens = tokens
        self.unit_a, self.unit_b = unit_a, unit_b
        self._factor = 1.0
        self._max_a = 1.0
        self._marker: float | None = None
        self.set_factor(factor)
        self.set_maximum_a(maximum_a)
        self.set_marker(marker)
        self.setMinimumHeight(84)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt API
        return QSize(320, 92)

    def factor(self) -> float:
        return self._factor

    def marker(self) -> float | None:
        return self._marker

    def set_factor(self, factor: float) -> None:
        factor = float(factor)
        if not (math.isfinite(factor) and factor > 0):
            raise ValueError(f"factor must be finite and > 0, got {factor}")
        self._factor = factor
        self.update()

    def set_maximum_a(self, maximum_a: float) -> None:
        maximum_a = float(maximum_a)
        if not (math.isfinite(maximum_a) and maximum_a > 0):
            raise ValueError(f"maximum_a must be finite and > 0, got {maximum_a}")
        self._max_a = maximum_a
        self.update()

    def set_marker(self, value_a: float | None) -> None:
        """Red mark at ``value_a`` of scale a (None: no mark)."""
        self._marker = None if value_a is None else float(value_a)
        self.update()

    def _maximum(self, scale: str) -> float:
        if scale not in ("a", "b"):
            raise ValueError(f"scale must be 'a' or 'b', got {scale!r}")
        return self._max_a if scale == "a" else self._max_a * self._factor

    def major_step(self, scale: str) -> float:
        return nice_step(self._maximum(scale), 6)

    def major_ticks(self, scale: str) -> list[float]:
        """Labelled tick values of ``scale`` ("a" or "b")."""
        step = self.major_step(scale)
        count = math.floor(self._maximum(scale) / step + 1e-9)
        return [round(i * step, 10) + 0.0 for i in range(count + 1)]

    def label(self, scale: str, value: float) -> str:
        """Tick label: the decimals of the tick step (more if ``value`` needs them, up to 3),
        separators of the default locale."""
        decimals = _decimals_of(self.major_step(scale))
        while decimals < 3 and abs(round(value, decimals) - value) > 1e-9:
            decimals += 1
        return fmt(value, decimals)

    def x_for_a(self, value_a: float) -> float:
        width = max(1.0, self.width() - 2.0 * self.margin_px)
        return self.margin_px + float(value_a) / self._max_a * width

    def x_for_b(self, value_b: float) -> float:
        return self.x_for_a(float(value_b) / self._factor)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt API
        t = self.tokens
        painter = QPainter(self)
        mid = round(self.height() / 2) + 0.5
        painter.fillRect(QRectF(0, 0, self.width(), mid), qcolor("white", t))
        painter.fillRect(QRectF(0, mid, self.width(), self.height() - mid),
                         qcolor("chrome_alt", t))
        ink = qcolor("ink" if self.isEnabled() else "tick", t)
        tick = qcolor("tick", t)
        metrics = QFontMetricsF(self.font())
        painter.setPen(QPen(ink, 1))
        painter.drawLine(QPointF(0, mid), QPointF(self.width(), mid))
        for scale, sign, x_for in (("a", -1, self.x_for_a), ("b", 1, self.x_for_b)):
            step = self.major_step(scale)
            unit = self.unit_a if scale == "a" else self.unit_b
            unit_w = metrics.horizontalAdvance(unit)
            unit_x = self.width() - self.margin_px / 2 - unit_w
            minor = step / 10 if (x_for(step) - x_for(0)) / 10 >= 4 else step / 5
            count = math.floor(self._maximum(scale) / minor + 1e-9)
            painter.setPen(QPen(tick, 1))
            per_major = round(step / minor)
            for i in range(count + 1):
                x = round(x_for(i * minor)) + 0.5
                half = per_major % 2 == 0 and i % (per_major // 2) == 0
                length = 18 if i % per_major == 0 else (11 if half else 6)
                painter.setPen(QPen(ink if i % per_major == 0 else tick, 1))
                painter.drawLine(QPointF(x, mid), QPointF(x, mid + sign * length))
            painter.setPen(ink)
            y = metrics.ascent() + 3 if scale == "a" else self.height() - metrics.descent() - 3
            for value in self.major_ticks(scale):
                text = self.label(scale, value)
                w = metrics.horizontalAdvance(text)
                x = x_for(value) - w / 2
                if x + w > unit_x - 6:
                    continue
                painter.drawText(QPointF(max(0.0, x), y), text)
            painter.drawText(QPointF(unit_x, y), unit)
        if self._marker is not None and 0 <= self._marker <= self._max_a:
            x = self.x_for_a(self._marker)
            painter.setPen(QPen(qcolor("accent", t), 2))
            painter.drawLine(QPointF(x, mid - 22), QPointF(x, mid + 22))
        painter.end()
