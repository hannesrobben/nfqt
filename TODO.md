# TODO

Task list of `nfqt`. Format rules: one entry per todo with ID `Q<n>`, title, `[phase: …]`, then Priority, Size
(S / M / L), Depends on, Done when. Sections Open / In Progress / Blocked / Done; Done entries get date, 1–2
sentences and the commit SHAs. Working rule 1: take the open todo with the highest priority whose dependencies are
done. A block is added only when at least two GUIs need it (rule 1 of `CLAUDE.md`).

Exception to the two-GUI rule (maintainer, 2026-12-27, OffAxisHolo GUI G12): the theme and the domain-free widgets
of the OffAxisHolo redesign go into nfqt before a second GUI uses them, so MIRA and the system GUI can share the
style. Q10–Q18 implement it; design and mockup numbers: OffAxisHolo `docs/gui/DESIGN.md` §15–§16 (L33).

## Phase plan

| Phase | Content | Todos |
|---|---|---|
| 0 | Repository and first blocks (OffAxisHolo L10) | Q1 |
| 1 | Blocks needed while the three GUIs are built | Q2– |

## Open

- [ ] Q3: Sideband circle ROI helper (drag, resize, double click) [phase: 1]
  - Priority: low
  - Size: S
  - Depends on: OffAxisHolo L11 (only one GUI so far; moves here when a second needs it)
  - Done when: kept in `offaxisholo.gui` until a second GUI needs a circle ROI; then moved here with tests.

- [ ] Q10: Theme tokens, stylesheet, bundled IBM Plex Sans and number formatting (for OffAxisHolo L36–L47, GUI redesign of 2026-12-27) [phase: 1]
  - Priority: high
  - Size: M
  - Depends on: –
  - Done when:
    - `src/nfqt/tokens.py` (no Qt): frozen `Tokens` with `LIGHT` holding at least the values measured from the
      mockups: ink `#16211D`, ink_muted `#46554E`, chrome `#E8ECE9`, chrome_alt `#D5DCD8`, surface `#F1F4F2`,
      field `#F7F9F7`, line `#A9B4AE`, image `#0D262D`, image_bg `#081418`, accent `#C8142C`, accent_text
      `#B01026`, accent_soft `#F2D3D7`, series_2 `#23787A`; `TEAL_STOPS` (dark petrol → mint → cream);
      `relative_luminance(hex)` and `contrast_ratio(fg, bg)`.
    - `src/nfqt/numbers.py` (no Qt): `format_number(value, decimals, *, decimal=".")` and
      `parse_number(text, *, decimal=".")` with locale-neutral defaults; German callers pass `decimal=","`
      (`format_number(18.4, 1, decimal=",") == "18,4"`, round trip through `parse_number`).
    - `src/nfqt/theme.py`: `apply_theme(app, tokens=LIGHT, *, font_family="IBM Plex Sans") -> str` returns the
      family actually in use and falls back to Segoe UI (or the system sans) when the bundled fonts cannot be
      loaded; `stylesheet(tokens)`, `configure_pyqtgraph(tokens)`, `teal_colormap() -> pg.ColorMap`.
    - `src/nfqt/fonts/IBMPlexSans-{Regular,Medium,SemiBold}.ttf` and `OFL.txt` from `github.com/IBM/plex`
      (SIL OFL 1.1), shipped as package data; the commit body lists the SHA-256 of each file.
    - Version 0.2.0 in `nfqt.__version__` and `pyproject.toml` (OffAxisHolo checks it).
    - Tests green: `tests/test_tokens.py` (`contrast_ratio` gives ink/chrome 13.9, ink_muted/chrome 6.6 and
      accent/chrome 4.9 within ±0.05; every text/background pair used by `stylesheet` reaches 4.5:1, so red
      text on chrome_alt uses `accent_text` because `accent` reaches only 4.2:1 there; `line` is used only for
      dividers), `tests/test_numbers.py`, `tests/test_theme.py` (offscreen: Plex loaded; fallback with the font
      files hidden; every colour in the stylesheet is a token value), and `tests/test_import_hygiene.py`
      asserts that `nfqt.tokens` and `nfqt.numbers` load no Qt.

- [ ] Q11: Translation helpers, German nfqt catalog and locale-aware axis (for OffAxisHolo L36–L47, GUI redesign of 2026-12-27) [phase: 1]
  - Priority: high
  - Size: M
  - Depends on: Q10 (same stream, merged first)
  - Done when:
    - `src/nfqt/i18n.py`: `install_translators(app, language, catalogs) -> list[QTranslator]` installs the given
      catalogs and `qtbase_<language>` from `QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)`;
      `set_language(language)` sets `QLocale.setDefault`; `fmt(value, decimals, unit="")` formats through
      `QLocale`; `RecordingTranslator(base=None, *, pseudo=False)` collects untranslated `(context, source)`
      pairs in `.misses` (pseudo mode marks every translated text).
    - Catalog `src/nfqt/translations/nfqt_de.ts` and `.qm`, shipped as package data (directory `translations/`,
      not `i18n/`, so it does not clash with `i18n.py`); every message translated, placeholders equal.
    - `forms.py`: `ParamForm(..., translation_context="fields")` translates labels and help texts through
      `QCoreApplication.translate(translation_context, …)`.
    - `docks.py:84` no longer passes the level-filter labels to `self.tr` as a variable (lupdate cannot extract
      that); the labels become extractable literals.
    - `plots.LocaleAxis`: tick strings use the decimal separator of the default locale.
    - `tests/test_i18n.py` green: German gives "18,4" and English "18.4"; with the real `nfqt_de.qm` a
      `RecordingTranslator` records no misses over `AppWindow` and `LogDock`; a `ParamForm` label is translated
      in its context; a fixture resets the default locale and removes installed translators after each test.

- [ ] Q16: Difference table and Qt-free CSV writer (for OffAxisHolo L36–L47, GUI redesign of 2026-12-27) [phase: 1]
  - Priority: medium
  - Size: S
  - Depends on: – (runs parallel to Q10; the tint colour is an argument, default `#F2D3D7` = `accent_soft`)
  - Done when:
    - `src/nfqt/tables.py`: `DiffTable(QTableWidget)` with `set_data(row_labels, column_labels, cells, *,
      reference_column=0, highlight=True)`; a cell that differs from the reference column gets the tint **and**
      bold text, a second cue besides colour (variants table, mockup 2); `to_rows()`, `export_csv(path, **kw)`.
    - `src/nfqt/table_io.py` (no Qt): `write_csv(path, header, rows, *, delimiter=",", decimal=".")` with
      locale-neutral defaults (German callers pass `";"` and `","`); written atomically (temporary file, then
      replace, so a save dialog may overwrite a file the user chose).
    - `tests/test_tables.py` and `tests/test_table_io.py` green; `tests/test_import_hygiene.py` asserts that
      `nfqt.table_io` loads no Qt.

- [ ] Q17: Undo history with change descriptions (for OffAxisHolo L36–L47, GUI redesign of 2026-12-27) [phase: 1]
  - Priority: high
  - Size: S
  - Depends on: –
  - Done when:
    - `src/nfqt/history.py` (no Qt): generic `History[T](limit=200)` with `push(description, before, after, *,
      merge_key=None)` (a push with the same `merge_key` as the previous entry merges into it, so a drag gives
      one entry), `undo() -> T | None`, `redo() -> T | None`, `can_undo`, `can_redo`, `undo_text`, `redo_text`
      (the description shown next to the undo button, mockup 9) and `clear()`; a new push clears the redo
      stack; above `limit` the oldest entries are dropped.
    - `tests/test_history.py` green; `tests/test_import_hygiene.py` asserts that `nfqt.history` loads no Qt.

- [ ] Q12: Ruler slider and the other controls of the redesign (for OffAxisHolo L36–L47, GUI redesign of 2026-12-27) [phase: 1]
  - Priority: high
  - Size: L
  - Depends on: Q10
  - Done when:
    - `src/nfqt/controls.py` provides:
      - `RulerSlider`: tick ruler, red T handle, optional −/+ buttons, large value; Shift = fine step for drag,
        keys and wheel; `value_changed(float)` live while dragging, `value_committed(old, new)` once on release,
        Enter or a key step; `set_value(v, *, emit=False)`, `set_range`, `set_marks` (mockups 8, 9).
      - `RangeRuler` (two handles that cannot cross; `range_changed`, `range_committed`; mockup 10),
        `SegmentedControl` (arrow keys, `changed(key)`; mockups 4–7), `PinButton` (painted icon, no image
        files), `NumberField` (prefix, unit, decimals, limits, fine step, `committed(old, new)`; mockup 8),
        `Badge`, `ChoiceCards` (title, subtitle, optional image or curves; mockups 4, 5, 7, 10), `SignedBar`
        (bar left or right of zero; mockup 6), `DualRuler` (two linked scales; mockup 7) and `LinkButton`.
    - Colours come from `nfqt.tokens`; shown numbers follow the default `QLocale`; every control works with the
      keyboard and has a click target of at least 24 px.
    - `tests/test_controls.py` green (signals, Shift fine step, handles never cross, keyboard).

- [ ] Q13: Side sheet, stage tile bar and command palette (for OffAxisHolo L36–L47, GUI redesign of 2026-12-27) [phase: 1]
  - Priority: high
  - Size: M
  - Depends on: Q10; Q12 (same stream; `Badge`, `PinButton`)
  - Done when:
    - `src/nfqt/sheets.py`: `SideSheet` (header with title and close, body, footer Reset / Cancel / Apply,
      optional footer link, preview badge "Preview, not applied yet", Esc = cancel, Ctrl+Enter = apply,
      pop-out as a floating window; signals `apply_requested`, `cancel_requested`, `reset_requested`,
      `link_requested`, `closed`; mockups 4–7, 10, 11) and `TileBar` (tiles with title, summary and pop-out
      icon; `set_tiles`, `set_summary`, `set_active`; `tile_clicked(key)`, `popout_clicked(key)`; mockup 8).
    - `src/nfqt/palette.py`: `CommandPalette` over a `PaletteProvider` protocol (`search(text)`,
      `set_pinned(key, pinned)`): matches highlighted, inline editor per entry, pin toggle, "Open dialog"
      button; Enter opens the dialog of the current entry (`open_requested(key)`), Esc closes (mockup 3).
    - `tests/test_sheets.py` and `tests/test_palette.py` green.

- [ ] Q14: ImageView extensions for the redesign, every default unchanged (for OffAxisHolo L36–L47, GUI redesign of 2026-12-27) [phase: 1]
  - Priority: high
  - Size: L
  - Depends on: Q10, Q11
  - Done when:
    - `src/nfqt/image.py` gains, each off by default or equal to today's behaviour: `show_axes`;
      `colorbar="histogram"|"slim"|"none"` (the choice survives `_show_empty`); `scale_bar`; `cmap` as a
      `pg.ColorMap`; overlay kinds `circle`, `ellipse` and `text`, `style="dashed"`, and `OverlayItem.label`
      drawn as a tag (mockups 8, 10); several line profiles with a live signal while dragging;
      `set_tool("pan"|"line"|"rect"|"split")`; `link(other, *, levels=, profile=)` and `unlink(other)`; the
      read-out formatted through `nfqt.i18n.fmt`.
    - `tests/test_image_ext.py` green; `tests/test_widgets.py` unchanged and green.

- [ ] Q15: Split view and filmstrip (for OffAxisHolo L36–L47, GUI redesign of 2026-12-27) [phase: 1]
  - Priority: medium
  - Size: M
  - Depends on: Q14 (same stream)
  - Done when:
    - `src/nfqt/compare.py`: `SplitImageView` (two images in one view, before / after labels, round "<>"
      handle, `split_moved(float)`; mockups 6, 9).
    - `src/nfqt/filmstrip.py`: `Filmstrip` (thumbnails with captions, aligned with the positions of a ruler,
      selected frame marked, `clicked(key)`; mockup 9).
    - `tests/test_compare.py` (split view and filmstrip) green.

- [ ] Q18: Plot helpers: small plots, value marks, cursor pair, curve set (for OffAxisHolo L36–L47, GUI redesign of 2026-12-27) [phase: 1]
  - Priority: medium
  - Size: S
  - Depends on: Q10, Q11 (`LocaleAxis`, `fmt`)
  - Done when:
    - `src/nfqt/plots.py` gains `mini_plot(parent=None, *, tokens=LIGHT, axes=False)`, `MarkerLine` (vertical
      line with a value tag such as "18,4"; mockups 5, 8), `CursorPair` (two cursors built on `BoundedLines`
      with a distance label between them; mockup 7) and `CurveSet` (`set_curves({name: (x, y, color)})`;
      focus curves of mockups 8, 10).
    - `tests/test_plots_ext.py` green.

## In Progress

- [~] Q9: Logarithmic axis that labels only 1, 2 and 5 of every decade (found during MIRA MI-105; OffAxisHolo L29 needs it too) (awaiting maintainer acceptance) [phase: 1]
  - Priority: low
  - Size: S
  - Depends on: –
  - Done when: `nfqt.plots.DecadeAxis` leaves every log tick label empty except 1, 2 and 5 of a decade; tested.
  - Status: implemented on branch `feat/q9-decade-axis` (commits `a6b1543`, `2fff03b`), used by MIRA MI-105 on its branch `feat/ready-2026-12`; not merged.

## Done
- [x] Q8: A readable `LogDock` (found during the colleague's review of the system GUI, 2026-12-17; NFS T252) — 2026-12-17 — the text pane keeps at least 5 lines (font metrics), `AppWindow.size_log_dock` raises the dock to 8 lines on a first start and only ever enlarges (a stored layout keeps its size); level filter (all / warnings and errors / errors) and "Copy all" without losing records — commits: `42ccb3b`.
- [x] Q7: Readable `ImageView` (found during the GUI design pass of 2026-12-09) — 2026-12-09 — plain axis values instead of the automatic SI prefix ("rad (x0.001)"), colour bar limited to 36 px without stop markers, "No image" placeholder and `clear_image()`; axes stay visible while empty so linked views keep their geometry; `plots.plain_axes` for the GUIs' own PlotWidgets — commits: `6727b9c`, `8c7f816`.
- [x] Q6: A finished job must not keep its busy text in the status line (found during the mira-gui acceptance test of 2026-12-09) — 2026-12-09 — `run_job` replaces its own description or progress text with "Done: <description>" on success; a message set by `on_success` stays — commits: `7135e4d`.
- [x] Q5: Scrolling docks and windows that fit the screen (found during OffAxisHolo L17) — 2026-12-07 — `make_dock` / `AppWindow.add_dock(scroll=True)` put a panel into a resizable scroll area (default off), `fit_to_screen` clamps a restored window to the available screen and centres 85 % on the first start; `AppWindow` applies it on the first show; OffAxisHolo window minimum 1622 × 1124 → about 345 × 410 px — commits: `c2cf201`.
- [x] Q4: Let `offaxisholo.gui.app.MainWindow` subclass `nfqt.app.AppWindow` — 2026-12-05 — `AppWindow` got state hooks (typed state), placeholder / object name and `open_recent`; the OffAxisHolo window keeps only its own parts (AppState, Source menu, About, logged status, workspace shutdown); all GUI tests of the three repos unchanged and green — commits: nfqt `ed7d3f1`, OffAxisHolo `2596264`.
- [x] Q2: Hover tool tips and rectangle selection on `ImageView` — 2026-12-05 — `set_hover(callback)` / `hover_text`, `set_rect_selection` with a rubber band on a ViewBox subclass emitting `rect_selected((x, y, w, h))`; off by default — commits: `f559d0e`.

- [x] Q1: Repository skeleton and first blocks (OffAxisHolo L10) — 2026-12-05 — `pyproject.toml`, `CLAUDE.md`,
  this file, `WORKLOG.md`, blocks `jobs`, `live`, `events`, `image`, `forms`, `plots`, `docks`, `session`,
  `export` with offscreen pytest-qt tests (36 passed) — commits: see branch `feat/l10-skeleton`.
