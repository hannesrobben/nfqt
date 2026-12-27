"""Translation and locale helpers shared by the GUIs (English source texts, shipped catalogs).

Source texts are English and go through ``self.tr``, ``QCoreApplication.translate`` or
``QT_TRANSLATE_NOOP`` so that ``pyside6-lupdate`` can extract them. A GUI selects its language at
start::

    set_language("de")                                   # numbers: QLocale default de_DE
    translators = install_translators(app, "de", [("offaxisholo", OAH_DIR), NFQT_CATALOG])

:func:`install_translators` loads ``<prefix>_<language>.qm`` of every catalog (earlier catalogs
take precedence, so a GUI may override an nfqt text) plus Qt's own ``qtbase_<language>``. English
is the source language and needs no catalog. Numbers shown in widgets go through :func:`fmt`
(separators of the default ``QLocale``); Qt-free code uses :func:`nfqt.numbers.format_number`.

:class:`RecordingTranslator` finds texts that are not translated: installed last, it records every
lookup no base translator can answer, and in pseudo mode it wraps every text in ‹…›, so a test can
also spot texts that never pass through a translation call.

The nfqt catalog lives in ``translations/`` (not ``i18n/``, which would clash with this module):
``translations/nfqt_de.ts`` (source, edited by hand after ``pyside6-lupdate src/nfqt/*.py -ts
src/nfqt/translations/nfqt_de.ts -source-language en -target-language de -no-obsolete``) and
``nfqt_de.qm`` (``pyside6-lrelease``). lupdate turns every ``#:`` comment before a translatable
text into a translator comment (all of them since the previous text), so modules with translatable
texts use plain ``#`` comments.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Sequence
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QLibraryInfo, QLocale, QTranslator

from .numbers import format_number

__all__ = ["LANGUAGES", "SOURCE_LANGUAGE", "TRANSLATIONS_DIR", "NFQT_CATALOG", "PSEUDO_OPEN",
           "PSEUDO_CLOSE", "nfqt_catalog", "qt_translations_dir", "locale_for", "set_language",
           "install_translators", "remove_translators", "fmt", "RecordingTranslator"]

log = logging.getLogger(__name__)

#: Language of the source texts.
SOURCE_LANGUAGE = "en"
#: Short language codes and the locale each selects (English: UK, for day-month dates).
LANGUAGES = {
    "de": (QLocale.Language.German, QLocale.Country.Germany),
    "en": (QLocale.Language.English, QLocale.Country.UnitedKingdom),
}
#: Folder of the nfqt catalogs.
TRANSLATIONS_DIR = Path(__file__).with_name("translations")
#: The nfqt catalog as an entry for :func:`install_translators`.
NFQT_CATALOG = ("nfqt", TRANSLATIONS_DIR)
#: Marks around every text a pseudo-mode :class:`RecordingTranslator` returns.
PSEUDO_OPEN, PSEUDO_CLOSE = "‹", "›"
#: Lookups Qt makes for its own set-up; never recorded or marked.
_QT_KEYS = {("QGuiApplication", "QT_LAYOUT_DIRECTION")}


def nfqt_catalog(language: str = "de") -> Path:
    """Path of the compiled nfqt catalog for ``language`` (German is the one shipped)."""
    return TRANSLATIONS_DIR / f"nfqt_{language}.qm"


def qt_translations_dir() -> Path:
    """Folder of Qt's own catalogs (``qtbase_de.qm`` …) of the installed PySide6."""
    return Path(QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath))


def locale_for(language: str) -> QLocale:
    """The ``QLocale`` of ``language``: ``"de"`` → de_DE, ``"en"`` → en_GB, else a locale name
    such as ``"de_AT"``. Raises ``ValueError`` for an unknown language."""
    if language in LANGUAGES:
        return QLocale(*LANGUAGES[language])
    locale = QLocale(language)
    if not language or locale.language() == QLocale.Language.C:
        raise ValueError(f"unknown language {language!r}; use one of {sorted(LANGUAGES)} or a "
                         "locale name such as 'de_AT'")
    return locale


def set_language(language: str) -> QLocale:
    """Make the locale of ``language`` the default (numbers, dates, spin boxes) and return it.

    Widgets created afterwards use it; existing widgets keep the locale they were created with.
    """
    locale = locale_for(language)
    QLocale.setDefault(locale)
    return locale


def install_translators(app: QCoreApplication, language: str,
                        catalogs: Sequence[tuple[str, Path]]) -> list[QTranslator]:
    """Install the catalogs of ``language`` and Qt's own ``qtbase`` catalog.

    Parameters
    ----------
    app : QCoreApplication
    language : str
        As for :func:`locale_for`.
    catalogs : sequence of (prefix, directory)
        The file ``<directory>/<prefix>_<language>.qm`` (Qt also tries ``…_de_DE.qm``) of each
        catalog. Earlier entries take precedence. For English, the source language, a missing
        catalog is fine; for any other language it raises ``FileNotFoundError`` and nothing
        stays installed.

    Returns
    -------
    list of QTranslator
        The installed translators (catalogs in the given order, then ``qtbase``), children of
        ``app``; pass them to :func:`remove_translators` to switch the language.

    Notes
    -----
    A missing ``qtbase_<language>.qm`` is logged as a warning: Qt's own dialog texts then stay
    English, the GUI's texts are still translated.
    """
    locale = locale_for(language)
    english = locale.language() == QLocale.Language.English
    loaded: list[QTranslator] = []
    for prefix, directory in catalogs:
        translator = QTranslator(app)
        if translator.load(locale, prefix, "_", str(directory)):
            loaded.append(translator)
            continue
        translator.setParent(None)
        if not english:
            for other in loaded:
                other.setParent(None)
            raise FileNotFoundError(f"no catalog {prefix}_{locale.name()}.qm or "
                                    f"{prefix}_{language.split('_')[0]}.qm in {directory}")
    qtbase = None
    if not english:
        qtbase = QTranslator(app)
        if not qtbase.load(locale, "qtbase", "_", str(qt_translations_dir())):
            log.warning("Qt's own catalog qtbase_%s.qm not found in %s; Qt dialogs stay English",
                        locale.name(), qt_translations_dir())
            qtbase.setParent(None)
            qtbase = None
    # Qt asks the translator installed last first: qtbase first, then the catalogs in reverse.
    for translator in ([qtbase] if qtbase is not None else []) + loaded[::-1]:
        app.installTranslator(translator)
    return loaded + ([qtbase] if qtbase is not None else [])


def remove_translators(app: QCoreApplication, translators: Sequence[QTranslator]) -> None:
    """Uninstall ``translators`` (from :func:`install_translators` or installed by hand)."""
    for translator in translators:
        app.removeTranslator(translator)
        if translator.parent() is not None:
            translator.setParent(None)


def fmt(value: float, decimals: int, unit: str = "", *, group: bool = False) -> str:
    """``value`` with the decimal separator and minus sign of the default ``QLocale``.

    ``fmt(18.4, 1)`` is "18,4" after ``set_language("de")`` and "18.4" after ``"en"``; the unit
    follows a no-break space. Thousands are grouped only with ``group=True`` ("1.234,5"), so a
    pixel count such as 1024 is not read as 1.024. NaN and infinities as in
    :func:`nfqt.numbers.format_number`.
    """
    locale = QLocale()
    return format_number(value, decimals, decimal=locale.decimalPoint(),
                         group=locale.groupSeparator() if group else "", unit=unit,
                         minus=locale.negativeSign())


class RecordingTranslator(QTranslator):
    """A translator that records texts its base translators cannot translate.

    Install it after the real translators (Qt asks it first). For every lookup it asks
    ``base`` and returns that translation (or nothing, so Qt goes on); lookups no base answers
    end up in :attr:`misses`.

    PySide6 looks a ``self.tr`` text up in every class of the object's MRO until one answers, so
    ``("MyDock", "Log")`` followed by a hit for ``("LogDock", "Log")`` is no miss; a chain of
    lookups of the same text without any hit is recorded once, with its first context (the most
    derived class).

    Parameters
    ----------
    base : QTranslator or sequence of QTranslator, optional
        The translators that hold the real catalogs (e.g. the result of
        :func:`install_translators`, which includes Qt's ``qtbase``).
    pseudo : bool
        Return ‹text› for every lookup (the translation if a base has one, else the source), so a
        widget text without the marks never passed through a translation call. In this mode the
        first class of a ``self.tr`` lookup already answers, so a text that only a base class
        translates shows untranslated and its subclass context is recorded as a miss; check
        misses with ``pseudo=False``.

    Attributes
    ----------
    lookups : int
        Number of lookups seen.
    """

    def __init__(self, base: QTranslator | Sequence[QTranslator] | None = None, *,
                 pseudo: bool = False, parent=None):
        super().__init__(parent)
        if base is None:
            self.bases: tuple[QTranslator, ...] = ()
        elif isinstance(base, QTranslator):
            self.bases = (base,)
        else:
            self.bases = tuple(base)
        self.pseudo = bool(pseudo)
        self.lookups = 0
        self._lock = threading.Lock()
        self._misses: set[tuple[str, str]] = set()
        self._chain: list[tuple[str, str]] = []

    def isEmpty(self) -> bool:  # noqa: N802 - Qt API
        """Never empty, so Qt always asks it."""
        return False

    def translate(self, context, source, disambiguation=None, n=-1):  # noqa: D401 - Qt API
        """Qt's lookup: the base translation (pseudo: marked), None when there is none."""
        if source is None or (context, source) in _QT_KEYS:
            return None
        text = None
        for base in self.bases:
            text = base.translate(context, source, disambiguation, n) or None
            if text is not None:
                break
        with self._lock:
            self.lookups += 1
            if self._chain and self._chain[0][1] != source:
                self._close_chain()
            if text is None:
                self._chain.append((context, source))
            else:
                self._chain.clear()
        if self.pseudo:
            return PSEUDO_OPEN + (source if text is None else text) + PSEUDO_CLOSE
        return text

    def _close_chain(self) -> None:
        if self._chain:
            self._misses.add(self._chain[0])
            self._chain.clear()

    @property
    def misses(self) -> set[tuple[str, str]]:
        """``(context, source)`` of every lookup no base translator answered."""
        with self._lock:
            self._close_chain()
            return set(self._misses)

    def clear(self) -> None:
        """Forget the recorded misses and the lookup count."""
        with self._lock:
            self._misses.clear()
            self._chain.clear()
            self.lookups = 0
