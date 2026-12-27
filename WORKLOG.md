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
