# nfqt

Domain-free Qt building blocks (PySide6 + pyqtgraph) shared by the GUIs of `offaxisholo`, `mira` and
`nanofactorysystem`: background jobs with progress and cancel, a latest-only runner, a live frame pump, an event
bridge, an image view with physical axes and line profiles, forms generated from dataclass field metadata, a log
dock, a light theme with bundled IBM Plex Sans, translation helpers with a German catalog, a comparison table that
marks differences, a Qt-free CSV writer and an undo history, atomic session files and self-describing export bundles.

```bash
python -m pip install -e ".[test]"
python -m pytest
```

See `CLAUDE.md` for the module list and the rules.
