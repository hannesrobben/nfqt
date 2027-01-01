"""Design tokens of the shared light theme: colours, type scale, layout sizes (no Qt).

The values were measured from the mockups of the OffAxisHolo redesign of 2026-12-27 (light
grey-green chrome, dark teal image area, one red accent); MIRA and the system GUI can share them
(CLAUDE.md, exception to rule 1). :mod:`nfqt.theme` turns them into a Qt style sheet, a palette and
pyqtgraph settings; widgets that paint themselves read them directly.

Contrast follows WCAG 2.x: :func:`contrast_ratio` and :data:`CONTRAST_PAIRS`, the list of every
foreground / background pair the theme draws, each with its minimum (4.5:1 for text, 3:1 for
large text and for graphics such as control boundaries, ticks and curves). Two measured colours
are deliberately kept out of that list:

- ``accent`` reaches only 4.19:1 on ``chrome_alt``, so red body text uses ``accent_text``;
  ``accent`` itself is used for large values, fills and graphics.
- ``line`` (1.79:1 on ``chrome``) and ``border_input`` (2.75:1 on ``chrome``) are below the
  3:1 that WCAG 1.4.11 asks for boundaries of controls. ``line`` draws decorative dividers only;
  the style sheet draws the boundary of inputs, check boxes and scroll handles with ``tick``
  (4.78:1) and uses ``border_input`` only for disabled controls and popup frames.
"""

from __future__ import annotations

import dataclasses
import re
from dataclasses import dataclass

__all__ = ["Tokens", "LIGHT", "TEAL_STOPS", "ContrastPair", "CONTRAST_PAIRS", "parse_hex",
           "parse_color", "relative_luminance", "contrast_ratio"]


@dataclass(frozen=True)
class Tokens:
    """One complete token set; every value is given (no defaults), vary one with ``replace``.

    Colours are ``"#RRGGBB"`` strings (``scrim`` is ``"rgba(r,g,b,alpha)"``); font sizes are in
    points, layout sizes in logical pixels at a window of 1440 × 920.

    Attributes
    ----------
    ink, ink_muted : str
        Text and primary fills; secondary text.
    chrome, chrome_alt, surface, field, white : str
        Top bar and right panel; stage bar, bottom strip and notes; side-sheet body; inputs;
        inactive segment.
    line, border_input, tick : str
        Decorative dividers; input borders of the mockup (see the module notes); ruler ticks and
        control boundaries.
    image, image_bg : str
        Image panel and the area around it.
    accent, accent_text, accent_soft, accent_highlight : str
        The single red: values, selection marks and fills; red text; difference cells and
        selection; search match.
    series_1, series_2, series_warn : str
        Plot curves: first, second, warning (Fresnel error).
    overlay_accent, overlay_light, overlay_second : str
        Drawn on dark images: red marks, outlines and captions, second object and ROIs.
    tag_dark : str
        Background of a dark tag on an image.
    scrim : str
        Translucent cover behind a modal sheet or palette.
    font_base_pt, font_small_pt, font_title_pt, font_value_large_pt : float
        Type scale.
    top_bar_px, stage_bar_px, bottom_strip_px, bottom_strip_film_px, left_column_px,
    tool_column_px, right_panel_px, sheet_px, indicator_px : int
        Layout sizes measured from the mockups (``indicator_px``: side of a check box).
    """

    ink: str
    ink_muted: str
    chrome: str
    chrome_alt: str
    surface: str
    field: str
    white: str
    line: str
    border_input: str
    tick: str
    image: str
    image_bg: str
    accent: str
    accent_text: str
    accent_soft: str
    accent_highlight: str
    series_1: str
    series_2: str
    series_warn: str
    overlay_accent: str
    overlay_light: str
    overlay_second: str
    tag_dark: str
    scrim: str
    font_base_pt: float
    font_small_pt: float
    font_title_pt: float
    font_value_large_pt: float
    top_bar_px: int
    stage_bar_px: int
    bottom_strip_px: int
    bottom_strip_film_px: int
    left_column_px: int
    tool_column_px: int
    right_panel_px: int
    sheet_px: int
    indicator_px: int

    def colors(self) -> dict[str, str]:
        """``{token name: colour}`` of every colour token."""
        return {f.name: getattr(self, f.name) for f in dataclasses.fields(self)
                if isinstance(getattr(self, f.name), str)}


#: The light theme of the mockups (2026-12-27).
LIGHT = Tokens(
    ink="#16211D", ink_muted="#46554E",
    chrome="#E8ECE9", chrome_alt="#D5DCD8", surface="#F1F4F2", field="#F7F9F7", white="#FFFFFF",
    line="#A9B4AE", border_input="#84918A", tick="#5B6A63",
    image="#0D262D", image_bg="#081418",
    accent="#C8142C", accent_text="#B01026", accent_soft="#F2D3D7", accent_highlight="#F8E1E4",
    series_1="#16211D", series_2="#23787A", series_warn="#8A5200",
    overlay_accent="#FF4A5C", overlay_light="#F7F9F7", overlay_second="#7CD0CE",
    tag_dark="#33453F", scrim="rgba(22,33,29,0.55)",
    font_base_pt=10, font_small_pt=9, font_title_pt=12, font_value_large_pt=20,
    top_bar_px=51, stage_bar_px=68, bottom_strip_px=160, bottom_strip_film_px=260,
    left_column_px=320, tool_column_px=80, right_panel_px=320, sheet_px=466,
    indicator_px=20,
)

#: Stops of the teal colour scale, low → high: dark petrol → mint → cream. Taken from the colour
#: bar of mockup 8 at eleven equal steps (each channel within 2 of the sampled pixel).
TEAL_STOPS = ("#0a1b21", "#0d2a33", "#103a46", "#174e58", "#22646a", "#2c7a7b", "#4c9285",
              "#6caa8f", "#8fc19c", "#c2d9b4", "#f4f1cb")


@dataclass(frozen=True)
class ContrastPair:
    """A foreground / background pair drawn by the theme and the contrast it must reach."""

    foreground: str
    background: str
    minimum: float
    use: str


_TEXT = 4.5
_LARGE_OR_GRAPHIC = 3.0
_PANELS = ("chrome", "chrome_alt", "surface", "field")

#: Every pair the theme draws (style sheet, palette, plots, image overlays).
CONTRAST_PAIRS: tuple[ContrastPair, ...] = (
    *(ContrastPair("ink", bg, _TEXT, "body text") for bg in (*_PANELS, "white")),
    *(ContrastPair("ink_muted", bg, _TEXT, "secondary text") for bg in _PANELS),
    ContrastPair("white", "ink", _TEXT, "primary button, selected tab"),
    ContrastPair("field", "ink", _TEXT, "tool tip"),
    ContrastPair("white", "tag_dark", _TEXT, "primary button hover"),
    ContrastPair("overlay_light", "tag_dark", _TEXT, "dark tag on an image"),
    ContrastPair("white", "accent", _TEXT, "red tag"),
    ContrastPair("ink", "accent_soft", _TEXT, "selection, difference cell"),
    ContrastPair("ink", "accent_highlight", _TEXT, "search match"),
    *(ContrastPair("accent_text", bg, _TEXT, "red text, link hover") for bg in _PANELS),
    *(ContrastPair("accent", bg, _LARGE_OR_GRAPHIC, "large value, focus border, check box")
      for bg in _PANELS),
    ContrastPair("overlay_light", "image", _TEXT, "caption on the image panel"),
    ContrastPair("overlay_light", "image_bg", _TEXT, "text in the image area"),
    *(ContrastPair("tick", bg, _LARGE_OR_GRAPHIC, "control boundary, ruler tick, scroll handle")
      for bg in _PANELS),
    ContrastPair("series_1", "chrome_alt", _LARGE_OR_GRAPHIC, "first curve"),
    ContrastPair("series_2", "chrome_alt", _LARGE_OR_GRAPHIC, "second curve"),
    ContrastPair("series_warn", "chrome_alt", _LARGE_OR_GRAPHIC, "warning curve"),
    ContrastPair("overlay_accent", "image", _LARGE_OR_GRAPHIC, "red mark on the image"),
    ContrastPair("overlay_second", "image", _LARGE_OR_GRAPHIC, "second object, ROI"),
)

_HEX = re.compile(r"#([0-9A-Fa-f]{6})")
_RGBA = re.compile(r"rgba\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*([0-9]*\.?[0-9]+)\s*\)")


def parse_hex(color: str) -> tuple[int, int, int]:
    """``"#RRGGBB"`` → ``(r, g, b)`` with 0–255 channels; raises ``ValueError`` otherwise."""
    match = _HEX.fullmatch(color)
    if match is None:
        raise ValueError(f"not a #RRGGBB colour: {color!r}")
    digits = match.group(1)
    return int(digits[0:2], 16), int(digits[2:4], 16), int(digits[4:6], 16)


def parse_color(color: str) -> tuple[int, int, int, float]:
    """``"#RRGGBB"`` or ``"rgba(r,g,b,alpha)"`` → ``(r, g, b, alpha)``, alpha in 0–1."""
    match = _RGBA.fullmatch(color.strip())
    if match is None:
        return (*parse_hex(color), 1.0)
    r, g, b = (int(match.group(i)) for i in (1, 2, 3))
    alpha = float(match.group(4))
    if max(r, g, b) > 255 or not 0.0 <= alpha <= 1.0:
        raise ValueError(f"channel or alpha out of range: {color!r}")
    return r, g, b, alpha


def relative_luminance(color: str) -> float:
    """Relative luminance of a ``"#RRGGBB"`` colour (WCAG 2.x, sRGB, 0 = black, 1 = white).

    Each channel is linearised with the sRGB transfer function (threshold 0.04045; WCAG 2.0 printed
    0.03928, which gives the same result for 8-bit channels) and weighted 0.2126 / 0.7152 / 0.0722.
    """

    def linear(channel: int) -> float:
        c = channel / 255.0
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = parse_hex(color)
    return 0.2126 * linear(r) + 0.7152 * linear(g) + 0.0722 * linear(b)


def contrast_ratio(foreground: str, background: str) -> float:
    """WCAG 2.x contrast ratio ``(L_light + 0.05) / (L_dark + 0.05)``, from 1 to 21.

    The order of the arguments does not matter.
    """
    a, b = relative_luminance(foreground), relative_luminance(background)
    light, dark = max(a, b), min(a, b)
    return (light + 0.05) / (dark + 0.05)
