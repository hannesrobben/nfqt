"""The Qt-free modules of the redesign blocks import without PySide6 or pyqtgraph."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "src"


@pytest.mark.parametrize("module", ["nfqt.history", "nfqt.table_io"])
def test_module_loads_no_qt(module):
    code = (f"import sys, {module}; "
            "print(sorted({m.split('.')[0] for m in sys.modules} & {'PySide6', 'pyqtgraph'}))")
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    env["PYTHONPATH"] = str(SRC)
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                         cwd=SRC.parent, env=env)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "[]"
