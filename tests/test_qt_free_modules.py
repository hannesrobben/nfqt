"""The Qt-free modules of the theme and translation work load neither PySide6 nor pyqtgraph.

Kept apart from ``test_import_hygiene.py`` (the integrator extends that file's list when the
streams are merged).
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "src"


@pytest.mark.parametrize("module", ["nfqt.tokens", "nfqt.numbers"])
def test_module_loads_no_qt(module):
    code = (f"import sys, {module}; "
            "print(any(m.startswith(('PySide6', 'pyqtgraph')) for m in sys.modules))")
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    env["PYTHONPATH"] = str(SRC)
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                         cwd=SRC.parent, env=env)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "False"
