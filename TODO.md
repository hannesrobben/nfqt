# TODO

Task list of `nfqt`. Format rules: one entry per todo with ID `Q<n>`, title, `[phase: …]`, then Priority, Size
(S / M / L), Depends on, Done when. Sections Open / In Progress / Blocked / Done; Done entries get date, 1–2
sentences and the commit SHAs. Working rule 1: take the open todo with the highest priority whose dependencies are
done. A block is added only when at least two GUIs need it (rule 1 of `CLAUDE.md`).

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
- [ ] Q8: A readable `LogDock` (found during the colleague's review of the system GUI, 2026-12-17; NFS T252) [phase: 1]
  - Priority: medium
  - Size: S
  - Depends on: –
  - Observed: in the system GUI the log shows 2 lines, 6 with the window maximised (offscreen at 1920 × 1080:
    86 px). `LogDock` (`docks.py:59`) sets no minimum height and `AppWindow` no start size, so the central widget
    takes all the height. All three GUIs use this dock.
  - Done when: `LogDock` has a minimum height of a few lines (font metrics, not px) and `AppWindow` gives it about
    8 lines on the first start (`resizeDocks`), the saved state wins afterwards; a level filter (Info / Warning /
    Error) and "Copy all" in the dock; offscreen tests for the start height and the filter.

## Done
- [x] Q7: Readable `ImageView` (found during the GUI design pass of 2026-12-09) — 2026-12-09 — plain axis values instead of the automatic SI prefix ("rad (x0.001)"), colour bar limited to 36 px without stop markers, "No image" placeholder and `clear_image()`; axes stay visible while empty so linked views keep their geometry; `plots.plain_axes` for the GUIs' own PlotWidgets — commits: `6727b9c`, `8c7f816`.
- [x] Q6: A finished job must not keep its busy text in the status line (found during the mira-gui acceptance test of 2026-12-09) — 2026-12-09 — `run_job` replaces its own description or progress text with "Done: <description>" on success; a message set by `on_success` stays — commits: `7135e4d`.
- [x] Q5: Scrolling docks and windows that fit the screen (found during OffAxisHolo L17) — 2026-12-07 — `make_dock` / `AppWindow.add_dock(scroll=True)` put a panel into a resizable scroll area (default off), `fit_to_screen` clamps a restored window to the available screen and centres 85 % on the first start; `AppWindow` applies it on the first show; OffAxisHolo window minimum 1622 × 1124 → about 345 × 410 px — commits: `c2cf201`.
- [x] Q4: Let `offaxisholo.gui.app.MainWindow` subclass `nfqt.app.AppWindow` — 2026-12-05 — `AppWindow` got state hooks (typed state), placeholder / object name and `open_recent`; the OffAxisHolo window keeps only its own parts (AppState, Source menu, About, logged status, workspace shutdown); all GUI tests of the three repos unchanged and green — commits: nfqt `ed7d3f1`, OffAxisHolo `2596264`.
- [x] Q2: Hover tool tips and rectangle selection on `ImageView` — 2026-12-05 — `set_hover(callback)` / `hover_text`, `set_rect_selection` with a rubber band on a ViewBox subclass emitting `rect_selected((x, y, w, h))`; off by default — commits: `f559d0e`.

- [x] Q1: Repository skeleton and first blocks (OffAxisHolo L10) — 2026-12-05 — `pyproject.toml`, `CLAUDE.md`,
  this file, `WORKLOG.md`, blocks `jobs`, `live`, `events`, `image`, `forms`, `plots`, `docks`, `session`,
  `export` with offscreen pytest-qt tests (36 passed) — commits: see branch `feat/l10-skeleton`.
