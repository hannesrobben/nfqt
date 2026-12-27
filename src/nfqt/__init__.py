"""nfqt — domain-free Qt building blocks shared by the GUIs of the 2PP system (GUI-E1).

Users: ``offaxisholo.gui``, ``mira.gui`` and ``nanofactorysystem.gui``. Rules: no domain logic,
dependencies only PySide6, pyqtgraph and NumPy, and a block goes in only when at least two GUIs
need it. ``import nfqt`` loads no Qt; import the submodules you use:

- ``nfqt.jobs``: ``Job`` (one long operation with progress / cancel), ``LatestOnly``
- ``nfqt.live``: ``FramePump`` (latest frame only, stale rule)
- ``nfqt.events``: ``QtEventBridge`` (core events → GUI thread)
- ``nfqt.image``: ``ImageView``, ``LineProfile``, ``line_profile``, ``complex_to_rgb``
- ``nfqt.forms``: ``ParamForm`` (forms from ``field(metadata={"ui": …})``)
- ``nfqt.plots``: ``BoundedLines``, ``plain_axes``, ``DecadeAxis``, ``LocaleAxis``
- ``nfqt.docks``: ``LogDock``, ``make_dock``
- ``nfqt.session``: ``Session`` (atomic JSON, ``.corrupt`` handling), window state helpers
- ``nfqt.export``: ``export_bundle`` (self-describing result folders)
- ``nfqt.tokens``: design tokens ``Tokens`` / ``LIGHT``, ``contrast_ratio``, ``TEAL_STOPS``
- ``nfqt.numbers``: ``format_number`` / ``parse_number`` (locale-neutral defaults)
- ``nfqt.theme``: ``apply_theme`` (bundled IBM Plex Sans), ``stylesheet``, ``teal_colormap``
- ``nfqt.i18n``: ``install_translators``, ``set_language``, ``fmt``, ``RecordingTranslator``
- ``nfqt.tables``: ``DiffTable`` (cells differing from a reference column: tint and bold)
- ``nfqt.table_io``: ``write_csv`` / ``read_csv`` (locale-neutral defaults, atomic)
- ``nfqt.history``: ``History`` (undo / redo of states with descriptions and merge keys)

``nfqt.session``, ``nfqt.export``, ``nfqt.tokens``, ``nfqt.numbers``, ``nfqt.table_io`` and
``nfqt.history`` need no Qt.
"""

__version__ = "0.2.0"

__all__ = ["__version__"]
