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

- [ ] Q20: Visual differences from the OffAxisHolo mockups that live in nfqt (found during OffAxisHolo P4) [phase: 6]
  - Priority: low
  - Size: M
  - Depends on: Q10–Q15 (done)
  - Done when: tile bar background uses `chrome_alt` (`sheets.py`); `i18n.fmt` writes the typographic minus U+2212; colour bar length
    and no horizontal bar while a sheet is open (`image.py`); frames of the quantity segments; split divider width (`compare.py`);
    palette overlay no longer covers the status line; "Fertig:" status text of `run_job(done=)`; `ChoiceCards` selected card with an ink
    frame, elided clipped cards, denser ruler ticks (`controls.py`); label weight 500 (`forms.py` / `theme.py`); red line profile with
    round handles. OffAxisHolo screenshots (`tools/gui_screenshots.py`) compared with mockups 1–11 show each item fixed or listed as a
    deviation in OffAxisHolo DESIGN §16.2.

- [ ] Q19: API gaps found while building the OffAxisHolo shell (found during OffAxisHolo L40–L45) [phase: 6]
  - Priority: low
  - Size: S
  - Depends on: Q12–Q15 (done)
  - What: `offaxisholo.gui` works around each of these locally; once nfqt offers them, those workarounds can be removed.
    - `NumberField._mark` clears the host's tool tip after every valid value.
    - `IconButton` has no tool glyphs (pan, line, rect, split) and no undo glyph.
    - `TileBar` cannot set a tile's objectName or tool tip separately from its summary.
    - `restore_window_state` always uses the prefix "main_window".
    - The theme has no `[kind="flat"]:checked` style.
    - `CommandPalette` has no public per-row hook; it needs one, e.g. `PaletteProvider.decorate_row(row, entry)`.
    - `ImageView.link` passes a moved line only one link deep; it should be transitive.
    - `ChoiceCards` cannot show a compact marker such as "not validated" without adding a line.
  - Done when: each point is fixed or rejected with a reason, with tests; OffAxisHolo removes its workarounds in a follow-up todo.

## In Progress

## Done
- [x] Q21: Fixes of the OffAxisHolo P4 review — 2027-01-01 — overlay label tags only on request (NanoFactorySystem caller), rest of a ruler drag committed after Esc or a wheel commit, back pointers and closures of `RulerTrack`, `_Card`, ruler buttons, `StageTile`, `TileBar` and palette rows removed (rule 7 reference cycles), `NumberField` Up/Down steps from the typed number — commits: `5883643`, `4ece752`, `a518782`, `b0207b0`, `21ad372`, `3da36a9`, merge `214cc99`.
- [x] Q12: Controls of the redesign — 2026-12-27 — `controls`: `RulerSlider` (tick ruler, red T handle, ±, large value, Shift fine step), `RangeRuler`, `SegmentedControl`, `PinButton`, `NumberField`, `Badge`, `LinkButton`, `IconButton`, `ChoiceCards`, `SignedBar`, `DualRuler`; minimum target 24 px; numbers in the QLocale — commits: `ed3492e`.
- [x] Q13: Side sheet, stage tile bar and command palette — 2026-12-27 — `sheets.SideSheet` (attach / detach, popout, badge, Esc / Ctrl+Enter, host dismisses after Apply), `TileBar`; `palette.CommandPalette` over a `PaletteProvider` (offscreen render matches mockup 3) — commits: `d5f89c0`, `ace20da`.
- [x] Q14: ImageView extensions — 2026-12-27 — slim colour bar, scale bar, axes / read-out options, ColorMap input, circle / ellipse / text overlays with tags, named live profiles, tools, weak linking; fixed reference cycles that corrupted the heap on garbage collection; read-out label extractable by lupdate — commits: `1bfba89`, `4fbb603`, `fef8346`.
- [x] Q15: Split view and filmstrip — 2026-12-27 — `compare.SplitImageView` (divider with "<>" handle, caption tags), `filmstrip.Filmstrip` (aligned to an axis, red frame, click) — commits: `8409bad` (cycle fix in `4fbb603`).
- [x] Q18: Plot helpers — 2026-12-27 — `mini_plot`, `MarkerLine`, `CursorPair` (two red cursors with a dimension label as in mockup 1), `CurveSet` — commits: `9eedd8f`.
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
