"""nfqt imports none of the four repositories; ``import nfqt`` and the Qt-free modules load no Qt."""

import ast
import subprocess
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src" / "nfqt"
FORBIDDEN = {"offaxisholo", "mira", "dhmconnect", "nanofactorysystem"}


def test_no_repository_imports():
    for path in SRC.glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                names = [node.module]
            for name in names:
                assert name.split(".")[0] not in FORBIDDEN, f"{path.name} imports {name}"


def test_plain_import_loads_no_qt():
    code = ("import sys, nfqt, nfqt.session, nfqt.export, nfqt.tokens, nfqt.numbers, "
            "nfqt.history, nfqt.table_io; "
            "print(any(m.startswith(('PySide6', 'pyqtgraph')) for m in sys.modules))")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                         cwd=SRC.parents[1], env={"PYTHONPATH": str(SRC.parent), **_env()})
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "False"


def _env():
    import os

    return {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
