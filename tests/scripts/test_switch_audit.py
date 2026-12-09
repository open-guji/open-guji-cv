"""scripts/switch_audit.py：列出与缺省不同的生效参数与没人认的旧键（CV0 12-08）。"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import yaml


def _mod():
    p = Path(__file__).resolve().parents[2] / "scripts" / "switch_audit.py"
    spec = importlib.util.spec_from_file_location("switch_audit_t", p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_audit_lists_non_default_and_unknown_keys(tmp_path, monkeypatch):
    (tmp_path / "books").mkdir()
    (tmp_path / "config").mkdir()
    monkeypatch.setenv("GUJI_DATA_HOME", str(tmp_path / "dh"))
    monkeypatch.setenv("GUJI_WORKSPACE", str(tmp_path))
    from open_guji_cv.core.step import STEPS
    import open_guji_cv.steps  # noqa: F401
    m = _mod()
    dflt = m._defaults(STEPS["char_decide"].spec.params)
    key = next(k for k, v in dflt.items() if isinstance(v, bool))
    doc = {"id": "v1", "title": "t", "raw_dir": "raw",
           "params": {"char_decide": {key: not dflt[key], "no_such_key_xyz": 1}}}
    (tmp_path / "books" / "v1.yaml").write_text(yaml.safe_dump(doc), encoding="utf-8")
    rows = m.audit(books_dir=tmp_path / "books", only_step="char_decide")
    got = {(r["key"], str(r["value"])) for r in rows}
    assert (key, str(not dflt[key])) in got
    assert ("no_such_key_xyz", "UNKNOWN") in got
