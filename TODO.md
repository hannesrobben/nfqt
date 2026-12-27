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

## Done
- [x] Q10: Theme tokens, stylesheet, bundled IBM Plex Sans and number formatting (OffAxisHolo redesign) — 2026-12-27 — `tokens` and `numbers` (Qt-free; contrast pairs checked: ink/chrome 13.87, ink_muted/chrome 6.59, accent/chrome 4.90), `theme.apply_theme` with IBM Plex Sans 3.006 (SIL OFL 1.1, SHA-256 in the commit body) and fallback, QSS widget kinds, red check boxes painted by a proxy style, `teal_colormap`; input borders use `tick` (4.78:1) because the mockup's #84918A reaches only 2.75:1 (WCAG 1.4.11, open point for the maintainer); version 0.2.0 — commits: `af1eefa`, `3ada215`, integration `7bb8df5`.
- [x] Q11: Translation helpers, German nfqt catalog and locale-aware axis — 2026-12-27 — `i18n` (`install_translators`, `set_language`, `fmt`, `RecordingTranslator`), catalog `translations/nfqt_de.ts/.qm` (26 texts, all finished), `ParamForm(translation_context=)`, extractable LogDock filter labels, `LocaleAxis` — commits: `548eb88`, `4edd297`, integration `7bb8df5`.
- [x] Q16: Difference table and Qt-free CSV writer — 2026-12-27 — `DiffTable` (tint and bold, tooltip and accessible description, `compared_rows`, `formatter`, CSV export), `table_io.write_csv` / `read_csv` (locale-neutral defaults, atomic, refuses an existing file unless `overwrite=True`) — commits: `4a32bfd`, `4eab80a`.
- [x] Q17: Undo history with change descriptions — 2026-12-27 — `history.History[T]` (Qt-free; descriptions, `merge_key`, limit, redo) — commits: `e2e8012`.
- [x] Q9: Logarithmic axis that labels only 1, 2 and 5 of every decade (found during MIRA MI-105; OffAxisHolo L29 needs it too) — 2026-12-27 — `nfqt.plots.DecadeAxis` leaves every log tick label empty except 1, 2 and 5 of a decade; used by MIRA MI-105; merged into main (`0d1f251`) — commits: `a6b1543`, `2fff03b`.
- [x] Q8: A readable `LogDock` (found during the colleague's review of the system GUI, 2026-12-17; NFS T252) — 2026-12-17 — the text pane keeps at least 5 lines (font metrics), `AppWindow.size_log_dock` raises the dock to 8 lines on a first start and only ever enlarges (a stored layout keeps its size); level filter (all / warnings and errors / errors) and "Copy all" without losing records — commits: `42ccb3b`.
- [x] Q7: Readable `ImageView` (found during the GUI design pass of 2026-12-09) — 2026-12-09 — plain axis values instead of the automatic SI prefix ("rad (x0.001)"), colour bar limited to 36 px without stop markers, "No image" placeholder and `clear_image()`; axes stay visible while empty so linked views keep their geometry; `plots.plain_axes` for the GUIs' own PlotWidgets — commits: `6727b9c`, `8c7f816`.
- [x] Q6: A finished job must not keep its busy text in the status line (found during the mira-gui acceptance test of 2026-12-09) — 2026-12-09 — `run_job` replaces its own description or progress text with "Done: <description>" on success; a message set by `on_success` stays — commits: `7135e4d`.
- [x] Q5: Scrolling docks and windows that fit the screen (found during OffAxisHolo L17) — 2026-12-07 — `make_dock` / `AppWindow.add_dock(scroll=True)` put a panel into a resizable scroll area (default off), `fit_to_screen` clamps a restored window to the available screen and centres 85 % on the first start; `AppWindow` applies it on the first show; OffAxisHolo window minimum 1622 × 1124 → about 345 × 410 px — commits: `c2cf201`.
- [x] Q4: Let `offaxisholo.gui.app.MainWindow` subclass `nfqt.app.AppWindow` — 2026-12-05 — `AppWindow` got state hooks (typed state), placeholder / object name and `open_recent`; the OffAxisHolo window keeps only its own parts (AppState, Source menu, About, logged status, workspace shutdown); all GUI tests of the three repos unchanged and green — commits: nfqt `ed7d3f1`, OffAxisHolo `2596264`.
- [x] Q2: Hover tool tips and rectangle selection on `ImageView` — 2026-12-05 — `set_hover(callback)` / `hover_text`, `set_rect_selection` with a rubber band on a ViewBox subclass emitting `rect_selected((x, y, w, h))`; off by default — commits: `f559d0e`.

- [x] Q1: Repository skeleton and first blocks (OffAxisHolo L10) — 2026-12-05 — `pyproject.toml`, `CLAUDE.md`,
  this file, `WORKLOG.md`, blocks `jobs`, `live`, `events`, `image`, `forms`, `plots`, `docks`, `session`,
  `export` with offscreen pytest-qt tests (36 passed) — commits: see branch `feat/l10-skeleton`.
