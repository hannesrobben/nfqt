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

- [ ] Q2: Hover tool tips and rectangle selection on `ImageView` (map editors) [phase: 1]
  - Priority: low
  - Size: S
  - Depends on: first use in nanofactorysystem T193 and MIRA MI-92
  - Done when: an optional hover callback shows a tool tip for items under the cursor and a rectangle-selection
    mode emits the selected axis rectangle (IQprep `PositionView` interactions, blueprint B9); tests offscreen.

- [ ] Q3: Sideband circle ROI helper (drag, resize, double click) [phase: 1]
  - Priority: low
  - Size: S
  - Depends on: OffAxisHolo L11 (only one GUI so far; moves here when a second needs it)
  - Done when: kept in `offaxisholo.gui` until a second GUI needs a circle ROI; then moved here with tests.

- [ ] Q4: Let `offaxisholo.gui.app.MainWindow` subclass `nfqt.app.AppWindow` (found during MI-91) [phase: 1]
  - Priority: low
  - Size: S
  - Depends on: –
  - Done when: the OffAxisHolo main window keeps its behaviour and tests but inherits docks, log, operator, session and
    jobs from `AppWindow` (one implementation).

## In Progress

## Blocked

## Done

- [x] Q1: Repository skeleton and first blocks (OffAxisHolo L10) — 2026-12-05 — `pyproject.toml`, `CLAUDE.md`,
  this file, `WORKLOG.md`, blocks `jobs`, `live`, `events`, `image`, `forms`, `plots`, `docks`, `session`,
  `export` with offscreen pytest-qt tests (36 passed) — commits: see branch `feat/l10-skeleton`.
