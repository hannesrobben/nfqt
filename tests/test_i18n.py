"""Translation helpers, the German nfqt catalog, locale-aware numbers and axis (offscreen)."""

import logging
import math
import shutil
import subprocess
import time
from pathlib import Path
from dataclasses import dataclass, field

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

import PySide6  # noqa: E402
from PySide6.QtCore import QCoreApplication, QLocale, QSettings, QTranslator  # noqa: E402
from PySide6.QtWidgets import QFormLayout, QGroupBox, QMainWindow  # noqa: E402

from nfqt import i18n as i18n_module  # noqa: E402
from nfqt.app import AppWindow  # noqa: E402
from nfqt.docks import LogDock, add_full_screen_action  # noqa: E402
from nfqt.forms import ParamForm  # noqa: E402
from nfqt.i18n import (NFQT_CATALOG, PSEUDO_CLOSE, PSEUDO_OPEN, RecordingTranslator,  # noqa: E402
                       fmt, install_translators, locale_for, nfqt_catalog,
                       remove_translators, set_language)
from nfqt.plots import DecadeAxis, LocaleAxis  # noqa: E402

NBSP = " "


@pytest.fixture
def i18n(qapp):
    """Keep the default locale and remove every translator a test installs."""
    saved = QLocale()
    installed: list[QTranslator] = []
    yield installed
    remove_translators(qapp, installed)
    QLocale.setDefault(saved)


def _install(app, installed, translator):
    app.installTranslator(translator)
    installed.append(translator)
    return translator


class DictTranslator(QTranslator):
    """Translator from a ``{(context, source): text}`` mapping."""

    def __init__(self, mapping):
        super().__init__()
        self.mapping = dict(mapping)

    def isEmpty(self):  # noqa: N802 - Qt API
        return False

    def translate(self, context, source, disambiguation=None, n=-1):
        return self.mapping.get((context, source))


# -------------------------------------------------------------------------- locale, numbers
def test_set_language_and_fmt(i18n):
    assert set_language("de").name() == "de_DE"
    assert QLocale().name() == "de_DE"
    assert fmt(18.4, 1) == "18,4"
    assert fmt(18.4, 1, "µm") == f"18,4{NBSP}µm"
    assert fmt(-2.5, 2) == "-2,50"
    assert fmt(1234.5, 1) == "1234,5"
    assert fmt(1234.5, 1, group=True) == "1.234,5"
    assert set_language("en").name() == "en_GB"
    assert fmt(18.4, 1) == "18.4"
    assert fmt(1234.5, 1, group=True) == "1,234.5"
    assert locale_for("de_AT").name() == "de_AT"
    for bad in ("xx", "", "klingon"):
        with pytest.raises(ValueError):
            set_language(bad)


def test_locale_axis_uses_the_decimal_separator(i18n, qtbot):
    axis = LocaleAxis("bottom")
    assert axis.autoSIPrefix is False
    set_language("de")
    assert axis.tickStrings([-0.5, 0.0, 0.5, 1.0], 1.0, 0.5) == ["-0,5", "0", "0,5", "1,0"]
    assert axis.tickStrings([0, 1000, 2000], 1.0, 1000) == ["0", "1000", "2000"]
    set_language("en")
    assert axis.tickStrings([-0.5, 0.0, 0.5, 1.0], 1.0, 0.5) == ["-0.5", "0", "0.5", "1.0"]
    axis.setLogMode(True)
    set_language("de")
    assert "0,1" in axis.tickStrings([-1.0, 0.0, 1.0], 1.0, 1.0)

    class LocaleDecadeAxis(LocaleAxis, DecadeAxis):
        pass

    decade = LocaleDecadeAxis("bottom")
    decade.setLogMode(True)
    texts = decade.tickStrings([-1.0, math.log10(0.15), math.log10(0.2)], 1.0, 0.1)
    assert texts == ["0,1", "", "0,2"]


# --------------------------------------------------------------------------- translators
def test_install_translators_german_and_remove(qapp, i18n):
    translators = install_translators(qapp, "de", [NFQT_CATALOG])
    i18n.extend(translators)
    assert len(translators) == 2  # nfqt and Qt's own qtbase
    assert QCoreApplication.translate("LogDock", "Copy all") == "Alles kopieren"
    assert QCoreApplication.translate("QDockWidget", "Float") != "Float"  # from qtbase_de
    remove_translators(qapp, translators)
    i18n.clear()
    assert QCoreApplication.translate("LogDock", "Copy all") == "Copy all"


def test_english_is_the_source_language(qapp, i18n):
    assert install_translators(qapp, "en", [NFQT_CATALOG]) == []
    assert QCoreApplication.translate("LogDock", "Copy all") == "Copy all"


def test_a_missing_catalog_is_an_error_and_installs_nothing(qapp, i18n, tmp_path):
    children = len(qapp.findChildren(QTranslator))
    with pytest.raises(FileNotFoundError, match="missing_de"):
        install_translators(qapp, "de", [NFQT_CATALOG, ("missing", tmp_path)])
    assert QCoreApplication.translate("LogDock", "Copy all") == "Copy all"
    assert len(qapp.findChildren(QTranslator)) == children  # nothing left behind


def _lrelease():
    for name in ("lrelease.exe", "lrelease"):
        path = Path(PySide6.__file__).parent / name
        if path.is_file():
            return str(path)
    return shutil.which("pyside6-lrelease")


def test_earlier_catalogs_take_precedence(qapp, i18n, tmp_path):
    """A GUI lists its own catalog first, so it may override an nfqt text."""
    tool = _lrelease()
    if tool is None:
        pytest.skip("lrelease not available")
    (tmp_path / "gui_de.ts").write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n<!DOCTYPE TS>\n'
        '<TS version="2.1" language="de_DE" sourcelanguage="en"><context><name>LogDock</name>'
        "<message><source>Copy all</source><translation>Alles in die Ablage</translation>"
        "</message></context></TS>\n", encoding="utf-8")
    subprocess.run([tool, str(tmp_path / "gui_de.ts"), "-qm", str(tmp_path / "gui_de.qm")],
                   check=True, capture_output=True)
    gui = ("gui", tmp_path)
    translators = install_translators(qapp, "de", [gui, NFQT_CATALOG])
    i18n.extend(translators)
    assert QCoreApplication.translate("LogDock", "Copy all") == "Alles in die Ablage"
    assert QCoreApplication.translate("LogDock", "Errors") == "Fehler"  # rest from nfqt
    remove_translators(qapp, translators)
    i18n.clear()
    i18n.extend(install_translators(qapp, "de", [NFQT_CATALOG, gui]))
    assert QCoreApplication.translate("LogDock", "Copy all") == "Alles kopieren"


def test_nfqt_catalog_is_shipped():
    path = nfqt_catalog()
    assert path.name == "nfqt_de.qm" and path.is_file()
    assert nfqt_catalog("de") == path
    assert NFQT_CATALOG == ("nfqt", path.parent)


def test_qtbase_missing_is_logged_not_fatal(qapp, i18n, monkeypatch, tmp_path, caplog):
    monkeypatch.setattr(i18n_module, "qt_translations_dir", lambda: tmp_path)
    with caplog.at_level(logging.WARNING, logger="nfqt.i18n"):
        translators = install_translators(qapp, "de", [NFQT_CATALOG])
    i18n.extend(translators)
    assert len(translators) == 1
    assert "qtbase" in caplog.text


# ---------------------------------------------------------------------- RecordingTranslator
def test_recording_translator_records_misses(qapp, i18n):
    base = QTranslator()
    assert base.load(str(nfqt_catalog("de")))
    recorder = _install(qapp, i18n, RecordingTranslator(base))
    assert QCoreApplication.translate("Ctx", "Hello") == "Hello"
    assert QCoreApplication.translate("LogDock", "Copy all") == "Alles kopieren"
    assert recorder.misses == {("Ctx", "Hello")}
    assert recorder.lookups >= 2
    recorder.clear()
    assert recorder.misses == set() and recorder.lookups == 0


def test_a_subclass_finds_the_translation_of_its_base_class(qapp, i18n, qtbot):
    """PySide6 asks every class of the MRO for ``self.tr``; the subclass context alone is no
    miss when a base class translates the text."""
    base = QTranslator()
    assert base.load(str(nfqt_catalog("de")))
    recorder = _install(qapp, i18n, RecordingTranslator(base))

    class MyDock(LogDock):
        pass

    window = QMainWindow()
    qtbot.addWidget(window)
    dock = MyDock(window, logger="nfqt.test.i18n.subclass")
    try:
        assert dock.copy_button.text() == "Alles kopieren"
        assert dock.windowTitle() == "Protokoll"
        assert [dock.filter_box.itemText(i) for i in range(3)] == [
            "Alle", "Warnungen und Fehler", "Fehler"]
        assert not any(context == "MyDock" for context, _ in recorder.misses)
    finally:
        dock.detach()


def test_pseudo_mode_marks_every_text(qapp, i18n):
    base = QTranslator()
    assert base.load(str(nfqt_catalog("de")))
    recorder = _install(qapp, i18n, RecordingTranslator(base, pseudo=True))
    assert QCoreApplication.translate("Ctx", "Hello") == f"{PSEUDO_OPEN}Hello{PSEUDO_CLOSE}"
    assert QCoreApplication.translate("LogDock", "Copy all") == "‹Alles kopieren›"
    direction = QCoreApplication.translate("QGuiApplication", "QT_LAYOUT_DIRECTION")
    assert not direction.startswith(PSEUDO_OPEN)  # Qt's layout-direction key is left alone
    assert ("Ctx", "Hello") in recorder.misses


def test_the_german_catalog_covers_app_window_and_log_dock(qapp, i18n, qtbot, tmp_path):
    """With nfqt_de.qm (and Qt's qtbase_de) nothing nfqt shows is left untranslated."""
    bases = install_translators(qapp, "de", [NFQT_CATALOG])
    i18n.extend(bases)
    recorder = _install(qapp, i18n, RecordingTranslator(bases))
    win = AppWindow("test-app", "Test", logger="nfqt.test.i18n",
                    session_path=tmp_path / "session.json",
                    settings=QSettings(str(tmp_path / "s.ini"), QSettings.IniFormat))
    qtbot.addWidget(win)
    win.show()
    assert [a.text() for a in win.menuBar().actions()] == ["&Datei", "&Ansicht", "E&xtras",
                                                          "&Hilfe"]
    assert win.log_dock.windowTitle() == "Protokoll"
    assert win.cancel_button.text() == "Abbrechen"
    job = win.run_job("a", lambda cancel, progress: 1, description="Registering…")
    with qtbot.waitSignal(job.finished, timeout=3000):
        pass
    assert win.status_text.text() == "Fertig: Registering"

    def endless(cancel, progress):
        while True:
            progress(0.1)
            time.sleep(0.005)

    job = win.run_job("b", endless)
    assert win.run_job("b", endless) is None
    assert win.status_text.text().startswith("Beschäftigt")
    with qtbot.waitSignal(job.cancelled, timeout=3000):
        win.cancel_jobs()
    job.wait()
    assert win.status_text.text() == "Abgebrochen."

    def failing(cancel, progress):
        raise RuntimeError("boom")

    job = win.run_job("c", failing)
    with qtbot.waitSignal(job.finished, timeout=3000):
        pass
    assert win.status_text.text().startswith("Fehlgeschlagen: ")
    action = add_full_screen_action(win.centralWidget())
    assert action.text() == "Vollbild"
    win.log_dock.set_filter_level(logging.WARNING)
    win.close()
    assert recorder.lookups > 20
    assert recorder.misses == set()


# ------------------------------------------------------------------------------- ParamForm
@dataclass(frozen=True)
class Config:
    z_um: float = field(default=1.5, metadata={"ui": {"label": "Distance", "unit": "µm",
                                                      "section": "Propagation",
                                                      "help": "Propagation distance"}})
    limit: float | None = None
    n_frames: int = 4


FIELDS = {("fields", "Distance"): "Abstand", ("fields", "Propagation"): "Ausbreitung",
          ("fields", "Propagation distance"): "Ausbreitungsabstand",
          ("fields", "n frames"): "Anzahl Bilder", ("fields", "limit"): "Grenze"}


def _labels(form):
    out = {}
    for box in form.findChildren(QGroupBox):
        layout = box.layout()
        assert isinstance(layout, QFormLayout)
        for row in range(layout.rowCount()):
            label = layout.itemAt(row, QFormLayout.LabelRole).widget()
            out[label.text()] = box.title()
    return out


def test_param_form_translates_in_its_context(qapp, i18n, qtbot):
    _install(qapp, i18n, DictTranslator(FIELDS))
    i18n.extend(install_translators(qapp, "de", [NFQT_CATALOG]))
    form = ParamForm(Config, translation_context="fields")
    qtbot.addWidget(form)
    assert _labels(form) == {"Abstand": "Ausbreitung", "Grenze": "Allgemein",
                             "Anzahl Bilder": "Allgemein"}
    assert form.editors["z_um"].toolTip() == "Ausbreitungsabstand"
    assert form.editors["limit"].set_box.text() == "setzen"


def test_param_form_without_context_keeps_its_texts(qapp, i18n, qtbot):
    _install(qapp, i18n, DictTranslator(FIELDS))
    form = ParamForm(Config)
    qtbot.addWidget(form)
    assert _labels(form) == {"Distance": "Propagation", "limit": "General",
                             "n frames": "General"}
    assert form.editors["z_um"].toolTip() == "Propagation distance"


def test_a_widget_shows_german_numbers(qapp, i18n, qtbot):
    set_language("de")
    form = ParamForm(Config)
    qtbot.addWidget(form)
    assert form.editors["z_um"].widget.text().startswith("1,5")
