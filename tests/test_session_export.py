"""Session files and export bundles (no Qt needed)."""

import datetime as dt
import json

import numpy as np
import pytest

from nfqt.export import export_bundle
from nfqt.session import Session, atomic_write_json


def test_session_round_trip_and_defaults(tmp_path):
    session = Session(tmp_path / "s" / "session.json", version=2, defaults={"a": 1, "b": [1]})
    assert session.load() == {"a": 1, "b": [1]}
    session.save({"a": 5, "files": ["x.tif"]})
    assert Session(session.path, version=2, defaults={"a": 1, "b": [1]}).load() == {
        "a": 5, "b": [1], "files": ["x.tif"]}
    assert not list(session.path.parent.glob("*.tmp"))


@pytest.mark.parametrize("content", ["{not json", json.dumps({"version": 1, "state": {}}),
                                     json.dumps({"version": 2, "state": []})])
def test_unusable_session_is_renamed_never_overwritten(tmp_path, content):
    path = tmp_path / "session.json"
    path.write_text(content, encoding="utf-8")
    session = Session(path, version=2, defaults={"a": 1})
    assert session.load() == {"a": 1}
    assert session.last_problem and "corrupt" in session.last_problem
    corrupt = tmp_path / "session.json.corrupt"
    assert corrupt.read_text(encoding="utf-8") == content
    assert not path.exists()
    path.write_text(content, encoding="utf-8")
    Session(path, version=2).load()
    assert (tmp_path / "session.json.corrupt.1").exists()


def test_atomic_write_replaces(tmp_path):
    path = tmp_path / "f.json"
    atomic_write_json(path, {"x": 1})
    atomic_write_json(path, {"x": 2})
    assert json.loads(path.read_text(encoding="utf-8")) == {"x": 2}


class _Figure:
    def __init__(self):
        self.saved = []

    def savefig(self, path):
        self.saved.append(path)
        path.write_bytes(b"fig")


def test_export_bundle_writes_new_folder(tmp_path):
    now = dt.datetime(2026, 12, 5, 12, 0, 0, tzinfo=dt.timezone.utc)
    meta = {"method": "fast2d unwrap", "limitations": "phase jumps > pi lost",
            "config_hash": "abc", "versions": {"offaxisholo": "0.6"}}
    fig = _Figure()
    a = export_bundle(tmp_path, "phase", {"phase": np.ones((3, 2), np.float32)}, meta,
                      {"preview": fig}, now=now)
    b = export_bundle(tmp_path, "phase", {"phase": np.zeros(2)}, meta, now=now)
    assert a != b and a.name.startswith("PHASE_20261205_120000_")
    assert np.load(a / "phase.npy", allow_pickle=False).shape == (3, 2)
    record = json.loads((a / "meta.json").read_text(encoding="utf-8"))
    assert record["method"] == "fast2d unwrap" and record["config_hash"] == "abc"
    assert record["versions"]["offaxisholo"] == "0.6" and "numpy" in record["versions"]
    assert record["files"] == ["phase.npy", "preview.png", "preview.svg"]
    assert record["created_utc"] == "2026-12-05T12:00:00Z"


@pytest.mark.parametrize("meta", [{"method": "x"}, {"limitations": "y"}, {"method": " ", "limitations": "y"}])
def test_export_needs_method_and_limitations(tmp_path, meta):
    with pytest.raises(ValueError, match="method|limitations"):
        export_bundle(tmp_path, "k", {"a": np.ones(2)}, meta)
    assert not list(tmp_path.iterdir())


def test_export_failure_leaves_no_folder(tmp_path):
    class Broken:
        def savefig(self, path):
            raise OSError("disk full")

    with pytest.raises(OSError):
        export_bundle(tmp_path, "k", {"a": np.ones(2)}, {"method": "m", "limitations": "l"},
                      {"fig": Broken()})
    assert not list(tmp_path.iterdir())


def test_export_refuses_object_arrays_and_bad_names(tmp_path):
    ok = {"method": "m", "limitations": "l"}
    with pytest.raises(ValueError):
        export_bundle(tmp_path, "k", {"a": np.array([{}], dtype=object)}, ok)
    with pytest.raises(ValueError):
        export_bundle(tmp_path, "k", {"../a": np.ones(2)}, ok)
