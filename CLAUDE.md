# CLAUDE.md

This file gives Claude Code guidance when working in this repository.

## Overview

`nfqt` (src layout, Python ≥ 3.12) holds the **domain-free Qt building blocks** shared by the three GUIs of the
2PP system with DHM feedback (decision GUI-E1, 2026-12-02): `offaxisholo.gui` (OffAxisHolo), `mira.gui` (MIRA) and
`nanofactorysystem.gui` (NanoFactorySystem_automated). Created with OffAxisHolo todo L10; designs:
`OffAxisHolo/docs/gui/DESIGN.md` (L0), `MIRA/docs/gui/DESIGN.md` (MI-90),
`NanoFactorySystem_automated/docs/design/SYSTEM_GUI.md` (T191). Blueprint of the blocks:
`Code/Output_Software/50_Blaupause_Bausteine.md` (B1–B8).

Repository: `github.com/hannesrobben/nfqt`, base branch `main`.

Modules (`import nfqt` loads no Qt; import the submodule you use):

| Module | Blocks |
|---|---|
| `jobs` | `Job` (one long operation, `progress(fraction, message)` + cancel token like the cores, traceback logged), `LatestOnly` (newest request wins), `Cancelled` |
| `live` | `FramePump` (latest frame only, stale rule max(2 s, exposure + 1 s); `latest()` or `get(timeout)` subscriptions) |
| `events` | `QtEventBridge` (core events from worker threads → signal in the GUI thread) |
| `image` | `ImageView` (pyqtgraph, µm axes, LUT / histogram or slim colour bar (`colorbar="histogram"\|"slim"\|"none"`, `SlimColorBar`), `show_axes`, `readout`, `background`, scale bar (`ScaleBar`, 1-2-5), `pg.ColorMap` colour maps, read-out in the QLocale, weak linking incl. `link(levels=, profile=)` / `unlink`, overlays (`circle`, `ellipse`, `text`, dashed / filled, tags `TAG_STYLES`), named line profiles with live throttled `profile_moved`, marks and band edges, tools `set_tool`, full screen), `LineProfile`, pure `line_profile`, `symmetric_levels`, `complex_to_rgb` |
| `forms` | `ParamForm` / `FieldEditor` (forms from `field(metadata={"ui": …})`, keys = cores' `UI_KEYS`; `translation_context=` translates labels and help), `field_ui` |
| `plots` | `BoundedLines` (movable limits that never cross), `plain_axes`, `DecadeAxis`, `LocaleAxis` (locale decimal separator), `mini_plot`, `MarkerLine` (value tag "18,4"), `CursorPair` (two red cursors with a dimension label), `CurveSet` (curves by name) |
| `docks` | `LogDock` (logging → dock, thread-safe), `make_dock`, `add_full_screen_action` |
| `session` | `Session` (atomic JSON, version, `.corrupt` renaming, never device actions), `atomic_write_json`, window-state helpers (Qt-free) |
| `export` | `export_bundle` (new folder, `.npy` without pickle, `meta.json` with required `method` / `limitations`, figures) (Qt-free) |
| `tokens` | `Tokens` / `LIGHT` (colours measured from the OffAxisHolo mockups, type scale, sizes), `contrast_ratio`, `CONTRAST_PAIRS`, `TEAL_STOPS` (Qt-free) |
| `numbers` | `format_number` / `parse_number` (locale-neutral defaults; German callers pass `decimal=","`) (Qt-free) |
| `theme` | `apply_theme` (bundled IBM Plex Sans, SIL OFL 1.1, fallback Segoe UI), `stylesheet`, `palette`, `configure_pyqtgraph`, `teal_colormap`, `set_kind` (widget kinds primary / secondary / link / …) |
| `i18n` | `install_translators` (`translations/nfqt_de.qm` + `qtbase_<lang>`), `set_language`, `fmt`, `RecordingTranslator` (misses, pseudo mode) |
| `tables` | `DiffTable` (difference from a reference column: tint **and** bold, tooltip / accessible description; `compared_rows`, `formatter`, `to_rows`, `export_csv`), `default_equal` |
| `table_io` | `write_csv` (locale-neutral defaults, atomic, `overwrite=False` refuses an existing file), `format_value`, `read_csv` (Qt-free) |
| `history` | `History[T]` (undo / redo of states with descriptions, `merge_key`, `limit`) (Qt-free) |
| `controls` | `RulerSlider` (tick ruler, red T handle, −/+ buttons, large value; `value_changed` live, `value_committed(old, new)`; Shift = fine step), `RangeRuler`, `SegmentedControl`, `PinButton`, `NumberField` (prefix / unit, invalid input refused), `Badge`, `LinkButton`, `IconButton`, `ChoiceCards` / `CardOption`, `SignedBar`, `DualRuler`, `qcolor`, `paint_glyph` |
| `sheets` | `SideSheet` (title, scrolling body, Reset / Cancel / Apply, preview badge, `attach` / `detach` over a host, `popout` / `popin`; Esc = cancel, Ctrl+Enter = apply; the host calls `dismiss()` after applying), `TileBar` / `StageTile` (stage tiles with summary and pop-out button) |
| `palette` | `CommandPalette` over a `PaletteProvider` (`search`, `set_pinned`): highlighted matches, inline editor of the current row, pin, "Open dialog", `set_value_text`; `PaletteEntry`, `highlight_html` |
| `compare` | `SplitImageView` (before / after in one view: draggable divider, "<>" handle, caption tags, shared LUT and levels), `ScreenTag`, `SplitHandle` |
| `filmstrip` | `Filmstrip` (thumbnails aligned to positions on an axis, selected one framed red, `clicked(key)`, keyboard), `FilmItem` |

## Commands

```bash
python -m venv .venv && .venv/Scripts/python -m pip install -e ".[test]"   # or: uv sync / uv pip install -e ".[test]"
.venv/Scripts/python -m pytest        # offscreen (QT_QPA_PLATFORM=offscreen in tests/conftest.py)
```

## Repository rules

1. **No domain logic.** Nothing about holograms, stages, registration or print runs; such code lives in the GUI
   package of its repository. A block goes in only when at least two GUIs need it.
   Exception to the two-GUI rule (maintainer, 2026-12-27, OffAxisHolo GUI G12): the theme and the domain-free
   widgets of the OffAxisHolo redesign go into nfqt before a second GUI uses them, so MIRA and the system GUI can
   share the style.
2. Dependencies: PySide6, pyqtgraph, NumPy only. `nfqt` never imports `offaxisholo`, `mira`, `dhmconnect` or
   `nanofactorysystem` (`tests/test_import_hygiene.py`); cores are used by duck typing.
3. `import nfqt`, `nfqt.session`, `nfqt.export`, `nfqt.tokens`, `nfqt.numbers`, `nfqt.table_io` and `nfqt.history` load no
   Qt. Visible texts go through `tr()` / `QCoreApplication.translate`; after adding texts run `pyside6-lupdate` on
   `src/nfqt/*.py` into `src/nfqt/translations/nfqt_de.ts`, translate, `pyside6-lrelease`. lupdate turns `#:` comments
   into translator comments, so modules with translatable texts use plain `#` comments.
4. No computation in the GUI thread beyond drawing; long work goes through `Job` / `LatestOnly`.
5. Code adapted from the colleague's software (permission GUI-E10) carries "Adapted from <project>/<module>
   (colleague, used with permission)" in its docstring and the commit body; never a 1:1 copy.
6. Units in names (`_um`, `_s`), axis 0 = y, axis 1 = x, images drawn as stored (no display convention, GUI-E11).
7. A widget or graphics item never holds a Python reference back to the widget that owns it (stored bound method,
   `functools.partial`, back pointer); use signals or weak references. A cycle through a live, Python-owned Qt widget
   corrupted the heap when the garbage collector freed it (found during Q14).

## Maintainer Instructions (Hannes)

The shared rules of `_system/CLAUDE.md` apply unchanged: English everywhere; session start (read `TODO.md`,
the latest `WORKLOG.md` entries); mandatory append-only `WORKLOG.md` entry per task (timestamp from the system,
every changed file listed); Definition of Done (criteria met, tests pass, NumPy-style docstrings, no new
TODO/FIXME, committed and logged); todo handling (In Progress / Blocked / Done with date and SHAs); feature branches
from `main` (`feat/…`, `fix/…`, `docs/…`), one topic per commit, Conventional Commits with body, `Files:` list and
`Refs:`; no push, amend, rebase or force-push unless asked; do not edit `## Current Status` / `## Status Update
Anchor`.

Testing conventions: tests run offscreen without a display and without the four repositories; tests that need
PySide6 / pytest-qt skip themselves without them; tests write only to `tmp_path`; never weaken assertions to pass.

## Current Status
No status written yet (file created 2026-12-05).

## Status Update Anchor
No anchor set yet.
