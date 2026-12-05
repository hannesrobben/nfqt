"""Export results as a self-describing bundle folder.

``export_bundle`` creates a **new** folder ``<parent>/<KIND>_<YYYYmmdd_HHMMSS>_<uuid8>/`` and writes

- one ``<name>.npy`` per array (``allow_pickle=False``),
- ``meta.json``: the given metadata plus ``kind``, ``created_utc``, ``files`` and versions of the
  Python packages that matter (numpy, nfqt, and any given in ``meta["versions"]``),
- figures (matplotlib ``Figure`` objects or anything with ``savefig``) in the requested formats.

The metadata must state ``method`` and ``limitations`` (colleague practice C1: every result says
how it was made and where it is not valid). Nothing is ever overwritten; when writing fails the
partial folder is removed and the error is raised (C8).

Adapted from ConfocalStudio ``export.py`` and Albameasure ``export_*`` (colleague, used with
permission).
"""

from __future__ import annotations

import datetime as _dt
import json
import re
import shutil
import uuid
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import numpy as np

__all__ = ["REQUIRED_META", "export_bundle"]

REQUIRED_META = ("method", "limitations")
_NAME = re.compile(r"^[A-Za-z0-9_.-]+$")


def _jsonable(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, np.ndarray):
        if value.size > 64:
            raise ValueError("arrays belong into 'arrays', not into the metadata")
        return value.tolist()
    if isinstance(value, Path):
        return str(value)
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    raise TypeError(f"metadata value of type {type(value).__name__} is not JSON-serialisable")


def _check_name(name: str, what: str) -> None:
    if not _NAME.match(name):
        raise ValueError(f"{what} {name!r} may only contain letters, digits, '_', '-' and '.'")


def export_bundle(parent: str | Path, kind: str, arrays: Mapping[str, np.ndarray],
                  meta: Mapping[str, Any], figures: Mapping[str, Any] | None = None,
                  formats: tuple[str, ...] = ("png", "svg"), *,
                  now: _dt.datetime | None = None) -> Path:
    """Write arrays, metadata and figures into a new bundle folder.

    Parameters
    ----------
    parent : path-like
        Folder that receives the bundle folder (created if missing).
    kind : str
        Short upper-case-able label, e.g. ``"RECONSTRUCTION"`` or ``"DEVIATION"``.
    arrays : mapping of str to ndarray
        Saved as ``<name>.npy`` (object arrays are refused).
    meta : mapping
        JSON-serialisable metadata; must contain non-empty ``method`` and ``limitations``.
    figures : mapping of str to figure, optional
        Objects with ``savefig(path)``; saved as ``<name>.<format>`` for each format.
    formats : tuple of str
        Figure formats.
    now : datetime, optional
        Time stamp (UTC) for tests.

    Returns
    -------
    Path
        The new bundle folder.
    """
    for key in REQUIRED_META:
        if not str(meta.get(key, "")).strip():
            raise ValueError(f"export metadata needs a non-empty {key!r} (what was done / where it "
                             f"is not valid)")
    _check_name(kind, "kind")
    for name in list(arrays) + list(figures or {}):
        _check_name(name, "name")
    for name, array in arrays.items():
        if np.asarray(array).dtype == object:
            raise ValueError(f"array {name!r} has dtype object; only numeric arrays are exported")
    meta_json = _jsonable(dict(meta))

    now = now or _dt.datetime.now(_dt.timezone.utc)
    parent = Path(parent)
    parent.mkdir(parents=True, exist_ok=True)
    while True:
        folder = parent / f"{kind.upper()}_{now:%Y%m%d_%H%M%S}_{uuid.uuid4().hex[:8]}"
        try:
            folder.mkdir()
            break
        except FileExistsError:
            continue

    try:
        files = []
        for name, array in arrays.items():
            np.save(folder / f"{name}.npy", np.asarray(array), allow_pickle=False)
            files.append(f"{name}.npy")
        for name, figure in (figures or {}).items():
            for fmt in formats:
                figure.savefig(folder / f"{name}.{fmt}")
                files.append(f"{name}.{fmt}")
        from . import __version__

        versions = {"numpy": np.__version__, "nfqt": __version__}
        versions.update(meta_json.pop("versions", {}) or {})
        record = {
            "kind": kind.upper(),
            "created_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
            **meta_json,
            "versions": versions,
            "files": files,
        }
        (folder / "meta.json").write_text(json.dumps(record, indent=2, ensure_ascii=False),
                                          encoding="utf-8")
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    return folder
