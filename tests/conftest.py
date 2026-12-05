"""Test setup: Qt runs offscreen; tests that need PySide6 are skipped without it."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
