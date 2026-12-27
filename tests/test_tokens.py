"""Theme tokens: values measured from the mockups, WCAG 2.x contrast and the teal colour scale."""

import dataclasses

import pytest

from nfqt.tokens import (CONTRAST_PAIRS, LIGHT, TEAL_STOPS, Tokens, contrast_ratio, parse_color,
                         parse_hex, relative_luminance)

#: Values measured from the mockups of 2026-12-27 (plan Q10).
MEASURED = {
    "ink": "#16211D", "ink_muted": "#46554E", "chrome": "#E8ECE9", "chrome_alt": "#D5DCD8",
    "surface": "#F1F4F2", "field": "#F7F9F7", "line": "#A9B4AE", "border_input": "#84918A",
    "tick": "#5B6A63", "image": "#0D262D", "image_bg": "#081418", "accent": "#C8142C",
    "accent_text": "#B01026", "accent_soft": "#F2D3D7", "accent_highlight": "#F8E1E4",
    "series_1": "#16211D", "series_2": "#23787A", "series_warn": "#8A5200",
    "overlay_accent": "#FF4A5C", "overlay_light": "#F7F9F7", "overlay_second": "#7CD0CE",
    "tag_dark": "#33453F", "scrim": "rgba(22,33,29,0.55)", "white": "#FFFFFF",
}

#: Contrast ratios of every pair the theme uses, computed by hand from the WCAG 2.x formula
#: (rounded to two decimals). The test recomputes them, so a token change shows up here.
RATIOS = {
    ("ink", "chrome"): 13.87, ("ink", "chrome_alt"): 11.86, ("ink", "surface"): 14.94,
    ("ink", "field"): 15.64, ("ink", "white"): 16.54, ("ink_muted", "chrome"): 6.59,
    ("ink_muted", "chrome_alt"): 5.64, ("ink_muted", "surface"): 7.10,
    ("ink_muted", "field"): 7.43, ("white", "ink"): 16.54, ("field", "ink"): 15.64,
    ("white", "tag_dark"): 10.18, ("overlay_light", "tag_dark"): 9.62,
    ("white", "accent"): 5.85, ("ink", "accent_soft"): 11.88, ("ink", "accent_highlight"): 13.30,
    ("accent_text", "chrome"): 5.97, ("accent_text", "chrome_alt"): 5.11,
    ("accent_text", "surface"): 6.43, ("accent_text", "field"): 6.73,
    ("accent", "chrome"): 4.90, ("accent", "chrome_alt"): 4.19, ("accent", "surface"): 5.28,
    ("accent", "field"): 5.53, ("overlay_light", "image"): 14.90,
    ("overlay_light", "image_bg"): 17.67,
    ("tick", "chrome"): 4.78, ("tick", "chrome_alt"): 4.08, ("tick", "surface"): 5.14,
    ("tick", "field"): 5.38, ("series_1", "chrome_alt"): 11.86, ("series_2", "chrome_alt"): 3.73,
    ("series_warn", "chrome_alt"): 4.58, ("overlay_accent", "image"): 4.79,
    ("overlay_second", "image"): 8.84,
}


def test_light_holds_the_measured_values():
    for name, value in MEASURED.items():
        assert getattr(LIGHT, name).upper() == value.upper(), name


def test_tokens_are_frozen_and_need_every_value():
    with pytest.raises(dataclasses.FrozenInstanceError):
        LIGHT.accent = "#000000"
    with pytest.raises(TypeError):
        Tokens()  # no silent defaults: a token set names every value
    other = dataclasses.replace(LIGHT, accent="#123456")
    assert other.accent == "#123456" and LIGHT.accent == "#C8142C"


def test_colors_lists_every_colour_token():
    colors = LIGHT.colors()
    assert set(MEASURED) <= set(colors)
    assert all(isinstance(v, str) for v in colors.values())
    assert "font_base_pt" not in colors


def test_type_scale_and_layout_sizes():
    assert (LIGHT.font_base_pt, LIGHT.font_small_pt, LIGHT.font_title_pt,
            LIGHT.font_value_large_pt) == (10, 9, 12, 20)
    assert LIGHT.top_bar_px == 51 and LIGHT.stage_bar_px == 68
    assert LIGHT.bottom_strip_px == 160 and LIGHT.bottom_strip_film_px == 260
    assert LIGHT.left_column_px == 320 and LIGHT.tool_column_px == 80
    assert LIGHT.right_panel_px == 320 and LIGHT.sheet_px == 466
    assert LIGHT.indicator_px == 20


def test_parse_hex_and_color():
    assert parse_hex("#16211D") == (22, 33, 29)
    assert parse_hex("#16211d") == (22, 33, 29)
    for bad in ("16211D", "#1621", "#GG211D", "#16211D00", ""):
        with pytest.raises(ValueError):
            parse_hex(bad)
    assert parse_color("#FFFFFF") == (255, 255, 255, 1.0)
    assert parse_color("rgba(22,33,29,0.55)") == (22, 33, 29, 0.55)
    assert parse_color("rgba( 22, 33, 29, 1 )") == (22, 33, 29, 1.0)
    for bad in ("rgba(22,33,29)", "rgba(300,0,0,1)", "rgba(0,0,0,1.5)", "red"):
        with pytest.raises(ValueError):
            parse_color(bad)


def test_relative_luminance_and_contrast_follow_wcag():
    assert relative_luminance("#000000") == 0.0
    assert relative_luminance("#FFFFFF") == pytest.approx(1.0)
    assert contrast_ratio("#000000", "#FFFFFF") == pytest.approx(21.0)
    assert contrast_ratio("#FFFFFF", "#000000") == pytest.approx(21.0)  # symmetric
    assert contrast_ratio("#777777", "#777777") == pytest.approx(1.0)
    # the three ratios measured in the plan, within ±0.05
    assert contrast_ratio(LIGHT.ink, LIGHT.chrome) == pytest.approx(13.9, abs=0.05)
    assert contrast_ratio(LIGHT.ink_muted, LIGHT.chrome) == pytest.approx(6.6, abs=0.05)
    assert contrast_ratio(LIGHT.accent, LIGHT.chrome) == pytest.approx(4.9, abs=0.05)


def test_every_pair_the_theme_uses_reaches_its_minimum():
    seen = set()
    for pair in CONTRAST_PAIRS:
        ratio = contrast_ratio(getattr(LIGHT, pair.foreground), getattr(LIGHT, pair.background))
        assert ratio >= pair.minimum, pair
        assert pair.minimum in (3.0, 4.5), pair
        assert pair.use, pair
        key = (pair.foreground, pair.background)
        assert key in RATIOS, key
        assert ratio == pytest.approx(RATIOS[key], abs=0.006), key
        seen.add(key)
    assert seen == set(RATIOS)


def test_accent_is_too_weak_for_small_text_on_chrome_alt():
    # why the stylesheet uses accent_text for red body text
    assert contrast_ratio(LIGHT.accent, LIGHT.chrome_alt) < 4.5
    assert contrast_ratio(LIGHT.accent_text, LIGHT.chrome_alt) >= 4.5
    # line is for decorative dividers only, border_input too weak for control boundaries
    assert contrast_ratio(LIGHT.line, LIGHT.chrome) < 3.0
    assert contrast_ratio(LIGHT.border_input, LIGHT.chrome) < 3.0
    texts = {(p.foreground, p.background) for p in CONTRAST_PAIRS}
    assert ("accent", "chrome_alt") in texts  # only as large text (value_large) ...
    assert next(p for p in CONTRAST_PAIRS
                if (p.foreground, p.background) == ("accent", "chrome_alt")).minimum == 3.0
    assert not any("line" in key or "border_input" in key for key in texts)


def test_teal_stops_run_from_dark_petrol_to_cream():
    assert TEAL_STOPS[0].lower() == "#0a1b21" and TEAL_STOPS[-1].lower() == "#f4f1cb"
    assert len(TEAL_STOPS) == 11
    lum = [relative_luminance(c) for c in TEAL_STOPS]
    assert all(b > a for a, b in zip(lum, lum[1:]))  # monotonic brightness
