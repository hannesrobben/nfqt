"""The German nfqt catalog: complete, placeholders kept, every literal of the code covered (no Qt).

The catalog is made with ``pyside6-lupdate src/nfqt/*.py -ts src/nfqt/translations/nfqt_de.ts
-source-language en -target-language de -no-obsolete`` and ``pyside6-lrelease``; this test needs
neither tool: it parses the ``.ts`` XML and the Python sources.
"""

import ast
import re
import xml.etree.ElementTree as ET
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src" / "nfqt"
TS = SRC / "translations" / "nfqt_de.ts"
QM = SRC / "translations" / "nfqt_de.qm"
#: First bytes of every compiled Qt translation file.
QM_MAGIC = bytes([0x3C, 0xB8, 0x64, 0x18, 0xCA, 0xEF, 0x9C, 0x95,
                  0xCD, 0x21, 0x1C, 0xBF, 0x60, 0xA1, 0xBD, 0xDD])
_PLACEHOLDER = re.compile(r"\{[^{}]*\}|%L?\d+|%n")


def _messages():
    root = ET.parse(TS).getroot()
    assert root.tag == "TS"
    assert root.get("sourcelanguage") == "en" and root.get("language", "").startswith("de")
    for context in root.iter("context"):
        name = context.findtext("name")
        for message in context.iter("message"):
            yield name, message.findtext("source"), message.find("translation")


def test_every_message_is_translated_and_keeps_its_placeholders():
    seen = 0
    for context, source, translation in _messages():
        assert translation is not None, (context, source)
        assert translation.get("type") not in ("unfinished", "vanished", "obsolete"), source
        text = translation.text or ""
        assert text.strip(), (context, source)
        assert sorted(_PLACEHOLDER.findall(text)) == sorted(_PLACEHOLDER.findall(source)), source
        if source.endswith(" "):  # "Done: " is followed by the job name
            assert text.endswith(" "), source
        seen += 1
    assert seen >= 20


def test_compiled_catalog_is_shipped():
    data = QM.read_bytes()
    assert data[:16] == QM_MAGIC and len(data) > 100


def _literals():
    """``(context, text)`` of every ``self.tr``, ``QCoreApplication.translate`` and
    ``QT_TRANSLATE_NOOP`` call with literal arguments in ``src/nfqt``."""
    found = set()
    for path in SRC.glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for cls in [n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)] + [tree]:
            for node in ast.walk(cls):
                if not isinstance(node, ast.Call):
                    continue
                func = node.func
                name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
                args = [a.value for a in node.args if isinstance(a, ast.Constant)
                        and isinstance(a.value, str)]
                if name == "tr" and isinstance(cls, ast.ClassDef) and len(args) == 1 \
                        and len(node.args) == 1:
                    found.add((cls.name, args[0]))
                elif name in ("translate", "QT_TRANSLATE_NOOP") and len(args) == 2 \
                        and len(node.args) >= 2:
                    found.add((args[0], args[1]))
    return found


def test_the_catalog_covers_every_literal_of_the_code():
    catalog = {(context, source) for context, source, _ in _messages()}
    literals = _literals()
    assert ("LogDock", "Copy all") in literals and ("AppWindow", "Log") in literals
    assert ("LogDock", "Warnings and errors") in literals  # level filter, Q11
    assert literals <= catalog, sorted(literals - catalog)
