# WORKLOG

Append-only work log (newest entry at the bottom).

### 2026-12-05 13:04 CET — [L10] Repository skeleton and first building blocks
- **Status:** done
- **Changes:**
  - `pyproject.toml`, `.gitignore` (new): package skeleton
  - `src/nfqt/{__init__,jobs,live,events,image,forms,plots,docks,session,export}.py` (new): blocks B1–B8
  - `tests/{conftest,test_import_hygiene,test_session_export,test_jobs_live_events,test_widgets}.py` (new)
  - `CLAUDE.md`, `TODO.md`, `WORKLOG.md` (new), `README.md`: project files
- **Tests:** `.venv/Scripts/python -m pytest` (PySide6 6.12.1, pyqtgraph 0.14.0, Python 3.14) → 36 passed
- **Commits:** faf407e 34211ca 0db7382 
- **Follow-ups:** Q2, Q3; OffAxisHolo L1 / MIRA MI-91 / NFS T192 build on it

### 2026-12-05 13:36 CET — [L8] Show the whole image when its geometry changes
- **Status:** done
- **Changes:**
  - `src/nfqt/image.py`: `ImageView.set_image` auto-ranges on a new shape or pixel size (found while rendering the OffAxisHolo guide screenshots)
- **Tests:** `.venv/Scripts/python -m pytest` → 36 passed
- **Commits:** `5384b2c` fix(image): show the whole image when its geometry changes [L8]
- **Follow-ups:** –

### 2026-12-05 13:40 CET — [MI-91] Generic main window and image origins
- **Status:** done
- **Changes:**
  - `src/nfqt/app.py` (new): `AppWindow` (generalised OffAxisHolo window frame)
  - `src/nfqt/image.py`: `origin_um` in `ImageView.set_image`
  - `tests/test_app_window.py` (new)
  - `TODO.md`: new Q4 (OffAxisHolo window to subclass AppWindow)
- **Tests:** 38 passed
- **Commits:** `285f0dc`
- **Follow-ups:** Q4

### 2026-12-05 17:39 CET — [Q2] Hover tool tips and rectangle selection on ImageView
- **Status:** done
- **Changes:**
  - `src/nfqt/image.py`: `_SelectViewBox`, `set_hover`, `hover_text`, `set_rect_selection`, `rect_selected`
  - `tests/test_widgets.py`: hover and rectangle-selection tests
  - `TODO.md`: Q2 to Done
- **Tests:** nfqt 40 passed; MIRA GUI 11 passed, OffAxisHolo GUI 51 passed with the changed ViewBox
- **Commits:** `f559d0e` feat(image): add hover tool tips and rectangle selection to ImageView [Q2]
- **Follow-ups:** use in the NFS layout map (T193) and MIRA map views when wanted

### 2026-12-05 17:44 CET — [Q4] OffAxisHolo MainWindow on AppWindow
- **Status:** done
- **Changes:**
  - `src/nfqt/app.py`: state hooks `state_from_session` / `state_to_session` / `state_value` / `set_state_value`, `placeholder`, `object_name`, `open_recent`
  - OffAxisHolo `src/offaxisholo/gui/app.py`: `MainWindow(AppWindow)` (separate commit in that repo)
  - `TODO.md`: Q4 to Done
- **Tests:** nfqt 40 passed; OffAxisHolo GUI 51 passed + import hygiene 25 passed; MIRA GUI 11 passed; NFS GUI 31 passed
- **Commits:** `ed7d3f1` feat(app): add state hooks, placeholder and open_recent to AppWindow [Q4]; OffAxisHolo `2596264` refactor(gui): build MainWindow on nfqt.app.AppWindow [Q4]
- **Follow-ups:** none

### 2026-12-07 16:54 CET — [Q5] Scrolling docks and screen fit
- **Status:** done
- **Changes:**
  - `src/nfqt/docks.py`: `make_dock(scroll=)`, `fit_to_screen`
  - `src/nfqt/app.py`: `add_dock(scroll=)`, screen fit on the first show
  - `tests/test_widgets.py`: scroll dock, clamp / centre, restored too-large window (fails without the fit)
  - `TODO.md`: Q5 to Done
- **Tests:** nfqt 43 passed (offscreen); OffAxisHolo GUI 83 passed with `scroll=True` docks
- **Commits:** `c2cf201` feat(docks): add scrolling docks and keep windows on the screen [Q5]
- **Follow-ups:** MIRA and NFS GUIs may switch their panel docks to `scroll=True`

### 2026-12-09 19:24 CET — [Q6] Status line after a finished job
- **Status:** done
- **Changes:**
  - `src/nfqt/app.py`: `AppWindow.run_job` replaces its own busy text with "Done: <description>" on success
  - `tests/test_app_window.py`: regression test
  - `TODO.md`: Q6 to Done
- **Tests:** nfqt 41 passed (offscreen)
- **Commits:** `7135e4d` fix(app): replace the busy text of a finished job with "Done" [Q6]
- **Follow-ups:** none; branch `fix/job-status-done` from `main`, independent of `feat/q5-fit-screen`

### 2026-12-09 23:27 CET — [Q7] Readable ImageView
- **Status:** done
- **Changes:**
  - `src/nfqt/image.py`: plain axes (no "(x0.001)" SI prefix), `HISTOGRAM_WIDTH_PX = 36`, gradient stop markers hidden (also after `setColorMap`), "No image" placeholder (`placeholder=` argument), `clear_image()`; axes stay visible while empty
  - `src/nfqt/plots.py`: `plain_axes(plot)` helper, exported
  - `tests/test_widgets.py`: test for axes, colour-bar width, ticks, placeholder and `plain_axes`
  - `TODO.md`: Q7 to Done
- **Tests:** nfqt 41 passed; with a temporary merge of Q5 + Q6 + Q7: nfqt 45 passed, OffAxisHolo GUI 63 passed (first version failed `test_views_show_all_stages_linked_with_stats_and_profile` by -0.0019 because toggling the axes moved linked views; fixed in `8c7f816`); MIRA GUI 13 passed; NFS GUI 31 passed. Screenshot before/after checked.
- **Commits:** `6727b9c` feat(image): plain axes, slim colour bar and a placeholder in ImageView [Q7]; `8c7f816` fix(image): keep the axes of an empty ImageView visible [Q7]
- **Follow-ups:** `tests/test_widgets.py` conflicts textually with Q5 when merged (both append tests at the end): keep both sides. The GUIs use `plain_axes` on their own PlotWidgets after this merge (MIRA MI-106, OffAxisHolo L29, NFS T230).

### 2026-12-17 09:57 CET — [Q8] Todo: readable LogDock
- **Status:** done
- **Changes:**
  - `TODO.md`: new Q8 (minimum / start height of the `LogDock`, level filter, copy), found during the colleague's review of the system GUI (NFS T252).
- **Tests:** none (todo bookkeeping only)
- **Commits:** see `git log` of branch `docs/q8-log-dock-todo`
- **Follow-ups:** –

### 2026-12-17 10:40 CET — [Q8] Readable LogDock
- **Status:** done
- **Changes:**
  - `src/nfqt/docks.py`: `LogDock` keeps its records with their level; level filter (`FILTERS`, `set_filter_level`), `copy_all`, minimum height of `MIN_LINES` = 5 lines, `start_height(n_lines)` measured on the shown dock.
  - `src/nfqt/app.py`: `AppWindow.size_log_dock` (only enlarges) on the first show without a stored layout.
  - `tests/test_widgets.py`, `tests/test_app_window.py`: filter / copy, minimum height, enlarge-only and stored-layout tests.
  - `TODO.md`: Q8 → Done.
- **Tests:** nfqt `pytest tests` 48 passed (nfs venv, offscreen); the new window test fails with `size_log_dock` disabled. OffAxisHolo `tests/gui` 57 passed / 2 skipped against this nfqt (oah venv).
- **Finding:** on a fresh 1920 × 1080 screen at 100 % the old dock already showed 13 lines; the colleague's 2–6 lines come from the NFS central workspaces' minimum height (565 px) on a small or scaled screen (1280 × 720 logical: window minimum 739 px). The NFS side is T252.
- **Commits:** `42ccb3b` feat(docks): readable LogDock with level filter and start height [Q8]; bookkeeping in the following `docs(todo)` commit.
- **Follow-ups:** –

### 2026-12-25 22:54 CET — [Q9] Logarithmic axis that labels only 1, 2 and 5
- **Status:** done (on `feat/q9-decade-axis` from `origin/main` 2dd4970, awaiting maintainer acceptance)
- **Changes:**
  - `src/nfqt/plots.py`: `DecadeAxis` (log tick labels only for 1, 2, 5 of a decade)
  - `tests/test_widgets.py`: labels of 0.05 ... 5
  - `TODO.md`: Q9 added under "In Progress" (awaiting acceptance); `WORKLOG.md`: this entry
- **Tests:** the new test failed with the import before; nfqt `pytest tests` 49 passed (`.venv`, offscreen)
- **Commits:** `a6b1543` feat(plots): a log axis that labels only 1, 2 and 5 of every decade [Q9], `2fff03b` style(plots): drop the unused noqa
  of DecadeAxis [Q9]
- **Follow-ups:** MIRA MI-105 uses it; OffAxisHolo L29 can use it for its PSD plot. The local `main` of this checkout was at
  `42257d1` (Q4), behind `origin/main`; the branch starts at `origin/main`.

### 2026-12-27 16:26 CET — [Q10–Q18] Todos for the OffAxisHolo GUI redesign, exception to rule 1
- **Status:** done (todo entries only; the blocks themselves follow on `feat/ui-redesign`)
- **Changes:**
  - `CLAUDE.md`: exception to the two-GUI rule below repository rule 1 (maintainer, 2026-12-27, OffAxisHolo GUI G12):
    the theme and the domain-free widgets of the redesign go into nfqt before a second GUI uses them.
  - `TODO.md`: the same note under the format rules; Q10–Q18 under "Open" (theme, i18n, tables, history, controls,
    sheets and palette, ImageView extensions, split view and filmstrip, plot helpers); Q9 moved to "Done" (merged
    into `main` as `0d1f251`).
  - `WORKLOG.md`: this entry.
- **Tests:** none (documentation only).
- **Commits:** `513d490` docs(claude): exception to rule 1 for the redesign blocks [Q10], `47627a6` docs(todo): add
  Q10–Q18 for the OffAxisHolo redesign [Q10], `60e0e49` docs(todo): record Q9 as merged into main [Q9]; merged into
  `feat/ui-redesign` as `4ceb51b`.
- **Follow-ups:** Q10–Q18 on stream branches (plan of 2026-12-27, OffAxisHolo `docs/gui/DESIGN.md` v2).

### 2026-12-27 16:52 CET — [Q10] Theme tokens, stylesheet, bundled IBM Plex Sans, number formatting
- **Status:** done (stream branch `feat/q10-q11-theme-i18n`, merged into `feat/ui-redesign` as `234c0ea`)
- **Changes:**
  - `src/nfqt/tokens.py` (new, Qt-free): `Tokens` / `LIGHT`, `parse_hex`, `parse_color`, `relative_luminance`, `contrast_ratio`, `CONTRAST_PAIRS`, `TEAL_STOPS`.
  - `src/nfqt/numbers.py` (new, Qt-free): `format_number`, `parse_number` (locale-neutral defaults).
  - `src/nfqt/theme.py` (new): `apply_theme`, `ThemeStyle`, `palette`, `stylesheet`, `configure_pyqtgraph`, `teal_colormap`, `font_path`, `load_bundled_fonts`, `set_kind`.
  - `src/nfqt/fonts/IBMPlexSans-{Regular,Medium,SemiBold}.ttf`, `src/nfqt/fonts/OFL.txt` (new; IBM Plex Sans 3.006, SIL OFL 1.1).
  - `.gitattributes` (new): fonts byte for byte.
  - `tests/test_tokens.py`, `tests/test_numbers.py`, `tests/test_theme.py` (new).
  - Integration (`7bb8df5`): `pyproject.toml` (0.2.0, package data), `src/nfqt/__init__.py`, `CLAUDE.md`, `README.md`; `tests/test_import_hygiene.py` lists the Qt-free modules (merge `79e9fb5`).
- **Tests:** stream: whole nfqt suite 101 passed after Q10; integration: 177 passed (`nfqt/.venv`, offscreen).
- **Commits:** `af1eefa` feat(theme): add Qt-free design tokens and number formatting [Q10], `3ada215` feat(theme): add the light theme with bundled IBM Plex Sans [Q10], `7bb8df5` build: release nfqt 0.2.0 with fonts, catalog and the new modules [Q10].
- **Follow-ups:** input borders use `tick` instead of the mockup's #84918A (2.75:1 < WCAG 3:1) — maintainer to confirm; combo and spin box arrows stay Fusion.

### 2026-12-27 16:53 CET — [Q11] Translation helpers, German catalog, locale-aware axis
- **Status:** done (stream branch `feat/q10-q11-theme-i18n`, merge `234c0ea`)
- **Changes:**
  - `src/nfqt/i18n.py` (new): `install_translators`, `remove_translators`, `set_language`, `fmt`, `RecordingTranslator`, `NFQT_CATALOG`, `nfqt_catalog`.
  - `src/nfqt/translations/nfqt_de.ts`, `nfqt_de.qm` (new): 25 texts, plus the DiffTable text at integration (26).
  - `src/nfqt/forms.py`: `translation_context=` for labels, help and sections; `src/nfqt/docks.py`: extractable filter labels, translated title; `src/nfqt/plots.py`: `LocaleAxis`.
  - `tests/test_i18n.py`, `tests/test_translations_catalog.py` (new).
- **Tests:** i18n + catalog 18 passed; whole suite 119 passed on the stream, 177 after integration.
- **Commits:** `548eb88` feat(i18n): add translation helpers and the German nfqt catalog [Q11], `4edd297` fix(i18n): release loaded translators when a catalog is missing [Q11].
- **Follow-ups:** later streams that add texts rerun lupdate / lrelease (catalog test fails until then, on purpose).

### 2026-12-27 16:54 CET — [Q16] Difference table and Qt-free CSV writer
- **Status:** done (stream branch `feat/q16-q17-table-history`, merged as `79e9fb5`)
- **Changes:**
  - `src/nfqt/table_io.py` (new, Qt-free): `write_csv`, `format_value`, `read_csv`.
  - `src/nfqt/tables.py` (new): `DiffTable`, `default_equal`.
  - `tests/test_table_io.py`, `tests/test_tables.py` (new).
- **Tests:** 20 table tests passed; whole suite 111 on the stream, 177 after integration.
- **Commits:** `4a32bfd`, `4eab80a` feat(tables): DiffTable marks cells that differ from a reference [Q16].
- **Follow-ups:** the theme must not style `QTableView::item` backgrounds (would hide the tint); German callers pass `";"`, `","`, `utf-8-sig`.

### 2026-12-27 16:55 CET — [Q17] Undo history with change descriptions
- **Status:** done (stream branch `feat/q16-q17-table-history`, merge `79e9fb5`)
- **Changes:** `src/nfqt/history.py` (new, Qt-free): `History[T]`; `tests/test_history.py` (new); the duplicate `tests/test_qt_free_modules.py` of both streams was replaced by the hygiene test at the merge.
- **Tests:** history tests passed; whole suite 177 after integration.
- **Commits:** `e2e8012`.
- **Follow-ups:** –

### 2026-12-27 22:30 CET — [Q12] Controls of the redesign
- **Status:** done (branch `feat/q12-q13-controls-sheets`, merged into `feat/ui-redesign` as `b1bb35b`)
- **Changes:** `src/nfqt/controls.py` (new), `tests/test_controls.py` (new).
- **Tests:** 32 passed; whole suite after integration 277 passed.
- **Commits:** `ed3492e` feat(controls): add ruler slider, range ruler and the redesign controls [Q12].
- **Follow-ups:** an earlier run was aborted by a usage limit after this commit; the resumed run kept it.

### 2026-12-27 22:31 CET — [Q13] Side sheet, stage tile bar, command palette
- **Status:** done (same branch, merge `b1bb35b`)
- **Changes:** `src/nfqt/sheets.py`, `src/nfqt/palette.py` (new); `tests/test_sheets.py`, `tests/test_palette.py` (new).
- **Tests:** sheets 12, palette 15 passed.
- **Commits:** `d5f89c0` feat(sheets): add the side sheet and the stage tile bar [Q13], `ace20da` feat(palette): add the command palette over a provider protocol [Q13].
- **Follow-ups:** hosts update inline palette values with `set_value_text`.

### 2026-12-27 22:32 CET — [Q14] ImageView extensions
- **Status:** done (branch `feat/q14-q15-q18-image-plots`, merged as `8604da7`)
- **Changes:** `src/nfqt/image.py`, `tests/test_image_ext.py` (new); integration fix `fef8346` (read-out label outside an f-string for lupdate).
- **Tests:** image_ext 26 passed, test_widgets unchanged and green; whole suite 277 passed.
- **Commits:** `1bfba89` feat(image): slim colour bar, scale bar, tags, profiles, tools [Q14], `4fbb603` fix(image): keep views out of reference cycles that crash the GC [Q14], `fef8346` fix(image): let lupdate find the read-out word "value" [Q14].
- **Follow-ups:** new rule 7 in `CLAUDE.md` (no reference back to the owning widget); pyqtgraph's histogram keeps internal garbage cycles (harmless).

### 2026-12-27 22:33 CET — [Q15] Split view and filmstrip
- **Status:** done (merge `8604da7`)
- **Changes:** `src/nfqt/compare.py`, `src/nfqt/filmstrip.py` (new), `tests/test_compare.py` (new).
- **Tests:** 9 passed.
- **Commits:** `8409bad` feat(compare): split view with "<>" handle and aligned filmstrip [Q15].
- **Follow-ups:** –

### 2026-12-27 22:34 CET — [Q18] Plot helpers
- **Status:** done (merge `8604da7`)
- **Changes:** `src/nfqt/plots.py`, `tests/test_plots_ext.py` (new); integration: `CLAUDE.md` rows, catalog 49 texts (`a4a6535`).
- **Tests:** 6 passed; whole suite 277 passed.
- **Commits:** `9eedd8f` feat(plots): small plots, value marks, cursor pair and curve set [Q18], `a4a6535` docs(claude): describe the controls, sheets, palette and view blocks [Q12].
- **Follow-ups:** –

### 2026-12-27 22:19 CET — Correction of the timestamps of the Q12–Q18 entries
- **Status:** done
- **Changes:** `WORKLOG.md`: this note. The five entries stamped 22:30–22:34 CET on 2026-12-27 (Q12, Q13, Q14, Q15, Q18) were written between 22:10 and 22:15 CET; their times were estimated instead of read from the system clock. The entries themselves stay unchanged (append-only log).
- **Tests:** none.
- **Commits:** the following docs(todo) commit.
- **Follow-ups:** every timestamp is read from the system before writing.

### 2026-12-27 22:20 CET — Correction of the timestamps of the Q10–Q17 entries
- **Status:** done
- **Changes:** `WORKLOG.md`: the four entries stamped 16:52–16:55 CET on 2026-12-27 (Q10, Q11, Q16, Q17) were written at about 16:51 CET (estimated times, not read from the clock). Entries unchanged.
- **Tests:** none.
- **Commits:** the following docs(todo) commit.
- **Follow-ups:** –

### 2027-01-01 22:58 CET — [Q21] Fixes of the OffAxisHolo P4 review
- **Status:** done
- **Changes:** `src/nfqt/image.py` (label tags on rect / point / polyline / mask only on request; a NanoFactorySystem caller broke), `src/nfqt/controls.py` (rest of a ruler drag committed after Esc or a wheel commit; back pointers of `RulerTrack`, `_Card` and the ruler buttons removed; `NumberField` Up/Down steps from the typed number), `src/nfqt/sheets.py` (`StageTile` / `TileBar` without back pointer and closures), `src/nfqt/palette.py` (rows report through signals); tests in `tests/test_controls.py`, `tests/test_image*.py`, `tests/test_sheets.py`, `tests/test_palette.py`.
- **Tests:** full suite 292 passed; OffAxisHolo full suite 1834 passed, 19 skipped against this branch; NanoFactorySystem embedded test 2 passed.
- **Commits:** `5883643`, `4ece752`, `a518782`, `b0207b0`, `21ad372`, `3da36a9`, merge `214cc99`.
- **Follow-ups:** Q20 (visual differences from the mockups that live in nfqt).
